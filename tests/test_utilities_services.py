"""Saf yardımcı fonksiyon ve servis testleri (mongomock ile, gerçek DB gerektirmez)."""
from datetime import datetime, UTC

from bson import ObjectId
import mongomock
import pytest

from app.utilities import clean_str, parse_object_id, to_json_safe
from app.schemas import coerce_float, require_fields
from app.services import notifications
from app.services.weather import get_irrigation_advice


# ---------- utilities ----------

def test_clean_str():
    assert clean_str("  merhaba  ") == "merhaba"
    assert clean_str(None) is None
    assert clean_str("", "varsayılan") == "varsayılan"
    assert clean_str(123) == "123"


def test_parse_object_id():
    oid = ObjectId()
    assert parse_object_id(str(oid)) == oid
    assert parse_object_id(oid) == oid
    assert parse_object_id("gecersiz-id") is None
    assert parse_object_id(None) is None


def test_to_json_safe():
    doc = {
        "_id": ObjectId("6161c31c66b0c98abcf4c0f0"),
        "ts": datetime(2024, 1, 1, 12, 30),
        "nested": {"items": [1, 2, ObjectId("6161c31c66b0c98abcf4c0f1")]},
    }
    out = to_json_safe(doc)
    assert out["_id"] == "6161c31c66b0c98abcf4c0f0"
    assert out["ts"] == "2024-01-01T12:30:00Z"
    assert out["nested"]["items"][2] == "6161c31c66b0c98abcf4c0f1"


def test_coerce_float_and_require_fields():
    data = {"no": "12.5", "txt": "abc"}
    assert coerce_float(data, "no") == 12.5
    assert coerce_float(data, "txt") is None
    assert coerce_float(data, "yok", 3) == 3
    assert require_fields(data, "no", "yok") == ["yok"]


# ---------- services (mongomock) ----------

@pytest.fixture()
def mock_db(monkeypatch):
    client = mongomock.MongoClient()
    mdb = client["test_notifications"]
    monkeypatch.setattr(notifications, "db", mdb)
    mdb.users.insert_one({"_id": ObjectId("6161c31c66b0c98abcf4c0f0"), "settings": {"alert_soil_low": True}})
    return mdb


def test_create_notification(mock_db):
    result = notifications.create_notification(
        ObjectId("6161c31c66b0c98abcf4c0f0"), "soil_low", device_id="dev1"
    )
    doc = mock_db.notifications.find_one({"_id": result.inserted_id})
    assert doc is not None
    assert doc["user_id"] == ObjectId("6161c31c66b0c98abcf4c0f0")
    assert doc["read"] is False


def test_evaluate_reading_threshold(mock_db):
    user_id = ObjectId("6161c31c66b0c98abcf4c0f0")
    # toprak nemi eşik altı (25) -> soil_low bildirimi
    ids = notifications.evaluate_reading(user_id, "dev1", "farm1", {"soil_moisture": 10})
    assert mock_db.notifications.count_documents({"type": "soil_low"}) == 1
    assert len(ids) == 1
    # cooldown: 60 dk içinde aynı tip tekrar üretilmez
    notifications.evaluate_reading(user_id, "dev1", "farm1", {"soil_moisture": 12})
    assert mock_db.notifications.count_documents({"type": "soil_low"}) == 1


def test_evaluate_reading_disabled_setting(mock_db):
    user_id = ObjectId("6161c31c66b0c98abcf4c0f0")
    mock_db.users.update_one({"_id": user_id}, {"$set": {"settings": {"alert_soil_low": False}}})
    notifications.evaluate_reading(user_id, "dev1", "farm1", {"soil_moisture": 5})
    assert mock_db.notifications.count_documents({"type": "soil_low"}) == 0


def test_record_irrigation_event(mock_db):
    user_id = ObjectId("6161c31c66b0c98abcf4c0f0")
    valve = {"_id": ObjectId(), "name": "Vana 1", "farm_id": "farm1"}
    # varsayılan ayar kapalıyken bildirim üretilmez
    mock_db.users.update_one({"_id": user_id}, {"$set": {"settings": {"alert_irrigation_done": False}}})
    assert notifications.record_irrigation_event(user_id, valve, "kapalı") is None
    # ayar açıkken üretilir
    mock_db.users.update_one({"_id": user_id}, {"$set": {"settings": {"alert_irrigation_done": True}}})
    nid = notifications.record_irrigation_event(user_id, valve, "kapalı")
    assert nid is not None
    assert mock_db.notifications.count_documents({"type": "irrigation_done"}) == 1


# ---------- weather service ----------

def test_irrigation_advice_rain_expected():
    """Yağmur bekleniyorsa sulama önerilmez."""
    weather = {
        "success": True,
        "temperature": 25,
        "humidity": 60,
        "description":"hafif yağmur",
        "rain_probability": 80
    }
    advice = get_irrigation_advice(weather, 40)
    assert advice["irrigate"] is False
    assert "Yağmur" in advice["reason"]


def test_irrigation_advice_dry_hot():
    """Sıcak ve kuru hafta sulama önerilir."""
    weather = {
        "success": True,
        "temperature": 35,
        "humidity": 30,
        "description":"açık",
        "rain_probability": 0
    }
    advice = get_irrigation_advice(weather, 20)
    assert advice["irrigate"] is True
    assert advice["priority"] in ("high", "medium")


def test_irrigation_advice_soil_wet():
    """Toprak nemli ise sulama gereksiz."""
    weather = {
        "success": True,
        "temperature": 22,
        "humidity": 50,
        "description":"açık",
        "rain_probability": 0
    }
    advice = get_irrigation_advice(weather, 70)
    assert advice["irrigate"] is False
    assert "nemli" in advice["reason"].lower() or "Toprak" in advice["reason"]


def test_irrigation_advice_no_weather_data():
    """Hava durumu verisi yoksa bilinmiyor döner."""
    advice = get_irrigation_advice({"success": False}, 30)
    assert advice["advice"] == "Bilinmiyor"


def test_irrigation_advice_cool_humid():
    """Serin ve nemli hava ise sulama gereksiz."""
    weather = {
        "success": True,
        "temperature": 15,
        "humidity": 80,
        "description":"bulutlu",
        "rain_probability": 10
    }
    advice = get_irrigation_advice(weather, 40)
    assert advice["irrigate"] is False
    assert "serin" in advice["reason"].lower()
