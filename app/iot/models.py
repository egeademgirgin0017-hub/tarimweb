"""
ESP32 Haberleşme Veri Modelleri ve Schema Tanımlamaları.
Normal ölçüm, kritik event, cihaz durumu, senkronizasyon verilerini içerir.
"""

from datetime import datetime
from enum import Enum
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pydantic import BaseModel
from pydantic import Field


class CommunicationMethod(str, Enum):
    """Haberleşme yöntemleri."""

    WIFI = "wifi"
    LORA = "lora"
    GSM = "gsm"
    SATELLITE = "satellite"
    LOCAL_STORAGE = "local_storage"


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


class SensorReading(BaseModel):
    """Tek sensör okuması."""

    sensor_type: str  # "temperature", "humidity", "soil_moisture", etc.
    value: float
    unit: str
    timestamp: datetime


class NormalMeasurementPacket(BaseModel):
    """Saatlik normal ölçüm paketi (tarihsel veri)."""

    device_id: str
    farm_id: str
    packet_id: str = Field(default_factory=lambda: str(datetime.utcnow().timestamp()))
    packet_type: str = "measurement"
    timestamp: datetime
    readings: List[SensorReading]
    battery_level: Optional[int] = None  # 0-100
    signal_strength: Optional[int] = None
    firmware_version: str
    synced: bool = False
    synced_at: Optional[datetime] = None


# ===== KRİTİK EVENT VERİSİ =====


class CriticalEvent(BaseModel):
    """Kritik olay kaydı (acil durum)."""

    device_id: str
    farm_id: str
    event_id: str = Field(default_factory=lambda: str(datetime.utcnow().timestamp()))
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
    sync_id: str = Field(default_factory=lambda: str(datetime.utcnow().timestamp()))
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
    """Yerel tampondaki veri kaydı."""

    entry_id: str
    device_id: str
    data_type: str  # "measurement" or "event"
    data: Dict[str, Any]  # Normal measurement veya critical event
    created_at: datetime
    attempted_sync_count: int = 0
    last_sync_attempt: Optional[datetime] = None
    priority: int = 0  # 0=normal, 1=high (kritik event)
