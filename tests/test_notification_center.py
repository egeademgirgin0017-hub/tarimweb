\"\"\"notification_center evalüasyonu ve uyarı mantığı testleri.\"\"\"
import pytest

from ai.services.notification_center import NotificationCenter


def test_notification_center_import():
    \"\"\"notification_center modülü import edilebilmeli.\"\"\"
    from ai.services import notification_center  # noqa: F401


def test_notification_center_initialization():
    \"\"\"NotificationCenter başlatıldığında yapılandırılmış olmalı.\"\"\"
    nc = NotificationCenter()
    assert nc.subscribers == {}
    assert nc.rate_limit == 100


def test_notification_subscribe():
    \"\"\"Subscriber kaydedildiğinde dinleyici eklentisi çalışmalı.\"\"\"
    nc = NotificationCenter()
    nc.subscribe("sensor.temp", "client_a")
    assert "sensor.temp" in nc.subscribers
    assert "client_a" in nc.subscribers["sensor.temp"]


def test_notification_unsubscribe():
    \"\"\"Subscriber iptal edildiğinde dinleyici kaldırılmalı.\"\"\"
    nc = NotificationCenter()
    nc.subscribe("sensor.temp", "client_a")
    nc.unsubscribe("sensor.temp", "client_a")
    assert "sensor.temp" not in nc.subscribers or "client_a" not in nc.subscribers.get("sensor.temp", [])


def test_notification_send_valid():
    \"\"\"Geçerli bir bildirimi göndermesi gerekir.\"\"\"
    nc = NotificationCenter()
    result = nc.send("sensor.temp", {"temp": 25, "status": "normal"})
    assert result is True