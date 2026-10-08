# IoT route modules - split from app/iot/routes.py

from .device import iot_bp as device_bp
from .ota import iot_bp as ota_bp
from .sensor import iot_bp as sensor_bp

__all__ = ["device_bp", "sensor_bp", "ota_bp"]
