"""IoT modülü - ESP32 ve benzeri cihaz yönetimi."""

from app.iot.routes import device_bp, sensor_bp, ota_bp

__all__ = ["device_bp", "sensor_bp", "ota_bp"]
