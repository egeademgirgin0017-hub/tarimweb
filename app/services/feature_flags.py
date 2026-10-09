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

FEATURE_KEYS: tuple[str, ...] = tuple(f["key"] for f in FEATURE_REGISTRY)
REGISTRY_BY_KEY: dict[str, dict[str, Any]] = {f["key"]: f for f in FEATURE_REGISTRY}

# (önek, anahtar) çiftleri; uzun önek önce gelir → "en spesifik kazanır".
_PREFIX_MAP: tuple[tuple[str, str], ...] = tuple(
    sorted(
        (
            (prefix, feature["key"])
            for feature in FEATURE_REGISTRY
            for prefix in feature["prefixes"]
        ),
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

            state = {key: self._default_state(key) for key in FEATURE_KEYS}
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
                state = {key: self._default_state(key) for key in FEATURE_KEYS}

            self._cache = state
            self._loaded_at = time.monotonic()
            return state

    def invalidate(self) -> None:
        """Önbelleği geçersiz kıl (bir sonraki okuma DB'den gelir)."""
        with self._lock:
            self._loaded_at = 0.0

    def is_enabled(self, key: str) -> bool:
        """Özellik açık mı? Kritik bileşenler her zaman açıktır."""
        feature = REGISTRY_BY_KEY.get(key)
        if feature is None:
            return True
        if feature["critical"]:
            return True
        return bool(self._load().get(key, {}).get("enabled", True))

    def describe(self) -> list[dict[str, Any]]:
        """Arayüz/API için kayıt + kalıcı durumu birleştirir."""
        state = self._load(force=True)
        out = []
        for feature in FEATURE_REGISTRY:
            key = feature["key"]
            st = state.get(key, self._default_state(key))
            updated = st.get("updated_at")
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
        """Bir bayrağı aç/kapat. Kritik bileşenlerde ValueError yükseltir."""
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
        self.invalidate()
        return {"safe_mode": bool(enabled), "affected": changed}

    # ── HTTP yaptırımı ──────────────────────────────────────────────────
    def blocking_feature_for_path(self, path: str) -> Optional[str]:
        """Yol kapatılmış bir özelliğe aitse anahtarını döndürür.

        Kontrol/sağlık yolları ve kritik bileşenler asla engellenmez.
        """
        if is_always_allowed(path):
            return None
        key = path_feature(path)
        if key is None:
            return None
        if not self.is_enabled(key):
            return key
        return None


# Modül düzeyi tekil örnek (middleware ve API aynı önbelleği paylaşır).
feature_flags = FeatureFlagService()
