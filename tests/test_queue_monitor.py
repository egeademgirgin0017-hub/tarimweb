# -*- coding: utf-8 -*-
"""TOPRAK — QueueMonitor testleri (app/monitoring/queue_monitor.py) + tamamlayıcılar.

`QueueMonitor` kalıcı kuyruğun (`local_buffer`) durumlarını izler: toplam,
kapasite yüzdesi, uyarı/kritik eşikleri, en eski bekleyen mesajın yaşı ve
denetim kaydı (audit log).

Ayrıca `ConnectionMonitor`'ün mevcut testlerde kapsanmayan iki dalını tamamlar:
* `_get_connection_status` — cihaz bulunamadığında (satır 144)
* `generate_report` — insan-okur rapor üretimi (satır 158-172)

Tümü sahte DB (`@patch(...db)`) ile çalışır — gerçek MongoDB GEREKTİRMEZ (Kural 13/15).
"""

from datetime import datetime
from datetime import timedelta
from unittest.mock import patch

import pytest

from app.monitoring.queue_monitor import QueueMonitor


def _aggregate_states(states):
    """`_get_queue_counts`/`_get_queue_stats`'in beklediği aggregate çıktısı."""
    return [{"_id": state, "count": count} for state, count in states.items()]


# ===== QueueMonitor.get_queue_status =====


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_below_thresholds(mock_db):
    """Doluluk eşiklerin altındayken warning/critical False döner."""
    mock_db.local_buffer.aggregate.return_value = _aggregate_states(
        {"pending": 100, "acknowledged": 400}
    )

    monitor = QueueMonitor(warning_pct=80, critical_pct=95)
    status = monitor.get_queue_status("dev-1", capacity=1000)

    assert status["device_id"] == "dev-1"
    assert status["total"] == 500
    assert status["capacity"] == 1000
    assert status["capacity_percent"] == 50.0
    assert status["by_state"] == {"pending": 100, "acknowledged": 400}
    assert status["capacity_warning"] is False
    assert status["capacity_critical"] is False


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_warning_threshold(mock_db):
    """Doluluk warning eşiğine ulaşınca capacity_warning True, critical False."""
    mock_db.local_buffer.aggregate.return_value = _aggregate_states({"pending": 850})

    monitor = QueueMonitor(warning_pct=80, critical_pct=95)
    status = monitor.get_queue_status("dev-1", capacity=1000)

    assert status["capacity_percent"] == 85.0
    assert status["capacity_warning"] is True
    assert status["capacity_critical"] is False


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_critical_threshold(mock_db):
    """Doluluk critical eşiğine ulaşınca hem warning hem critical True."""
    mock_db.local_buffer.aggregate.return_value = _aggregate_states({"pending": 960})

    monitor = QueueMonitor(warning_pct=80, critical_pct=95)
    status = monitor.get_queue_status("dev-1", capacity=1000)

    assert status["capacity_percent"] == 96.0
    assert status["capacity_warning"] is True
    assert status["capacity_critical"] is True


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_uses_default_capacity_when_none(mock_db):
    """capacity verilmezse varsayılan kapasite (50000) kullanılır."""
    mock_db.local_buffer.aggregate.return_value = _aggregate_states({"pending": 100})

    monitor = QueueMonitor()
    status = monitor.get_queue_status("dev-1")

    assert status["capacity"] == 50000
    assert status["capacity_percent"] == 0.2


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_zero_capacity_falls_back_to_default(mock_db):
    """capacity=0 'falsy' sayılır; kod varsayılan kapasiteye (50000) düşer.

    Böylece sıfıra bölme oluşmaz (`capacity > 0` koruması için). Bu, `capacity or
    default` deseninin bilinçli bir sonucudur: çağıran "kapasite yok" demek
    isterse hiç geçmemeli; burada test sınır davranışını sabitler.
    """
    mock_db.local_buffer.aggregate.return_value = _aggregate_states({"pending": 100})

    monitor = QueueMonitor()
    status = monitor.get_queue_status("dev-1", capacity=0)

    # 0 varsayılana düştü -> kapasite 50000, yüzde 0.2.
    assert status["capacity"] == 50000
    assert status["capacity_percent"] == 0.2


@patch("app.monitoring.queue_monitor.db")
def test_queue_status_empty_queue(mock_db):
    """Kuyruk boşsa toplam 0, yüzde 0, eşikler False."""
    mock_db.local_buffer.aggregate.return_value = []

    monitor = QueueMonitor()
    status = monitor.get_queue_status("dev-1")

    assert status["total"] == 0
    assert status["capacity_percent"] == 0.0
    assert status["by_state"] == {}


# ===== QueueMonitor.get_oldest_pending_age =====


@patch("app.monitoring.queue_monitor.db")
def test_oldest_pending_age_computed(mock_db):
    """En eski bekleyen mesajın yaşı saniye olarak hesaplanır."""
    mock_db.local_buffer.find_one.return_value = {
        "created_at": datetime.utcnow() - timedelta(seconds=120)
    }

    monitor = QueueMonitor()
    age = monitor.get_oldest_pending_age("dev-1")

    assert 115 <= age <= 125  # tolerans


@patch("app.monitoring.queue_monitor.db")
def test_oldest_pending_age_no_pending_returns_minus_one(mock_db):
    """Bekleyen mesaj yoksa -1 döner."""
    mock_db.local_buffer.find_one.return_value = None

    monitor = QueueMonitor()
    assert monitor.get_oldest_pending_age("dev-1") == -1


@patch("app.monitoring.queue_monitor.db")
def test_oldest_pending_age_never_negative(mock_db):
    """Gelecek tarihli created_at (saat kayması) negatif yaş üretmez; 0'a oturur."""
    mock_db.local_buffer.find_one.return_value = {
        "created_at": datetime.utcnow() + timedelta(seconds=30)
    }

    monitor = QueueMonitor()
    assert monitor.get_oldest_pending_age("dev-1") == 0


# ===== QueueMonitor.get_audit_log =====


@patch("app.monitoring.queue_monitor.db")
def test_audit_log_returns_entries_and_timestamp(mock_db):
    """Denetim kaydı cihaz kimliği, kayıtlar ve ISO 'Z' zaman damgası içerir."""
    entries = [
        {"_id": "e1", "data_type": "measurement", "state": "acknowledged"},
        {"_id": "e2", "data_type": "alarm", "state": "pending"},
    ]
    mock_db.local_buffer.aggregate.return_value = entries

    monitor = QueueMonitor()
    log = monitor.get_audit_log("dev-1", limit=10)

    assert log["device_id"] == "dev-1"
    assert log["entries"] == entries
    assert log["generated_at"].endswith("Z")


@patch("app.monitoring.queue_monitor.db")
def test_audit_log_empty(mock_db):
    """Kuyruk boşken denetim kaydı boş liste döner."""
    mock_db.local_buffer.aggregate.return_value = []

    monitor = QueueMonitor()
    log = monitor.get_audit_log("dev-1")

    assert log["entries"] == []


# ===== ConnectionMonitor._get_connection_status: cihaz bulunamadı (§18) =====


@patch("app.monitoring.connection_monitor.db")
def test_connection_status_unknown_device(mock_db):
    """Cihaz kaydı yoksa connection 'unavailable/disconnected' bildirir."""
    from app.monitoring.connection_monitor import ConnectionMonitor

    mock_db.devices.find_one.return_value = None
    mock_db.local_buffer.aggregate.return_value = []
    mock_db.critical_events.count_documents.return_value = 0
    mock_db.local_buffer.count_documents.return_value = 0
    mock_db.local_buffer.find_one.return_value = None

    monitor = ConnectionMonitor()
    status = monitor.get_status("missing-dev")

    assert status["connection"]["available"] is False
    assert status["connection"]["method"] == "unknown"
    assert status["connection"]["state"] == "disconnected"
    # Cihaz profili de boş/unknown döner.
    assert status["device_profile"]["profile_id"] == ""
    assert status["device_profile"]["status"] == "unknown"


# ===== ConnectionMonitor.generate_report (§18) =====


@patch("app.monitoring.connection_monitor.db")
def test_generate_report_contains_key_fields(mock_db):
    """İnsan-okur rapor bağlantı, kuyruk ve kritik olay alanlarını içerir."""
    from app.monitoring.connection_monitor import ConnectionMonitor

    mock_db.local_buffer.aggregate.return_value = _aggregate_states(
        {"pending": 3, "in_flight": 1, "acknowledged": 10, "dead_letter": 2}
    )
    mock_db.devices.find_one.return_value = {
        "profile_id": "p1",
        "status": "active",
        "communication_method": "wifi",
        "local_storage_usage": 42.5,
    }
    mock_db.critical_events.count_documents.return_value = 4
    mock_db.local_buffer.count_documents.return_value = 0
    mock_db.local_buffer.find_one.return_value = None

    monitor = ConnectionMonitor()
    report = monitor.generate_report("dev-1")

    assert "Connection report for device_id=dev-1" in report
    assert "Connection method: wifi" in report
    assert "Connection state: connected" in report
    assert "Pending messages: 3" in report
    assert "In flight: 1" in report
    assert "Acknowledged: 10" in report
    assert "Dead letter: 2" in report
    assert "Critical events in last 5 min: 4" in report
