"""IoT modülü - ESP32 ve benzeri cihaz yönetimi."""

from app.iot.routes import device_bp
from app.iot.routes import ota_bp
from app.iot.routes import sensor_bp
from app.iot.comms_manager import CommunicationManager
from app.iot.models import (
    CommunicationMethod,
    ConnectionState,
    Priority,
    QueueState,
    SCHEMA_VERSION,
)
from app.iot.comms_api import iot_bp


__all__ = ["device_bp", "sensor_bp", "ota_bp"]
