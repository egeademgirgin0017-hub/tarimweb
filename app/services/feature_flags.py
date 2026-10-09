"""Özellik bayrakları (feature flags / kill-switch) servisi.

Amaç: bir alt sistem hata verdiğinde tüm platformu durdurmak yerine
yalnızca o bileşeni devre dışı bırakmak. Bayraklar MongoDB'de kalıcı
tutulur, kısa TTL'li bir önbellekle okunur ve HTTP katmanında
`app.core.middleware` tarafından uygulanır.

Tasarım kararları:

* **Fail-open**: bayraklar okunamazsa (DB erişilemez vb.) sistem
  KAPATILMAZ; tüm özellikler açık varsayılır. Kesinti sırasında
  kill-switch'in kendisi yeni bir kesinti üretmemelidir.
* **Kritik bileşenler kapatılamaz**: `auth`, `database`, `iot_devices`.
  Kayıt sırasında `critical` bayrağı olan anahtarlar reddedilir.
* **En uzun önek kazanır**: `/api/iot/ota` hem `iot_devices` hem `ota`
  önekiyle eşleşebilir; daha spesifik (uzun) önek seçilir.
* **Kontrol uçları asla kapatılmaz**: `/api/admin/control` ve
  `/admin/control` her zaman erişilebilir olmalıdır, aksi halde
  yönetici kilitli kalır.
"""

import logging
import threading
import time
from datetime import datetime
from typing import Any
from typing import Optional

from pymongo.errors import PyMongoError

from app.database import db_instance

logger = logging.getLogger(__name__)

COLLECTION = "feature_flags"
SAFE_MODE_KEY = "__safe_mode__"

# Önbellek TTL'i (saniye). Kısa tutulur: middleware her istekte okur,
# ama DB'ye her istekte gitmek istemeyiz. Yönetici bir bayrağı
# değiştirdiğinde önbellek ANINDA geçersiz kılınır.
CACHE_TTL_SECONDS = 5.0

# Bu önekler bayraklardan ETKİLENMEZ: sistemin "can damarı" ve
# yöneticinin kendini kurtarma yolu.
ALWAYS_ALLOWED_PREFIXES = (
    "/health",
    "/metrics",
    "/static",
    "/favicon.ico",
    "/manifest.json",
    "/sw.js",
    "/admin/login",
    "/admin/control",
    "/api/admin/control",
)

# ── Kayıt (registry) ────────────────────────────────────────────────────
# Sıra arayüzdeki kart sırasını belirler. `prefixes` boşsa bayrak
# kaydedilir ama HTTP katmanında yaptırımı yoktur (örn. veritabanı).
FEATURE_REGISTRY: tuple[dict[str, Any], ...] = (
    {
        "key": "auth",
        "name": "Kimlik Doğrulama",
        "desc": "Giriş, kayıt, JWT ve oturum yönetimi.",
        "critical": True,
        "prefixes": ("/api/authentication", "/api/users"),
    },
    {
        "key": "database",
        "name": "Veritabanı (MongoDB)",
        "desc": "Çekirdek veri katmanı; kapatılamaz.",
        "critical": True,
        "prefixes": (),
    },
    {
        "key": "cache",
        "name": "Önbellek (Redis)",
        "desc": "Oturum/veri önbelleği; kapanırsa sistem yavaşlar ama çalışır.",
        "critical": False,
        "prefixes": (),
    },
    {
        "key": "iot_devices",
        "name": "IoT Cihaz Telemetrisi",
        "desc": "Sensör verisi alma ve cihaz durumu.",
        "critical": True,
        "prefixes": ("/api/iot", "/api/devices", "/api/sensors"),
    },
    {
        "key": "weather",
        "name": "Hava Durumu",
        "desc": "Harici hava durumu API entegrasyonu.",
        "critical": False,
        "prefixes": ("/api/weather",),
    },
    {
        "key": "ai_ml",
        "name": "AI/ML Tahmin Motoru",
        "desc": "Verim/risk tahminleri ve anomali tespiti.",
        "critical": False,
        "prefixes": ("/api/ml", "/api/ai"),
    },
    {
        "key": "automation",
        "name": "Otomasyon Motoru",
        "desc": "Kural tabanlı sulama/gübreleme tetikleyicileri.",
        "critical": False,
        "prefixes": ("/api/automation",),
    },
    {
        "key": "irrigation",
        "name": "Sulama Kontrolü",
        "desc": "Vana/pompa komutları ve sulama planları.",
        "critical": False,
        "prefixes": ("/api/irrigation",),
    },
    {
        "key": "ota",
        "name": "OTA Firmware Güncelleme",
        "desc": "ESP32 cihazlara uzaktan yazılım güncelleme.",
        "critical": False,
        "prefixes": ("/api/iot/ota", "/api/iot/firmware"),
    },
    {
        "key": "esp_simulator",
        "name": "ESP32 Simülatör",
        "desc": "Demo/test verisi üreten simülasyon ucu.",
        "critical": False,
        "prefixes": ("/api/admin/esp",),
    },
    {
        "key": "push",
        "name": "Bildirimler (Push)",
        "desc": "Web push ve bildirim kayıtları.",
        "critical": False,
        "prefixes": ("/api/push", "/api/notifications"),
    },
    {
        "key": "email",
        "name": "E-posta Gönderimi",
        "desc": "SMTP üzerinden bilgilendirme/uyarı e-postaları.",
        "critical": False,
        "prefixes": ("/api/email",),
    },
    {
        "key": "reports",
        "name": "Raporlama ve Dışa Aktarım",
        "desc": "Günlük/haftalık rapor üretimi, Excel/CSV dışa aktarım.",
        "critical": False,
        "prefixes": ("/api/reports", "/api/export", "/api/excel"),
    },
    {
        "key": "analytics",
        "name": "Analitik",
        "desc": "Kullanım istatistikleri ve panolar.",
        "critical": False,
        "prefixes": ("/api/analytics",),
    },
    {
        "key": "backup",
        "name": "Yedekleme",
        "desc": "Gece otomatik MongoDB yedeği ve yedek uçları.",
        "critical": False,
        "prefixes": ("/api/backup",),
    },
    {
        "key": "websocket",
        "name": "Canlı Akış (WebSocket)",
        "desc": "Gerçek zamanlı sensör/durum yayını.",
        "critical": False,
        "prefixes": ("/api/ws",),
    },
)

# ── Alt işlevler (sub-features) ─────────────────────────────────────────
# Her alt işlev bir GENEL özelliğin (parent) alt dalıdır. Arayüzde genel
# kartın altındaki "Alt işlevler" bölmesinde tek tek kapatılıp açılır.
# "En uzun önek kazanır" kuralı sayesinde daha spesifik alt yollar sub'a,
# kalanlar parent'a eşlenir. Parent kapalıysa TÜM alt işlevleri de kapalı
# sayılır (is_enabled parent'ı miras alır). Anahtar biçimi: "parent:sub".
SUB_FEATURES: tuple[dict[str, Any], ...] = (
    # — Kimlik Doğrulama (parent KRİTİK; alt işlevler de kapatılamaz) —
    {
        "parent": "auth",
        "key": "auth:login",
        "name": "Oturum Aç/Kapat",
        "desc": "Giriş, çıkış ve JWT yenileme.",
        "prefixes": (
            "/api/authentication/login",
            "/api/authentication/logout",
            "/api/authentication/refresh",
        ),
    },
    {
        "parent": "auth",
        "key": "auth:register",
        "name": "Kayıt & E-posta",
        "desc": "Yeni üyelik, e-posta doğrulama ve şifre sıfırlama.",
        "prefixes": (
            "/api/users/register",
            "/api/authentication/verify-email",
            "/api/authentication/resend-verification",
            "/api/authentication/forgot",
            "/api/authentication/reset",
        ),
    },
    {
        "parent": "auth",
        "key": "auth:2fa",
        "name": "İki Adımlı Doğrulama",
        "desc": "2FA kurulumu ve yönetimi.",
        "prefixes": ("/api/authentication/2fa",),
    },
    {
        "parent": "auth",
        "key": "auth:profile",
        "name": "Profil & Tercihler",
        "desc": "Kullanıcı profili, tercihler, eşikler ve şifre değiştirme.",
        "prefixes": (
            "/api/users/me",
            "/api/users/profile",
            "/api/users/preferences",
            "/api/users/thresholds",
            "/api/users/change-password",
        ),
    },
    # — IoT Cihaz Telemetrisi (parent KRİTİK) —
    {
        "parent": "iot_devices",
        "key": "iot:telemetry",
        "name": "Sensör Verisi",
        "desc": "Cihazlardan ölçüm/telemetri kabulü ve simülasyon.",
        "prefixes": (
            "/api/iot/data",
            "/api/iot/measurements",
            "/api/sensors/data",
            "/api/sensors/simulate",
        ),
    },
    {
        "parent": "iot_devices",
        "key": "iot:registry",
        "name": "Cihaz Kaydı",
        "desc": "Cihaz listeleme ve kayıt.",
        "prefixes": ("/api/iot/devices", "/api/devices", "/api/devices/register"),
    },
    {
        "parent": "iot_devices",
        "key": "iot:health",
        "name": "Cihaz Sağlığı",
        "desc": "Cihaz durumu, istatistik ve kalp atışı.",
        "prefixes": ("/api/iot/health", "/api/iot/stats", "/api/iot/heartbeat"),
    },
    {
        "parent": "iot_devices",
        "key": "iot:sync",
        "name": "Eşitleme & Olaylar",
        "desc": "Cihaz-bulut eşitleme ve kritik olay bildirimi.",
        "prefixes": ("/api/iot/sync", "/api/iot/events"),
    },
    # — Hava Durumu —
    {
        "parent": "weather",
        "key": "weather:current",
        "name": "Anlık Hava",
        "desc": "Konum/şehir bazlı güncel hava durumu.",
        "prefixes": ("/api/weather/current", "/api/weather/current-by-city"),
    },
    {
        "parent": "weather",
        "key": "weather:forecast",
        "name": "Tahmin",
        "desc": "Saatlik/günlük hava tahmini.",
        "prefixes": ("/api/weather/forecast", "/api/weather/forecast-by-city"),
    },
    {
        "parent": "weather",
        "key": "weather:history",
        "name": "Geçmiş Veri",
        "desc": "Geçmiş hava durumu kayıtları.",
        "prefixes": ("/api/weather/history",),
    },
    {
        "parent": "weather",
        "key": "weather:advice",
        "name": "Sulama Tavsiyesi",
        "desc": "Hava durumuna dayalı sulama önerisi.",
        "prefixes": (
            "/api/weather/irrigation-advice",
            "/api/weather/irrigation-advice-by-city",
        ),
    },
    # — AI/ML Tahmin Motoru —
    {
        "parent": "ai_ml",
        "key": "ai:predict",
        "name": "Verim/Sulama Tahmini",
        "desc": "Verim tahmini, sulama optimizasyonu ve AI panosu.",
        "prefixes": (
            "/api/ml/predict",
            "/api/ml/crop-yield",
            "/api/ml/optimize",
            "/api/ml/irrigation",
            "/api/ai/dashboard",
        ),
    },
    {
        "parent": "ai_ml",
        "key": "ai:anomaly",
        "name": "Anomali Tespiti",
        "desc": "Sensör anomalisi kontrolü ve geçmişi.",
        "prefixes": ("/api/ml/anomaly",),
    },
    {
        "parent": "ai_ml",
        "key": "ai:models",
        "name": "Model Sağlığı",
        "desc": "ML model sağlığı ve tahmin geçmişi.",
        "prefixes": ("/api/ml/health", "/api/ml/history"),
    },
    # — Otomasyon Motoru —
    {
        "parent": "automation",
        "key": "automation:rules",
        "name": "Kurallar",
        "desc": "Kural tabanlı otomasyon kuralları.",
        "prefixes": ("/api/automation/rules",),
    },
    {
        "parent": "automation",
        "key": "automation:events",
        "name": "Olaylar",
        "desc": "Otomasyon olayları ve geçmişi.",
        "prefixes": ("/api/automation/events",),
    },
    # — Sulama Kontrolü —
    {
        "parent": "irrigation",
        "key": "irrigation:rules",
        "name": "Sulama Kuralları",
        "desc": "Sulama kuralı tanımları.",
        "prefixes": ("/api/irrigation/rules",),
    },
    # — Bildirimler (Push) —
    {
        "parent": "push",
        "key": "push:subscribe",
        "name": "Abonelik",
        "desc": "Push abonelik kaydı, iptali ve VAPID anahtarı.",
        "prefixes": (
            "/api/push/subscribe",
            "/api/push/unsubscribe",
            "/api/push/vapid-public-key",
        ),
    },
    {
        "parent": "push",
        "key": "push:send",
        "name": "Bildirim Gönderimi",
        "desc": "Anlık ve test push gönderimi.",
        "prefixes": ("/api/push/send", "/api/push/test"),
    },
    {
        "parent": "push",
        "key": "push:inbox",
        "name": "Bildirim Kutusu",
        "desc": "Kullanıcı bildirimleri listeleme ve okundu işaretleme.",
        "prefixes": ("/api/notifications",),
    },
    # — E-posta Gonderimi —
    {
        "parent": "email",
        "key": "email:welcome",
        "name": "Hoşgeldin E-postası",
        "desc": "Yeni kullanıcı karşılama e-postası.",
        "prefixes": ("/api/email/welcome",),
    },
    {
        "parent": "email",
        "key": "email:summary",
        "name": "Haftalık Özet",
        "desc": "Haftalık özet e-postası gönderimi.",
        "prefixes": ("/api/email/weekly-summary",),
    },
    {
        "parent": "email",
        "key": "email:test",
        "name": "Test E-postası",
        "desc": "SMTP bağlantı testi.",
        "prefixes": ("/api/email/test",),
    },
    # — Raporlama ve Dışa Aktarım —
    {
        "parent": "reports",
        "key": "reports:weekly",
        "name": "Haftalık Rapor",
        "desc": "Haftalık rapor üretimi.",
        "prefixes": ("/api/reports/weekly",),
    },
    {
        "parent": "reports",
        "key": "reports:monthly",
        "name": "Aylık Rapor",
        "desc": "Aylık rapor üretimi.",
        "prefixes": ("/api/reports/monthly",),
    },
    {
        "parent": "reports",
        "key": "reports:yield",
        "name": "Verim Raporu",
        "desc": "Mahsul verim raporu.",
        "prefixes": ("/api/reports/crop-yield",),
    },
    {
        "parent": "reports",
        "key": "reports:farm",
        "name": "Tarla Özeti",
        "desc": "Tarla özet raporu.",
        "prefixes": ("/api/reports/farm-summary",),
    },
    # — Analitik —
    {
        "parent": "analytics",
        "key": "analytics:dashboard",
        "name": "Analitik Panosu",
        "desc": "Özet, aktivite ve panolar.",
        "prefixes": (
            "/api/analytics/dashboard",
            "/api/analytics/summary",
            "/api/analytics/activity",
        ),
    },
    {
        "parent": "analytics",
        "key": "analytics:readings",
        "name": "Okuma Analizi",
        "desc": "Sensör okuma analizi.",
        "prefixes": ("/api/analytics/readings",),
    },
    {
        "parent": "analytics",
        "key": "analytics:farms",
        "name": "Tarla/Mahsul Analizi",
        "desc": "Tarla ve mahsul bazlı analizler.",
        "prefixes": (
            "/api/analytics/farms",
            "/api/analytics/farm",
            "/api/analytics/crops",
        ),
    },
    # — Yedekleme —
    {
        "parent": "backup",
        "key": "backup:create",
        "name": "Yedek Alma",
        "desc": "Anlık MongoDB yedeği oluşturma.",
        "prefixes": ("/api/backup",),
    },
    {
        "parent": "backup",
        "key": "backup:restore",
        "name": "Geri Yükleme",
        "desc": "Yedekten geri yükleme (dikkatli kullan).",
        "prefixes": ("/api/backup/restore",),
    },
    # — ESP32 Simülatör —
    {
        "parent": "esp_simulator",
        "key": "esp:generate",
        "name": "Veri Üretimi",
        "desc": "Simülatör demo/test verisi üretir.",
        "prefixes": ("/api/admin/esp/generate",),
    },
    {
        "parent": "esp_simulator",
        "key": "esp:status",
        "name": "Simülatör Durumu",
        "desc": "Simülatör durum sorgusu.",
        "prefixes": ("/api/admin/esp/status",),
    },
    {
        "parent": "esp_simulator",
        "key": "esp:clear",
        "name": "Veri Temizleme",
        "desc": "Simülatör verilerini temizler.",
        "prefixes": ("/api/admin/esp/clear",),
    },
    # — Canlı Akış (WebSocket) —
    {
        "parent": "websocket",
        "key": "ws:stats",
        "name": "Akış İstatistikleri",
        "desc": "WebSocket sağlık ve istatistik uçları.",
        "prefixes": ("/api/ws/stats", "/api/ws/health"),
    },
    # — OTA Firmware Güncelleme —
    {
        "parent": "ota",
        "key": "ota:check",
        "name": "Güncelleme Kontrolü",
        "desc": "Cihaz güncelleme kontrolü.",
        "prefixes": ("/api/iot/ota/check",),
    },
    {
        "parent": "ota",
        "key": "ota:report",
        "name": "Güncelleme Raporu",
        "desc": "Cihaz güncelleme sonucu raporu.",
        "prefixes": ("/api/iot/ota/report",),
    },
    {
        "parent": "ota",
        "key": "ota:firmware",
        "name": "Firmware İndirme",
        "desc": "Firmware dosyası indirme.",
        "prefixes": ("/api/iot/firmware",),
    },
)

FEATURE_KEYS: tuple[str, ...] = tuple(f["key"] for f in FEATURE_REGISTRY)
REGISTRY_BY_KEY: dict[str, dict[str, Any]] = {f["key"]: f for f in FEATURE_REGISTRY}
SUB_KEYS: tuple[str, ...] = tuple(s["key"] for s in SUB_FEATURES)
SUB_BY_KEY: dict[str, dict[str, Any]] = {s["key"]: s for s in SUB_FEATURES}
# Tüm anahtarlar (parent + alt işlev); önbellek ve varsayılan durum için.
ALL_KEYS: tuple[str, ...] = FEATURE_KEYS + SUB_KEYS

# (önek, anahtar) çiftleri; uzun önek önce gelir → "en spesifik kazanır".
# Hem GENEL (parent) hem ALT İŞLEV (sub) önekleri burada birleşir; bir yol
# en uzun eşleşen öneki seçer. Böylece `/api/iot/ota/check` hem `ota`
# (parent) hem `ota:check` (sub) ile eşleşirken daha uzun olan `ota:check`
# kazanır; parent `ota` kapatıldığında ise `ota:check` kapalı sayılır.
_PREFIX_MAP: tuple[tuple[str, str], ...] = tuple(
    sorted(
        [
            (prefix, feature["key"])
            for feature in FEATURE_REGISTRY
            for prefix in feature["prefixes"]
        ]
        + [(prefix, sub["key"]) for sub in SUB_FEATURES for prefix in sub["prefixes"]],
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
)


def path_feature(path: str) -> Optional[str]:
    """Bir istek yolunu yöneten özelliğin anahtarını döndürür.

    Uzun önek önce denendiği için `/api/iot/ota/check` → `ota`,
    `/api/iot/devices` → `iot_devices` olur. Eşleşme yoksa None.
    """
    if not path:
        return None
    for prefix, key in _PREFIX_MAP:
        if path == prefix or path.startswith(prefix + "/"):
            return key
    return None


def is_always_allowed(path: str) -> bool:
    """Kontrol/sağlık yolları hiçbir bayrakla kapatılamaz."""
    if not path:
        return False
    for prefix in ALWAYS_ALLOWED_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


class FeatureFlagService:
    """Bayrakların okunması/yazılması ve önbellek yönetimi."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cache: dict[str, dict[str, Any]] = {}
        self._loaded_at = 0.0

    # ── Okuma ───────────────────────────────────────────────────────────
    def _default_state(self, key: str) -> dict[str, Any]:
        return {
            "key": key,
            "enabled": True,
            "broken": False,
            "reason": "",
            "updated_at": None,
            "updated_by": "",
        }

    def _load(self, force: bool = False) -> dict[str, dict[str, Any]]:
        """Bayrakları döndürür (önbellekten veya DB'den)."""
        with self._lock:
            fresh = (time.monotonic() - self._loaded_at) < CACHE_TTL_SECONDS
            if not force and fresh and self._cache:
                return self._cache

            state = {key: self._default_state(key) for key in ALL_KEYS}
            try:
                for doc in db_instance.db[COLLECTION].find({}):
                    key = doc.get("key")
                    if key not in state:
                        continue
                    state[key].update(
                        {
                            "enabled": bool(doc.get("enabled", True)),
                            "broken": bool(doc.get("broken", False)),
                            "reason": doc.get("reason") or "",
                            "updated_at": doc.get("updated_at"),
                            "updated_by": doc.get("updated_by") or "",
                        }
                    )
            except (PyMongoError, TypeError, AttributeError) as exc:
                # FAIL-OPEN: okunamazsa hiçbir şeyi kapatma.
                logger.warning(
                    "feature_flags okunamadi, tum ozellikler ACIK varsayildi: %s",
                    exc,
                )
                state = {key: self._default_state(key) for key in ALL_KEYS}

            self._cache = state
            self._loaded_at = time.monotonic()
            return state

    def invalidate(self) -> None:
        """Önbelleği geçersiz kıl (bir sonraki okuma DB'den gelir)."""
        with self._lock:
            self._loaded_at = 0.0

    def is_enabled(self, key: str) -> bool:
        """Özellik açık mı? Kritik bileşenler her zaman açıktır.

        Alt işlev anahtarları ("parent:sub") için önce PARENT'in durumu
        sorulur: parent kapalıysa tüm alt işlevleri de kapalıdır. Parent
        açıkken alt işlevin kendi durumu geçerlidir.
        """
        # Alt işlev mi? Önce parent'ını miras al.
        if key in SUB_BY_KEY:
            parent_key = str(SUB_BY_KEY[key]["parent"])
            parent_feature = REGISTRY_BY_KEY.get(parent_key)
            # Parent kritikse alt işlev de dokunulmaz (her zaman açık).
            if parent_feature and parent_feature["critical"]:
                return True
            # Parent kapalıysa alt işlev de kapalı.
            if not self.is_enabled(parent_key):
                return False
            # Parent açık: alt işlevin kendi durumu.
            return bool(self._load().get(key, {}).get("enabled", True))

        feature = REGISTRY_BY_KEY.get(key)
        if feature is None:
            # Parent'ta olmayan (bilinmeyen) anahtarlar açık varsayılır.
            return True
        if feature["critical"]:
            return True
        return bool(self._load().get(key, {}).get("enabled", True))

    def describe(self, force: bool = False) -> list[dict[str, Any]]:
        """Arayüz/API için kayıt + kalıcı durumu birleştirir.

        Her GENEL özellik altında `subs` dizisiyle ona bağlı alt işlevleri
        de taşır (açık/kapalı, gerekçe, kim/ne zaman). Böylece arayüz tek
        istekte hem genel hem alt işlev haritasını çizer.

        `force=False` (öntanımlı): kısa TTL'li önbelleği kullan — yazma
        sonrasında önbellek zaten geçersiz kılınır, bu yüzden güvenlidir ve
        tekrarlayan liste isteklerinde DB'ye gitmeyi önler.
        """
        state = self._load(force=force)
        out = []
        for feature in FEATURE_REGISTRY:
            key = feature["key"]
            st = state.get(key, self._default_state(key))
            updated = st.get("updated_at")
            # Alt işlevleri topla (parent'tan bağımsız, kendi durumları).
            subs = []
            for sub in SUB_FEATURES:
                if sub["parent"] != key:
                    continue
                sst = state.get(sub["key"], self._default_state(sub["key"]))
                supdated = sst.get("updated_at")
                subs.append(
                    {
                        "key": sub["key"],
                        "name": sub["name"],
                        "desc": sub["desc"],
                        "parent": key,
                        "prefixes": list(sub["prefixes"]),
                        "enforced": bool(sub["prefixes"]),
                        "enabled": self.is_enabled(sub["key"]),
                        "broken": bool(sst.get("broken", False)),
                        "reason": sst.get("reason") or "",
                        "updated_at": (
                            supdated.strftime("%Y-%m-%d %H:%M")
                            if isinstance(supdated, datetime)
                            else ""
                        ),
                        "updated_by": sst.get("updated_by") or "",
                    }
                )
            out.append(
                {
                    "key": key,
                    "name": feature["name"],
                    "desc": feature["desc"],
                    "critical": feature["critical"],
                    "prefixes": list(feature["prefixes"]),
                    "enforced": bool(feature["prefixes"]),
                    "enabled": bool(st.get("enabled", True)),
                    "broken": bool(st.get("broken", False)),
                    "reason": st.get("reason") or "",
                    "updated_at": (
                        updated.strftime("%Y-%m-%d %H:%M")
                        if isinstance(updated, datetime)
                        else ""
                    ),
                    "updated_by": st.get("updated_by") or "",
                    "has_subs": bool(subs),
                    "subs": subs,
                }
            )
        return out

    # ── Yazma ───────────────────────────────────────────────────────────
    def _write(self, key: str, fields: dict[str, Any]) -> None:
        """Bayrağı DB'ye yaz (upsert) ve önbelleği geçersiz kıl."""
        db_instance.db[COLLECTION].update_one(
            {"key": key},
            {"$set": dict(fields, key=key)},
            upsert=True,
        )
        self.invalidate()

    def set_enabled(
        self,
        key: str,
        enabled: bool,
        reason: str = "",
        actor: str = "",
        broken: bool = False,
    ) -> dict[str, Any]:
        """Bir bayrağı (genel veya alt işlev) aç/kapat.

        Kritik bileşenlerde (ve kritik parent'ın alt işlevlerinde)
        ValueError yükseltir — kapatılamazlar.
        """
        # Alt işlev anahtarı mı? Parent'ı miras al, kendi durumunu yaz.
        if key in SUB_BY_KEY:
            parent_key = str(SUB_BY_KEY[key]["parent"])
            parent_feature = REGISTRY_BY_KEY.get(parent_key)
            if parent_feature and parent_feature["critical"]:
                raise ValueError(
                    f"'{parent_key}' kritik bir bilesen; alt islevi kapatilamaz"
                )
            self._write(
                key,
                {
                    "enabled": bool(enabled),
                    "broken": bool(broken) and not enabled,
                    "reason": reason or "",
                    "updated_at": datetime.now(),
                    "updated_by": actor or "",
                },
            )
            return self._load(force=True)[key]

        feature = REGISTRY_BY_KEY.get(key)
        if feature is None:
            raise KeyError(f"bilinmeyen ozellik: {key}")
        if feature["critical"]:
            raise ValueError(f"'{key}' kritik bir bilesen; kapatilamaz")

        self._write(
            key,
            {
                "enabled": bool(enabled),
                "broken": bool(broken) and not enabled,
                "reason": reason or "",
                "updated_at": datetime.now(),
                "updated_by": actor or "",
            },
        )
        return self._load(force=True)[key]

    def safe_mode(self) -> bool:
        """Güvenli mod açık mı?"""
        try:
            doc = db_instance.db[COLLECTION].find_one({"key": SAFE_MODE_KEY})
        except (PyMongoError, TypeError, AttributeError) as exc:
            logger.warning("safe_mode okunamadi: %s", exc)
            return False
        return bool(doc and doc.get("enabled"))

    def set_safe_mode(self, enabled: bool, actor: str = "") -> dict[str, Any]:
        """Güvenli modu aç/kapat.

        Açılırsa kritik olmayan TÜM bileşenler kapatılır; kritik
        bileşenler dokunulmaz.
        """
        now = datetime.now()
        reason = "Guvenli mod etkin" if enabled else "Guvenli mod kapatildi"
        self._write(
            SAFE_MODE_KEY,
            {
                "enabled": bool(enabled),
                "reason": reason,
                "updated_at": now,
                "updated_by": actor or "",
            },
        )
        changed = []
        # Önce genel bileşenler (parent) — kritik olanlar dokunulmaz.
        for feature in FEATURE_REGISTRY:
            if feature["critical"]:
                continue
            self._write(
                feature["key"],
                {
                    "enabled": not enabled,
                    "broken": False,
                    "reason": reason if enabled else "",
                    "updated_at": now,
                    "updated_by": actor or "",
                },
            )
            changed.append(feature["key"])
        # Sonra alt işlevler (sub). Kritik parent'a bağlı olanlar zaten
        # parent üzerinden korunur; burada yalnız gerçekten kapatılabilir
        # alt işlevleri (kritik OLMAYAN parent'a bağlı) yazıyoruz.
        for sub in SUB_FEATURES:
            parent_feature = REGISTRY_BY_KEY.get(sub["parent"])
            if parent_feature and parent_feature["critical"]:
                continue
            self._write(
                sub["key"],
                {
                    "enabled": not enabled,
                    "broken": False,
                    "reason": reason if enabled else "",
                    "updated_at": now,
                    "updated_by": actor or "",
                },
            )
            changed.append(sub["key"])
        self.invalidate()
        return {"safe_mode": bool(enabled), "affected": changed}

    # ── HTTP yaptırımı ──────────────────────────────────────────────────
    def blocking_feature_for_path(self, path: str) -> Optional[str]:
        """Yol kapatılmış bir özelliğe aitse engelleyen anahtarını döndürür.

        Eşleşen anahtar bir ALT İŞLEV ("parent:sub") ise önce parent'a
        sorulur: parent kapalıysa engelleyen PARENT anahtarı döner (üst
        sebep — arayüzde genel kart kızarır). Yalnız alt işlev kapalıysa
        sub anahtarı döner. Böylece mevcut "en spesifik yolu engelleyen
        GENEL anahtar" davranışı korunur.

        Kontrol/sağlık yolları ve kritik bileşenler asla engellenmez.
        """
        if is_always_allowed(path):
            return None
        key = path_feature(path)
        if key is None:
            return None

        # Alt işlev anahtarı: önce parent'ın durumuna bak.
        if key in SUB_BY_KEY:
            parent_key = str(SUB_BY_KEY[key]["parent"])
            parent_feature = REGISTRY_BY_KEY.get(parent_key)
            # Kritik parent hiç engellenmez.
            if parent_feature and parent_feature["critical"]:
                return None
            # Parent kapalıysa üst sebebi bildir.
            if not self.is_enabled(parent_key):
                return parent_key
            # Parent açık; sadece bu alt işlev kapalıysa onu bildir.
            if not self.is_enabled(key):
                return key
            return None

        # Genel (parent) anahtar.
        if not self.is_enabled(key):
            return key
        return None


# Modül düzeyi tekil örnek (middleware ve API aynı önbelleği paylaşır).
feature_flags = FeatureFlagService()
