"""
ESP32 Haberleşme Yönetimi.
Offline tamponu, haberleşme yöntemi seçimi, senkronizasyon lojisi.
"""

import json
import logging
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import cast

from pymongo.errors import PyMongoError

from app.database import db
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState
from app.iot.models import Priority
from app.iot.models import QueueState
from app.iot.models import new_message_id
from app.sync.acknowledgement import is_accepted
from app.sync.acknowledgement import is_duplicate
from app.sync.acknowledgement import parse_results
from app.sync.acknowledgement import resolve_status

logger = logging.getLogger(__name__)


# Üstel geri çekilme (backoff) ayarları (§11). Gerçek değerler yapılandırılabilir
# olmalı; burada makul bir başlangıç sınırı koyuyoruz (§19).
RETRY_BASE_SECONDS = 1  # ilk bekleme
RETRY_MAX_SECONDS = 300  # azami bekleme (5 dk)
RETRY_MAX_ATTEMPTS = 8  # bundan sonrası DEAD_LETTER adayı


def compute_backoff_seconds(attempt: int, jitter_ratio: float = 0.2) -> float:
    """Üstel geri çekilme + rastgele gecikme (§11).

    `attempt` 0 tabanlı deneme sayısıdır (0=ilk başarısızlık). Saniye cinsinden
    bekleme: base * 2^attempt, `RETRY_MAX_SECONDS` ile sınırlı. Aynı anda birçok
    cihaz aynı anda doluşturmasın diye üste rastgele jitter eklenir (thundering
    herd'i önler — Senaryo L).

    Args:
        attempt: 0 tabanlı başarısız deneme sayısı.
        jitter_ratio: beklemenin en fazla bu oranı kadar rastgele ek gecikme.

    Returns:
        Beklenecek saniye (>0).
    """
    import random

    base: float = min(RETRY_BASE_SECONDS * (2**attempt), RETRY_MAX_SECONDS)
    jitter = base * jitter_ratio * random.random()
    return base + jitter


class CommunicationManager:
    """
    Haberleşme yönetim sistemi.
    - Yöntemi seçimi (Wi-Fi > GSM > LoRa > Uydu > Yerel)
    - Offline tamponu
    - Senkronizasyon
    """

    # Varsayılan haberleşme öncelikleri
    DEFAULT_PRIORITY = [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.LORA,
        CommunicationMethod.SATELLITE,
        CommunicationMethod.LOCAL_STORAGE,
    ]

    @staticmethod
    def get_communication_priority(device_id: str) -> List[CommunicationMethod]:
        """Cihazın haberleşme yöntemi önceliğini getir."""
        try:
            config = db.communication_config.find_one({"device_id": device_id})
            if config:
                return cast(
                    List[CommunicationMethod],
                    config.get("priority_order", CommunicationManager.DEFAULT_PRIORITY),
                )
        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting communication priority: {e}")

        return CommunicationManager.DEFAULT_PRIORITY

    @staticmethod
    def select_best_method(
        device_id: str, available_methods: List[CommunicationMethod]
    ) -> Optional[CommunicationMethod]:
        """
        En iyi haberleşme yöntemini seç.
        Cihazın tercih sırasına göre en yüksek öncelikli kullanılabilir yöntemi döndür.
        """
        priority = CommunicationManager.get_communication_priority(device_id)

        for method in priority:
            if method in available_methods:
                logger.info(
                    f"Device {device_id}: Selected communication method {method}"
                )
                return method

        logger.warning(
            f"Device {device_id}: No suitable communication method available"
        )
        return CommunicationMethod.LOCAL_STORAGE

    @staticmethod
    def select_connected_method(
        device_id: str,
        method_states: Dict[CommunicationMethod, ConnectionState],
    ) -> Optional[CommunicationMethod]:
        """Gerçekten veri taşıyabilen yöntemi seç (§4.1, §4.2).

        Mevcut `select_best_method` yalnızca "yöntem mevcut mu?" listesine bakar.
        Bu metod ise her yöntemin GERÇEK durumunu (`ConnectionState`) dikkate
        alır: Wi-Fi "bağlı" görünse bile sunucuya ulaşılamıyorsa (DISCONNECTED/
        AUTHENTICATION_FAILED/RATE_LIMITED/MODEM_ERROR) o yöntem atlanır.

        Kural: yalnızca `CONNECTED` veya `DEGRADED` veri taşıyabilir sayılır.
        Hiçbiri uygun değilse `LOCAL_STORAGE` (kuyrukta beklet).

        Args:
            method_states: her yöntemin güncel durumu. Donanım durumunu ölçen
                adaptörler (Aşama 6) bunu doldurur; testlerde sahte verilir.

        Returns:
            Kullanılabilir yöntem veya LOCAL_STORAGE.
        """
        priority = CommunicationManager.get_communication_priority(device_id)
        usable = {ConnectionState.CONNECTED, ConnectionState.DEGRADED}

        # Önce cihazın tercih sırasına göre dene.
        for method in priority:
            if method == CommunicationMethod.LOCAL_STORAGE:
                continue  # son çare, aşağıda
            if method_states.get(method) in usable:
                logger.info(
                    f"Device {device_id}: selected {method.value} "
                    f"(state={method_states[method].value})"
                )
                return method

        # Tercih listesinde olmayan ama durumu iyi olan bir yöntem varsa kullan.
        for method, state in method_states.items():
            if method == CommunicationMethod.LOCAL_STORAGE:
                continue
            if state in usable:
                logger.info(
                    f"Device {device_id}: fallback to {method.value} "
                    f"(state={state.value}, not in priority order)"
                )
                return method

        logger.warning(
            f"Device {device_id}: no usable connection (states="
            f"{ {m.value: s.value for m, s in method_states.items()} }) — "
            f"buffering locally"
        )
        return CommunicationMethod.LOCAL_STORAGE

    @staticmethod
    def is_usable_state(state: ConnectionState) -> bool:
        """Bir durumun veri taşıyıp taşıyamayacağını söyle (§4.2).

        CONNECTED ve DEGRADED taşır; geri kalanlar (CONNECTING, DISCONNECTED,
        AUTHENTICATION_FAILED, MODEM_ERROR, RATE_LIMITED, UNKNOWN) taşımaz.
        """
        return state in (ConnectionState.CONNECTED, ConnectionState.DEGRADED)

    @staticmethod
    def buffer_offline_data(
        device_id: str,
        farm_id: str,
        data_type: str,
        data: Dict[str, Any],
        priority: int = 0,
        priority_level: Optional[Priority] = None,
        message_id: Optional[str] = None,
    ) -> str:
        """
        İnternet olmadığında veriyi kalıcı kuyruğa al (§8).

        Kalıcı kuyruk `db.local_buffer` (MongoDB) üzerindedir; cihaz/gateway
        yeniden başlasa bile korunur. Mesaj YALNIZCA sunucu kabul ettiğinde
        fiziksel olarak silinir (§10.3) — gönderim denendi diye silinmez.

        Args:
            device_id: Cihaz kimliği
            farm_id: Farm kimliği
            data_type: "measurement" veya "event"
            data: Gönderilecek veri
            priority: 0=normal, 1=kritik (geriye dönük uyumluluk)
            priority_level: P0-P3 yeni öncelik modeli (§5); verilmezse
                data_type'e göre türetilir (event→P0, measurement→P2)
            message_id: Yeniden gönderimde korunacak mesaj kimliği (§9);
                verilmezse data içinden veya yeni üretilir.

        Returns:
            Tampon girdisi ID'si
        """
        try:
            # Mesaj kimliği (§9): yeniden denemelerde DEĞİŞMEZ. data içinde
            # varsa onu koru, yoksa data içindeki packet_id/event_id, o da
            # yoksa yeni UUID kullan.
            resolved_message_id = (
                message_id
                or data.get("message_id")
                or data.get("packet_id")
                or data.get("event_id")
            )
            if not resolved_message_id:
                from app.iot.models import new_message_id

                resolved_message_id = new_message_id()

            # P0-P3 öncelik (§5): event→P0, measurement→P2 varsayılanı.
            if priority_level is None:
                priority_level = (
                    Priority.P0_CRITICAL
                    if data_type == "event"
                    else Priority.P2_MEASUREMENT
                )

            buffer_entry = {
                "device_id": device_id,
                "farm_id": farm_id,
                "data_type": data_type,
                "data": data,
                "created_at": datetime.utcnow(),
                "attempted_sync_count": 0,
                "last_sync_attempt": None,
                "priority": priority,
                # Durum makinesi (§8.2): yeni kayıt PENDING ile başlar.
                "state": QueueState.PENDING.value,
                "message_id": resolved_message_id,
                "priority_level": priority_level.value,
                "next_retry_at": None,
                "last_error": None,
            }

            result = db.local_buffer.insert_one(buffer_entry)
            logger.info(
                f"Device {device_id}: Data buffered (type={data_type}, "
                f"priority={priority_level.value}, message_id={resolved_message_id})"
            )
            return str(result.inserted_id)

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error buffering offline data: {e}")
            raise

    @staticmethod
    def get_pending_buffer_data(
        device_id: str, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Gönderilmeyi bekleyen kuyruk kayıtlarını getir (§8, §10.2).

        Sıralama: kritik olaylar önce, sonra oluşturulma zamanı. `next_retry_at`
        zamanı gelmemiş (henüz beklemede) kayıtlar atlanır; `state` alanı
        eksikse (eski kayıt) PENDING kabul edilir (geriye dönük uyumluluk).
        """
        try:
            now = datetime.utcnow()
            # Eski kayıtlarda `state` yoktur -> PENDING sayılır.
            pending = list(
                db.local_buffer.find(
                    {
                        "device_id": device_id,
                        "$or": [
                            {"state": QueueState.PENDING.value},
                            {"state": QueueState.RETRY_WAIT.value},
                            {"state": {"$exists": False}},
                        ],
                        # next_retry_at yoksa ya da zamanı geçmişse al.
                        "$and": [
                            {
                                "$or": [
                                    {"next_retry_at": None},
                                    {"next_retry_at": {"$exists": False}},
                                    {"next_retry_at": {"$lte": now}},
                                ]
                            }
                        ],
                    }
                )
                .sort(
                    [
                        ("priority", -1),
                        ("priority_level", 1),
                        ("created_at", 1),
                    ]
                )
                .limit(limit)
            )

            for item in pending:
                item["_id"] = str(item["_id"])
                # Eski kayıt: state alanını PENDING olarak normalize et.
                item.setdefault("state", QueueState.PENDING.value)

            return pending

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting pending buffer data: {e}")
            return []

    @staticmethod
    def mark_buffer_synced(
        buffer_entry_id: str,
        device_id: str,
        successfully_synced: bool = True,
        error: Optional[str] = None,
        error_kind: Optional[str] = None,
    ) -> bool:
        """
        Kuyruk kaydının gönderim sonucunu işle (§8.2, §10.3, §11).

        Başarılı: kayıt ACKNOWLEDGED olarak işaretlenip fiziksel olarak silinir
        (§10.3 — sunucu kabul ettiğine dair doğrulanabilir sonuç alındı).

        Başarısız: `attempted_sync_count` artar, üstel backoff ile `next_retry_at`
        hesaplanır ve durum RETRY_WAIT olur. Azami deneme (RETRY_MAX_ATTEMPTS)
        aşılırsa DEAD_LETTER'e alınır — sessizce silinmez.

        Kimlik doğrulama / kalıcı şema hatası (`error_kind`) ağ kesintisinden
        ayrılır (§11): anlamsız tekrar yerine hızlı DEAD_LETTER.

        Args:
            error_kind: "auth" (kimlik doğrulama), "schema" (kalıcı şema),
                "network" (geçici) — politika ayrımı için (§11, Senaryo J).
        """
        try:
            if successfully_synced:
                # Önce ACKNOWLEDGED işaretle, sonra fiziksel sil (§10.3).
                db.local_buffer.update_one(
                    {"_id": buffer_entry_id},
                    {
                        "$set": {
                            "state": QueueState.ACKNOWLEDGED.value,
                            "acknowledged_at": datetime.utcnow(),
                        }
                    },
                )
                db.local_buffer.delete_one({"_id": buffer_entry_id})
                logger.info(
                    f"Device {device_id}: Buffer entry {buffer_entry_id} "
                    f"acknowledged and removed"
                )
                return True

            # --- Başarısız gönderim: geri çekilme politikası (§11) ---
            entry = db.local_buffer.find_one({"_id": buffer_entry_id})
            attempts = 0
            if entry:
                attempts = int(entry.get("attempted_sync_count", 0))
            next_attempt = attempts + 1

            # Kimlik/şema hatası: ağ kesintisi DEĞİL; azami denemeye beklemeden
            # DEAD_LETTER (Senaryo J — auth hatası normal kesintiden ayrılır).
            terminal = (
                error_kind in ("auth", "schema") or next_attempt >= RETRY_MAX_ATTEMPTS
            )
            backoff = compute_backoff_seconds(next_attempt)

            update = {
                "$inc": {"attempted_sync_count": 1},
                "$set": {
                    "last_sync_attempt": datetime.utcnow(),
                    "state": (
                        QueueState.DEAD_LETTER.value
                        if terminal
                        else QueueState.RETRY_WAIT.value
                    ),
                    "next_retry_at": (
                        None
                        if terminal
                        else datetime.utcnow() + timedelta(seconds=backoff)
                    ),
                    "last_error": error,
                },
            }
            db.local_buffer.update_one({"_id": buffer_entry_id}, update)

            if terminal:
                logger.error(
                    f"Device {device_id}: Buffer entry {buffer_entry_id} -> "
                    f"DEAD_LETTER (kind={error_kind}, attempts={next_attempt}, "
                    f"error={error})"
                )
            else:
                logger.warning(
                    f"Device {device_id}: Buffer entry {buffer_entry_id} sync "
                    f"failed (attempt {next_attempt}), retry in {backoff:.0f}s"
                )
            return True

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error marking buffer synced: {e}")
            return False

    @staticmethod
    def get_buffer_stats(device_id: str) -> Dict[str, Any]:
        """
        Cihazın tamponu istatistikleri.
        Web paneli kaç veri beklediğini görmek için kullanır.
        """
        try:
            buffer_data = db.local_buffer.find({"device_id": device_id})
            total = 0
            critical_count = 0
            normal_count = 0
            oldest_entry = None

            for entry in buffer_data:
                total += 1
                if entry.get("priority", 0) == 1:
                    critical_count += 1
                else:
                    normal_count += 1

                if oldest_entry is None or entry["created_at"] < oldest_entry:
                    oldest_entry = entry["created_at"]

            return {
                "total_pending": total,
                "critical_events": critical_count,
                "normal_measurements": normal_count,
                "oldest_entry_age_hours": (
                    (datetime.utcnow() - oldest_entry).total_seconds() / 3600
                    if oldest_entry
                    else 0
                ),
            }

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting buffer stats: {e}")
            return {
                "total_pending": 0,
                "critical_events": 0,
                "normal_measurements": 0,
            }

    @staticmethod
    def cleanup_old_buffer_entries(device_id: str, retention_days: int = 7) -> int:
        """
        Çok eski tampon verilerini temizle.
        Örn: 7 gün boyunca senkronize edilemeyen veriler silinir.
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            result = db.local_buffer.delete_many(
                {"device_id": device_id, "created_at": {"$lt": cutoff_date}}
            )

            logger.info(
                f"Device {device_id}: Cleaned up {result.deleted_count} old buffer entries"
            )
            return cast(int, result.deleted_count)

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error cleaning up buffer entries: {e}")
            return 0


class SyncManager:

    @staticmethod
    def check_duplicate(
        device_id: str, packet_id: str, data_type: str = "measurement"
    ) -> bool:
        """
        Aynı packet_id'nin daha önce senkronize edilip edilmediğini kontrol et.
        Tekrar gönderilen paketleri tespit eder.
        """
        try:
            if data_type == "measurement":
                exists = db.sensor_data.find_one(
                    {"device_id": device_id, "packet_id": packet_id}
                )
            elif data_type == "event":
                exists = db.critical_events.find_one(
                    {"device_id": device_id, "event_id": packet_id}
                )
            else:
                return False

            return exists is not None

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error checking duplicate: {e}")
            return False

    @staticmethod
    def record_sync_attempt(
        device_id: str,
        farm_id: str,
        sync_id: str,
        measurements_count: int,
        events_count: int,
        status: str,
        failed_ids: List[str] | None = None,
    ) -> bool:
        """
        Senkronizasyon denemesini kayıt et.
        Başarılı/başarısız senkronizasyonları trace et.
        """
        try:
            sync_record = {
                "sync_id": sync_id,
                "device_id": device_id,
                "farm_id": farm_id,
                "measurements_count": measurements_count,
                "events_count": events_count,
                "status": status,  # "success", "partial", "failed"
                "failed_ids": failed_ids or [],
                "timestamp": datetime.utcnow(),
            }

            db.sync_history.insert_one(sync_record)
            logger.info(
                f"Device {device_id}: Sync attempt recorded (status={status}, measurements={measurements_count}, events={events_count})"
            )
            return True

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error recording sync attempt: {e}")
            return False

    @staticmethod
    def get_sync_status(device_id: str) -> Dict[str, Any]:
        """
        Cihazın senkronizasyon durumunu getir.
        Web paneli cihazın eşitleme halini görmek için kullanır.
        """
        try:
            # Son senkronizasyon denemesi
            last_sync = db.sync_history.find_one(
                {"device_id": device_id}, sort=[("timestamp", -1)]
            )

            # Bekleyen veriler
            pending_count = db.local_buffer.count_documents({"device_id": device_id})

            return {
                "device_id": device_id,
                "last_sync": last_sync,
                "pending_data_count": pending_count,
                "needs_sync": pending_count > 0,
            }

        except (PyMongoError, TypeError, ValueError, KeyError, AttributeError) as e:
            logger.error(f"Error getting sync status: {e}")
            return {
                "device_id": device_id,
                "last_sync": None,
                "pending_data_count": 0,
            }

    @staticmethod
    def run_sync_batch(
        device_id: str,
        farm_id: str,
        transport,
        max_records: int = 100,
        max_bytes: int = 256 * 1024,
    ) -> Dict[str, Any]:
        """Kuyruktaki bekleyen verileri sunucuya senkronize et (§10.2).

        Algoritma (şartname §10.2): öncelikli bekleyen mesajları seç → toplu
        gönder → sunucunun MESAJ BAZLI yanıtını (`results[]`, §13.1) işle →
        kabul edilenleri kuyruktan çıkar, reddedilenleri yeniden planla.
        Kısmi başarı desteklenir (Senaryo E). Yanıt eksik/bozuksa hiçbir mesaj
        kabul sayılmaz; mesajlar idempotent (message_id) olduğundan güvenle
        yeniden gönderilebilir.

        `transport(batch_dict) -> response_dict`: bağlantı katmanından BAĞIMSIZ
        callback (gerçek bağlantı Aşama 6 ConnectionManager'da). Testlerde sahte
        transport verilir; gerçek ağ/hardware gerektirmez.

        Returns: {sync_id, sent, acknowledged, duplicates, rejected, requeued,
            status: success|partial|failed|empty}
        """
        sync_id = new_message_id()
        summary: Dict[str, Any] = {
            "sync_id": sync_id,
            "device_id": device_id,
            "sent": 0,
            "acknowledged": 0,
            "duplicates": 0,
            "rejected": 0,
            "requeued": 0,
            "status": "success",
        }

        pending = CommunicationManager.get_pending_buffer_data(
            device_id, limit=max_records
        )
        if not pending:
            summary["status"] = "empty"
            return summary

        # Batch'i boyut sınırına göre kır (JSON uzunluğu tahmini, §6).
        batch: List[Dict[str, Any]] = []
        approx_bytes = 0
        for entry in pending:
            entry_bytes = len(json.dumps(entry.get("data", {}), default=str))
            if batch and approx_bytes + entry_bytes > max_bytes:
                break
            batch.append(entry)
            approx_bytes += entry_bytes
            if len(batch) >= max_records:
                break

        summary["sent"] = len(batch)

        # IN_FLIGHT işaretle (çökme/kurtarma ipucu, §8.2).
        for entry in batch:
            db.local_buffer.update_one(
                {"_id": entry["_id"]},
                {"$set": {"state": QueueState.IN_FLIGHT.value}},
            )

        # Gönder (bağlantıdan bağımsız transport).
        try:
            response = transport(
                {
                    "device_id": device_id,
                    "farm_id": farm_id,
                    "sync_id": sync_id,
                    "messages": [entry["data"] for entry in batch],
                }
            )
        except (  # bağlantı/aktarım hatası — tüm batch geçici
            PyMongoError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
        ) as exc:
            logger.warning(f"Device {device_id}: sync transport failed: {exc}")
            for entry in batch:
                CommunicationManager.mark_buffer_synced(
                    entry["_id"],
                    device_id,
                    successfully_synced=False,
                    error=str(exc),
                    error_kind="network",
                )
                summary["requeued"] += 1
            summary["status"] = "failed"
            return summary

        # Yanıt doğrulanamazsa hiçbir mesajı kabul sayma (§10.2).
        if not isinstance(response, dict) or "results" not in response:
            logger.warning(
                f"Device {device_id}: sync response missing results[] — requeue all"
            )
            for entry in batch:
                CommunicationManager.mark_buffer_synced(
                    entry["_id"],
                    device_id,
                    successfully_synced=False,
                    error="missing_results",
                    error_kind="network",
                )
                summary["requeued"] += 1
            summary["status"] = "failed"
            return summary

        # Mesaj bazlı sonuçları eşle (§13.1, kısmi başarı).
        result_by_id = parse_results(response)
        for entry in batch:
            mid = entry.get("message_id")
            status = resolve_status(result_by_id, mid)
            if is_accepted(status):
                CommunicationManager.mark_buffer_synced(
                    entry["_id"], device_id, successfully_synced=True
                )
                if is_duplicate(status):
                    summary["duplicates"] += 1
                else:
                    summary["acknowledged"] += 1
            else:
                CommunicationManager.mark_buffer_synced(
                    entry["_id"],
                    device_id,
                    successfully_synced=False,
                    error=f"rejected:{status}",
                    error_kind="schema",
                )
                summary["rejected"] += 1

        if summary["rejected"]:
            summary["status"] = "partial"
        return summary

    @staticmethod
    def make_failover_transport(
        adapters: Dict[CommunicationMethod, Any],
        *,
        timeout: float = 30.0,
    ):
        """`run_sync_batch` transport sözleşmesini karşılayan failover transport üretir.

        Aşama 6 bağlantı yöneticisini (Aşama 2–5 senkronizasyon motoruna)
        birleştiren köprü. Dönen `transport(batch_dict) -> response_dict`
        doğrudan `run_sync_batch(..., transport=...)` argümanına verilir.

        Davranış (şartname §4.1, §10.2, §13.1):
        * Batch sözlüğü JSON bayt dizisine çevrilip adaptörler üzerinden
          öncelik sırasına göre gönderilir (Wi-Fi → GSM → uydu; Senaryo F/G).
        * Hiçbir bağlantı gönderemezse `OSError` yükseltilir; `run_sync_batch`
          bunu ağ hatası sayar ve tüm batch'i yeniden kuyruğa alar (§11).
        * Gönderim başarılı ama adaptör sunucunun mesaj-bazlı kabul yanıtını
          (`results[]`) taşımıyorsa boş sözlük döner; `run_sync_batch` yanıtı
          doğrulayamaz ve güvenli tarafta kalıp hiçbir mesajı kabul saymaz,
          hepsini yeniden kuyruğa alar (§10.2 — kabul, doğrulanabilir yanıt
          şartı). Mesajlar idempotent (message_id) olduğundan güvenle yeniden
          gönderilebilir (§9).

        Args:
            adapters: yöntem → adaptör eşlemesi (donanımdan bağımsız; testlerde
                sahte adaptör verilebilir — §21).
            timeout: her bağlantı denemesi için azami süre (saniye).

        Returns:
            transport(batch_dict) -> response_dict çağrılabilir.
        """
        # Lazy import: app.communication, app.iot.models üzerinden kurulur;
        # modül seviyesinde import etmek olası döngüsel bağımlılık yaratır.
        from app.communication.connection_manager import ConnectionManager

        def transport(batch_dict: Dict[str, Any]) -> Dict[str, Any]:
            device_id = str(batch_dict.get("device_id") or "")
            payload = {
                "device_id": device_id,
                "farm_id": batch_dict.get("farm_id"),
                "sync_id": batch_dict.get("sync_id"),
                "messages": batch_dict.get("messages", []),
            }
            data = json.dumps(payload, default=str).encode("utf-8")
            failover = ConnectionManager.send_with_failover(
                device_id, adapters, data, timeout=timeout
            )
            if not failover.succeeded:
                raise OSError(
                    f"Device {device_id}: no connection available after "
                    f"{len(failover.attempts)} attempt(s) — requeue batch"
                )
            # Sunucu yanıtı yoksa boş sözlük: run_sync_batch "results" alamayınca
            # güvenli tarafta kalıp tümünü yeniden kuyruğa alar (§10.2).
            return failover.response if failover.response is not None else {}

        return transport
