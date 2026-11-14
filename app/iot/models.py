"""
ESP32 Haberleşme Veri Modelleri ve Schema Tanımlamaları.
Normal ölçüm, kritik event, cihaz durumu, senkronizasyon verilerini içerir.
"""

from datetime import UTC
from datetime import datetime
from enum import Enum
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel
from pydantic import Field


class CommunicationMethod(str, Enum):
    """Haberleşme yöntemleri."""

    WIFI = "wifi"
    LORA = "lora"
    GSM = "gsm"
    SATELLITE = "satellite"
    LOCAL_STORAGE = "local_storage"


# Şema sürümü: paket biçimi değiştikçe artar. Sunucu desteklemediği
# sürümleri bilinçli reddeder (bkz. §7, §13.1). Tek kaynak buradadır;
# adaptörler/endpoint'ler bunu import eder, sabit yazmaz.
SCHEMA_VERSION = 1


class Priority(str, Enum):
    """Mesaj öncelik seviyeleri (§5).

    P0 kritik olaydan P3 tanılama/log'a kadar. Sayı karşılığı sıralama ve
    yaşlanma (aging) politikası için kullanılır; düşük öncelikli verinin
    sonsuza kadar kuyrukta beklemesini önlemek üzere `rank` alanı vardır.
    """

    P0_CRITICAL = "P0"
    P1_OPERATIONAL = "P1"
    P2_MEASUREMENT = "P2"
    P3_DIAGNOSTIC = "P3"

    @property
    def rank(self) -> int:
        """Küçük = daha acil. Kuyruk sıralaması ve yaşlanma eşikleri için."""
        return {
            Priority.P0_CRITICAL: 0,
            Priority.P1_OPERATIONAL: 1,
            Priority.P2_MEASUREMENT: 2,
            Priority.P3_DIAGNOSTIC: 3,
        }[self]


def new_message_id() -> str:
    """Benzersiz mesaj kimliği üret.

    UUID4 — cihaz saatine bağımlı değil, bu yüzden yanlış saatli cihazlarda
    bile çakışmaz. Yeniden gönderimde aynı kimlik korunur (§9): kimlik
    yeniden denemelerde DEĞİŞMEZ, sunucu bu kimlikle mükerrer kaydı tanır.
    """
    return str(uuid4())


class ClockReliability(str, Enum):
    """Cihaz saatinin güvenilirliği (§7).

    Cihazın gerçek saati bilinmiyorsa zaman damgası kesin/doğruymuş gibi
    sunulmamalıdır. `measured_at` alanı bu güvenilirliğe göre yorumlanır.
    """

    NTP_SYNCED = "ntp"  # NTP/SNTP ile doğrulandı
    RTC = "rtc"  # cihaz RTC'si (güç kesintisinde kayabilir)
    UPTIME = "uptime"  # boot'tan beri sayan sayaç, mutlak zaman DEĞİL
    UNKNOWN = "unknown"  # saat hiç doğrulanmadı


# Zaman damgasının mutlak zaman olarak güvenilir sayılacağı değerler.
# UPTIME mutlak zaman değildir; UNKNOWN hiç doğrulanmamıştır (§7, Senaryo K).
ABSOLUTE_TIME_TRUST = frozenset({ClockReliability.NTP_SYNCED, ClockReliability.RTC})


def has_absolute_time_trust(clock: "ClockReliability | str | None") -> bool:
    """Cihaz zamanı mutlak zaman olarak güvenilir mi? (Senaryo K)

    NTP_SYNCED ve RTC güvenilirdir; UPTIME/UNKNOWN/bilinmeyen değerlerde
    cihazın verdiği zaman damgası kesin/doğru gibi sunulmamalıdır (§7):
    sunucu alım zamanı birincil, cihaz değeri ikincil (raporlanmış) kabul
    edilir.
    """
    if isinstance(clock, ClockReliability):
        return clock in ABSOLUTE_TIME_TRUST
    try:
        return ClockReliability(str(clock)) in ABSOLUTE_TIME_TRUST
    except ValueError:
        return False


def resolve_measurement_time(
    reported_time: "datetime | None",
    clock: "ClockReliability | str | None",
    server_received_at: "datetime",
) -> "tuple[datetime, bool, 'datetime | None']":
    """Ölçümün zamanını güvenilirlik bilgisine göre çözümleyer (Senaryo K).

    Dönüş: `(effective_time, is_trusted, reported_time_if_untrusted)`.

    - Mutlak güven varsa cihaz zamanı birincildir.
    - Güven yoksa (UPTIME/UNKNOWN/bilinmeyen) `server_received_at` birincil
      zaman olur; cihaz zamanı kaybolmaz, ikincil alan olarak döner.
    - Cihaz zamanı hiç verilmemişse sunucu zamanı kullanılır.
    """
    if reported_time is None:
        return server_received_at, False, None
    if has_absolute_time_trust(clock):
        return reported_time, True, None
    return server_received_at, False, reported_time


class QueueState(str, Enum):
    """Kalıcı kuyruktaki mesaj durumları (§8.2).

    Geçişler (§10.2):
        PENDING → IN_FLIGHT → ACKNOWLEDGED      (başarı)
        IN_FLIGHT → RETRY_WAIT → PENDING         (geçici hata, yeniden dene)
        * → DEAD_LETTER                           (kalıcı hata / azami deneme)

    Not: burada kalıcı kuyruk MongoDB tabanlıdır (db.local_buffer). Kuyruk
    YALNIZCA sunucunun mesajı kabul ettiğine dair doğrulanabilir yanıt
    alındığında fiziksel olarak temizlenir; gönderim denendi diye silinmez.
    """

    PENDING = "pending"  # gönderilmeyi bekliyor
    IN_FLIGHT = "in_flight"  # gönderim sürüyor (çökme/kurtarma için işaretli)
    ACKNOWLEDGED = "acknowledged"  # sunucu kabul etti (kontrollü temizlik öncesi)
    RETRY_WAIT = "retry_wait"  # geçici hata; `next_retry_at` zamanına kadar bekle
    DEAD_LETTER = "dead_letter"  # kalıcı hata / azami deneme (operatör incelemesi)


class ConnectionState(str, Enum):
    """Bağlantı durumları (§4.2).

    Her modemde aynı şekilde ölçülemeyebilir (§4.2). Wi-Fi "bağlı" olmak
    internetin çalıştığı anlamına gelmez — bu yüzden bağlantı kontrolü yalnızca
    "bağlanabildim" ile sınırlı tutulmaz; uygun olduğunda sunucuya ulaşılabilirlik
    / DNS / HTTP yanıtı gibi kontroller kullanılır (DEGRADED ayrımı için).
    """

    CONNECTED = "connected"  # sunucuya ulaşılabilir, veri akıyor
    DEGRADED = "degraded"  # bağlantı var ama yavaş/kısmi/kesintili
    DISCONNECTED = "disconnected"  # bağlantı yok
    CONNECTING = "connecting"  # bağlantı kuruluyor
    AUTHENTICATION_FAILED = "authentication_failed"  # kimlik/parola reddedildi
    MODEM_ERROR = "modem_error"  # donanım/sürücü hatası
    RATE_LIMITED = "rate_limited"  # operatör/sunucu kısıtlıyor
    UNKNOWN = "unknown"  # durum ölçülemedi


class EventSeverity(str, Enum):
    """Olay şiddet seviyeleri."""

    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class DeviceStatus(str, Enum):
    """Cihaz durum kodları."""

    ONLINE = "online"
    OFFLINE = "offline"
    SYNCING = "syncing"
    LOW_BATTERY = "low_battery"
    SENSOR_ERROR = "sensor_error"


# ===== NORMAL ÖLÇÜM VERİSİ =====


class MessageBase(BaseModel):
    """Ortak mesaj zarfı (§7).

    Tüm haberleşme modülleri (Wi-Fi/GSM/uydu/LoRa/gateway) bu ortak kimliği
    paylaşır. LoRa gibi kısıtlı kanallarda gereksiz alanlar sıkıştırılmış ikili
    protokole çevrilir (§7); burada JSON/sunucu tarafı kanonik biçimdir.

    Alanların hiçbiri mevcut API sözleşmesini bozmaz: hepsi default'ludur,
    eskiden gelen `packet_id`/`event_id` tabanlı istemciler çalışmaya devam
    eder.
    """

    # Benzersiz mesaj kimliği — yeniden gönderimde DEĞİŞMEZ (§9). UUID4,
    # cihaz saatine bağlı olmadığından yanlış saatte bile çakışmaz.
    message_id: str = Field(default_factory=new_message_id)

    # Paket biçimi sürümü; sunucu desteklemediğini bilinçli reddeder (§13.1).
    schema_version: int = Field(default=SCHEMA_VERSION)

    # Cihaz içi monotonik sayaç (0,1,2,…). Saat güvenilmezse sıralama ve
    # eksik-paket tespiti için ipucu; sunucu zorunlu kılmaz.
    sequence_number: Optional[int] = None

    # Öncelik (§5). Düşük öncelikli verinin kuyrukta sonsuza kadar beklemesini
    # önlemek için `rank` (0=acil) ile sıralanır.
    priority: Priority = Field(default=Priority.P2_MEASUREMENT)

    # Cihaz saatinin güvenilirliği. `timestamp` (measured_at) bu alana göre
    # yorumlanır; UNKNOWN ise kesin/doğruymuş gibi değerlendirilmez (§7, Senaryo K).
    clock_reliability: ClockReliability = Field(default=ClockReliability.UNKNOWN)

    # LoRa/gateway üzerinden gelmişse köprü kimliği; doğrudan bağlantıda None.
    gateway_id: Optional[str] = None


class SensorReading(BaseModel):
    """Tek sensör okuması."""

    sensor_type: str  # "temperature", "humidity", "soil_moisture", etc.
    value: float
    unit: str
    timestamp: datetime


class NormalMeasurementPacket(MessageBase):
    """Saatlik normal ölçüm paketi (tarihsel veri).

    `packet_id` geriye dönük uyumluluk için korunur (mevcut `comms_api.py` ve
    testler onu kullanır); yeni istemciler `message_id` taşır. Sunucu tarafında
    mükerrer önleme her ikisini de kabul eder (§9, Aşama 4).
    """

    device_id: str
    farm_id: str
    packet_id: str = Field(default_factory=lambda: str(datetime.now(UTC).timestamp()))
    packet_type: str = "measurement"
    timestamp: datetime
    readings: List[SensorReading]
    battery_level: Optional[int] = None  # 0-100
    signal_strength: Optional[int] = None
    firmware_version: str
    synced: bool = False
    synced_at: Optional[datetime] = None


# ===== KRİTİK EVENT VERİSİ =====


class CriticalEvent(MessageBase):
    """Kritik olay kaydı (acil durum).

    Varsayılan öncelik P0 (kritik). `event_id` geriye dönük uyumluluk için
    korunur; yeni istemciler `message_id` taşır.
    """

    device_id: str
    farm_id: str
    event_id: str = Field(default_factory=lambda: str(datetime.now(UTC).timestamp()))
    event_type: (
        str  # "high_temperature", "low_soil_moisture", "sensor_disconnected", etc.
    )
    severity: EventSeverity
    timestamp: datetime
    sensor_type: Optional[str] = None
    value: Optional[float] = None
    threshold: Optional[float] = None
    message: str
    location: Optional[Dict[str, float]] = None  # {"lat": 39.9, "lon": 32.8}
    synced: bool = False
    synced_at: Optional[datetime] = None
    priority: Priority = Field(default=Priority.P0_CRITICAL)


# ===== CİHAZ DURUMU =====


class DeviceHealthStatus(BaseModel):
    """Cihaz sağlık durumu ve meta bilgileri."""

    device_id: str
    farm_id: str
    status: DeviceStatus
    battery_level: int  # 0-100
    signal_strength: int  # 0-100 or dBm
    last_successful_communication: datetime
    communication_method: CommunicationMethod
    pending_sync_count: int  # Senkronize bekleyen veri sayısı
    last_critical_event: Optional[CriticalEvent] = None
    firmware_version: str
    uptime_seconds: int
    local_storage_usage: float  # % (0-100)


# ===== SENKRONIZASYON =====


class SyncBatch(BaseModel):
    """Toplu senkronizasyon paketi."""

    device_id: str
    farm_id: str
    sync_id: str = Field(default_factory=lambda: str(datetime.now(UTC).timestamp()))
    timestamp: datetime
    measurements: List[NormalMeasurementPacket]
    events: List[CriticalEvent]
    device_status: DeviceHealthStatus


class SyncAcknowledgement(BaseModel):
    """Senkronizasyon onayı."""

    sync_id: str
    device_id: str
    status: str  # "success", "partial", "failed"
    processed_measurements: int
    processed_events: int
    failed_ids: Optional[List[str]] = None
    timestamp: datetime


# ===== HABERLEŞME YÖNETİMİ =====


class CommunicationPriority(BaseModel):
    """Haberleşme yöntemi öncelikleri."""

    device_id: str
    priority_order: List[CommunicationMethod] = [
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.LORA,
        CommunicationMethod.SATELLITE,
        CommunicationMethod.LOCAL_STORAGE,
    ]
    retry_count: int = 3
    retry_delay_seconds: int = 60
    timeout_seconds: int = 30


# ===== YEREL TAMPONLAMA =====


class LocalBufferEntry(BaseModel):
    """Kalıcı kuyruktaki (MongoDB `local_buffer`) veri kaydı (§8).

    `db.local_buffer` kalıcıdır: cihaz/gateway yeniden başlasa bile kuyruk
    korunur. Sunucu kabul etmeden mesaj fiziksel olarak silinmez (§10.3).
    """

    entry_id: str
    device_id: str
    data_type: str  # "measurement" or "event"
    data: Dict[str, Any]  # Normal measurement veya critical event
    created_at: datetime

    # Durum makinesi (§8.2). Eski kayıtlarda alan yoktur; okurken `state`
    # eksikse PENDING kabul edilir (geriye dönük uyumluluk).
    state: QueueState = Field(default=QueueState.PENDING)

    # Sunucu kabul ettiğinde işaretlenir; fiziksel silme bundan sonra olur.
    acknowledged_at: Optional[datetime] = None

    # Yeniden deneme takibi (§11). `next_retry_at` geçtikçe yeniden denenir.
    attempted_sync_count: int = 0
    last_sync_attempt: Optional[datetime] = None
    next_retry_at: Optional[datetime] = None
    last_error: Optional[str] = None

    # Geriye dönük uyumluluk: 0=normal, 1=kritik (eski `buffer_offline_data`).
    priority: int = 0

    # Yeni mesaj modeliyle uyum için P0-P3 önceliği (opsiyonel; yaşlanma §5).
    priority_level: Optional[Priority] = None
