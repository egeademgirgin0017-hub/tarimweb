"""
API Request/Response şemaları - OpenAPI dokümantasyonu için tip tanımları.
"""

from dataclasses import dataclass
from dataclasses import field
from datetime import datetime
from typing import Any
from typing import List
from typing import Optional


def coerce_float(
    data: dict, key: str, default: Optional[float] = None
) -> Optional[float]:
    """Dictionary'den float değer al, geçersizse default döndür.

    Args:
        data: Kaynak dictionary
        key: Aranan anahtar
        default: Geçersiz değer durumunda döndürülecek varsayılan değer

    Returns:
        Float değer veya default
    """
    value = data.get(key)
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def require_fields(data: dict, *fields: str) -> Optional[str]:
    """Zorunlu alanların kontrolü.

    Args:
        data: Kontrol edilecek dictionary
        *fields: Zorunlu alan isimleri

    Returns:
        Eksik alan adı veya None (tamamsa)
    """
    for f in fields:
        if f not in data or data[f] is None:
            return f
    return None


@dataclass
class ApiResponse:
    """Standart API yanıtı"""

    success: bool = True
    message: str = ""
    data: Optional[Any] = None
    error: Optional[str] = None
    meta: Optional[dict] = None


@dataclass
class PaginationMeta:
    """Pagination meta verisi"""

    page: int = 1
    per_page: int = 20
    total: int = 0
    pages: int = 0

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def has_prev(self) -> bool:
        return self.page > 1


@dataclass
class FarmSchema:
    """Çiftlik şeması"""

    id: str = ""
    name: str = ""
    city: str = ""
    district: str = ""
    area_hectare: float = 0.0
    owner_id: str = ""
    field_count: int = 0
    device_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class FieldSchema:
    """Tarla şeması"""

    id: str = ""
    name: str = ""
    farm_id: str = ""
    area_hectare: float = 0.0
    crop_id: Optional[str] = None
    crop_name: Optional[str] = None
    coordinates: List[List[float]] = field(default_factory=list)
    soil_type: Optional[str] = None


@dataclass
class CropSchema:
    """Ürün şeması"""

    id: str = ""
    name: str = ""
    category: str = ""
    planting_season: str = ""
    harvest_season: str = ""
    water_requirement: Optional[str] = None
    temperature_range: Optional[dict] = None


@dataclass
class DeviceSchema:
    """IoT cihaz şeması"""

    id: str = ""
    name: str = ""
    device_type: str = ""
    farm_id: str = ""
    field_id: Optional[str] = None
    status: str = "offline"
    last_seen: Optional[datetime] = None
    battery_level: Optional[int] = None
    sensors: List[str] = field(default_factory=list)


@dataclass
class SensorReadingSchema:
    """Sensör okuma şeması"""

    id: str = ""
    device_id: str = ""
    sensor_type: str = ""
    value: float = 0.0
    unit: str = ""
    timestamp: Optional[datetime] = None
    is_anomaly: bool = False


@dataclass
class WeatherDataSchema:
    """Hava durumu şeması"""

    temperature: float = 0.0
    feels_like: float = 0.0
    humidity: int = 0
    pressure: int = 0
    wind_speed: float = 0.0
    wind_direction: int = 0
    description: str = ""
    icon: str = ""
    city: str = ""
    timestamp: Optional[datetime] = None


@dataclass
class IrrigationScheduleSchema:
    """Sulama programı şeması"""

    id: str = ""
    field_id: str = ""
    farm_id: str = ""
    start_time: Optional[datetime] = None
    duration_minutes: int = 0
    frequency: str = "daily"
    is_active: bool = True
    moisture_threshold: Optional[float] = None


@dataclass
class NotificationSchema:
    """Bildirim şeması"""

    id: str = ""
    user_id: str = ""
    type: str = ""
    title: str = ""
    message: str = ""
    is_read: bool = False
    data: Optional[dict] = None
    created_at: Optional[datetime] = None


@dataclass
class UserPreferencesSchema:
    """Kullanıcı tercihleri şeması"""

    user_id: str = ""
    language: str = "tr"
    units: str = "metric"
    notifications_enabled: bool = True
    email_notifications: bool = True
    push_notifications: bool = True
    theme: str = "light"
