"""IoT modülü - ESP32 ve benzeri cihaz yönetimi."""

from app.iot.comms_api import iot_bp  # noqa: F401
from app.iot.comms_manager import CommunicationManager  # noqa: F401
from app.iot.models import SCHEMA_VERSION  # noqa: F401
from app.iot.models import CommunicationMethod  # noqa: F401
from app.iot.models import ConnectionState  # noqa: F401
from app.iot.models import Priority  # noqa: F401
from app.iot.models import QueueState  # noqa: F401
from app.iot.routes import device_bp
from app.iot.routes import ota_bp
from app.iot.routes import sensor_bp

__all__ = ["device_bp", "sensor_bp", "ota_bp"]
