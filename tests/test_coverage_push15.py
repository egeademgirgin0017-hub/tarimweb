"""Kapsam bosluklari: sensor servisi ve otomasyon olay isleyicisi."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from bson import ObjectId

from app.services.sensor_service import SensorService

# --------------------------------------------------------- sensor service


def test_sensor_measurement_validation_errors():
    service = SensorService("dev-1")
    with pytest.raises(ValueError):
        service.create_measurement_packet("bilinmeyen", 1.0)
    with pytest.raises(ValueError):
        service.create_measurement_packet("temperature", "abc")
    with pytest.raises(ValueError):
        service.create_measurement_packet("temperature", 999.0)

    packet = service.create_measurement_packet("temperature", 25.0)
    assert packet["priority"] == "P2"


def test_sensor_enqueue_and_batch():
    service = SensorService("dev-1")
    fake = MagicMock()
    fake.enqueue.return_value = "entry-1"
    service._queue = fake
    assert service.enqueue({"message_id": "m1"}) == "entry-1"
    assert fake.enqueue.call_args.kwargs["priority_level"] is None

    service2 = SensorService("dev-2")
    with patch("app.storage.local_queue.LocalQueue") as mock_queue:
        mock_queue.return_value.enqueue.return_value = "entry-2"
        assert service2.enqueue({"message_id": "m2"}) == "entry-2"
    assert mock_queue.called

    batch = service.create_batch(
        [
            {"type": "temperature", "value": 25.0},
            {"type": "humidity", "value": 50.0},
        ]
    )
    assert batch["total"] == 2
    assert len(batch["messages"]) == 2
    assert batch["batch_id"].startswith("batch-")


# ------------------------------------------------------------- automation


@patch("app.services.automation.automation_engine")
@patch("app.services.automation.db")
def test_handle_irrigation_completed_paths(mock_db, mock_engine):
    from app.services.automation import handle_irrigation_completed

    handle_irrigation_completed({})
    handle_irrigation_completed({"field_id": "gecersiz"})

    mock_db.fields.find_one.return_value = None
    handle_irrigation_completed({"field_id": str(ObjectId())})

    mock_db.fields.find_one.return_value = {"farm_id": None}
    mock_db.devices.find.return_value = []
    handle_irrigation_completed({"field_id": str(ObjectId())})
    assert not mock_engine.evaluate_all.called

    mock_db.fields.find_one.return_value = {"farm_id": ObjectId()}
    mock_db.devices.find.return_value = [{"device_id": "d1"}, {}]
    mock_db.sensor_readings.find_one.return_value = None
    handle_irrigation_completed({"field_id": str(ObjectId())})
    assert not mock_engine.evaluate_all.called

    mock_db.sensor_readings.find_one.return_value = {"soil_moisture": 10}
    handle_irrigation_completed({"field_id": str(ObjectId())})
    assert mock_engine.evaluate_all.called
