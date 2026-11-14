"""notification_center evalüasyonu ve uyarı mantığı testleri."""

import pytest

from ai.services.notification_center import NotificationCenter


def test_notification_center_import():
    """notification_center modülü import edilebilmeli."""
    from ai.services import notification_center  # noqa: F401

    assert hasattr(notification_center, "NotificationCenter")
    assert callable(notification_center.NotificationCenter)


def test_notification_center_initialization():
    """NotificationCenter başlatıldığında şablonlar ve kuyruk oluşturulmalı."""
    nc = NotificationCenter()
    assert isinstance(nc.templates, dict)
    assert nc.queue == []
    assert nc.sent_history == []


def test_notification_templates_loaded():
    """Varsayılan şablonlar yüklenmeli."""
    nc = NotificationCenter()
    assert "irrigation_alert" in nc.templates
    assert "anomaly_alert" in nc.templates


def test_notification_send_valid_template():
    """Geçerli bir şablonla bildirim gönderilmeli (SMTP yoksa test modunda sent)."""
    nc = NotificationCenter()
    result = nc.send(
        template_id="irrigation_alert",
        to="iftah@ciftlik.com",
        context={
            "device_id": "D1",
            "minutes": 30,
            "reason": "Toprak kuru",
            "confidence": 0.85,
        },
    )
    assert result["status"] in ("queued", "sent")
    assert result["template_id"] == "irrigation_alert"
    assert result["to"] == "iftah@ciftlik.com"


def test_notification_send_unknown_template_raises():
    """Bilinmeyen şablon ValueError firlatmalı."""
    nc = NotificationCenter()
    with pytest.raises(ValueError, match="Bilinmeyen bildirim sablonu"):
        nc.send(
            template_id="nonexistent_template",
            to="user@example.com",
            context={},
        )


def test_notification_process_queue():
    """Kuyruk işlenebilmeli."""
    nc = NotificationCenter()
    nc.send(
        template_id="irrigation_alert",
        to="iftah@ciftlik.com",
        context={
            "device_id": "D1",
            "minutes": 30,
            "reason": "Toprak kuru",
            "confidence": 0.85,
        },
    )
    status = nc.process_queue()
    assert "sent" in status
    assert "failed" in status
    assert "remaining" in status
