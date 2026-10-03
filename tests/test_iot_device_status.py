"""IoT cihaz durum ucu: PUT /api/iot/devices/<device_id>/status

Regresyonlar:
1) Enum dogrulamasi yoktu — veritabanina her turlu bir status yazilabiliyordu
   (ayni siniftan hata PATCH /api/devices/<id>/status yolunda closingilmisti).
2) Cihaz her telemetri gonderisinde status alanini gondermek zorunda degil
   (yalnizca batarya/sinyal). Eski kod "status": data.get("status") ile
   $set yaptigi icin status gelmediginde alan None ile eziliyor, yani
   cihazin gecerli durumu veritabaninda siliniyordu.
3) Gecersiz status reddedildiginde yazma yapilmamali (kalici bozulma olmamali).
"""

import pytest

from app.core.security import hash_device_token

DEVICE_ID = "IOT-STATUS-DEV-1"
DEVICE_TOKEN = "iot-status-token-abc123"


@pytest.fixture
def iot_device(client, mongodb):
    """device-token ile taninan, 'online' durumunda bir cihaz kaydeder."""
    mongodb.devices.delete_many({"device_id": DEVICE_ID})
    mongodb.devices.insert_one(
        {
            "device_id": DEVICE_ID,
            "device_token_hash": hash_device_token(DEVICE_TOKEN),
            "status": "online",
            "user_id": "iot-status-owner",
            "farm_id": None,
        }
    )
    yield {"device_id": DEVICE_ID, "headers": {"device-token": DEVICE_TOKEN}}
    mongodb.devices.delete_many({"device_id": DEVICE_ID})


def _current_status(mongodb):
    return mongodb.devices.find_one({"device_id": DEVICE_ID})["status"]


def test_status_enum_dogrulanir(client, mongodb, iot_device):
    """Gecersiz status 400 ile reddedilmeli, DB'ye yazilmamali."""
    resp = client.put(
        f"/api/iot/devices/{DEVICE_ID}/status",
        json={"status": "uydurma_durum", "battery_level": 80},
        headers=iot_device["headers"],
    )

    assert resp.status_code == 400
    assert "Geçersiz status" in resp.get_json()["message"]
    # Kirli deger kalici olmamali
    assert _current_status(mongodb) == "online"


def test_status_yoksa_mevcut_durum_silinmez(client, mongodb, iot_device):
    """Yalnizca batarya telemetrisi: status gelmezse mevcut durum korunmali."""
    resp = client.put(
        f"/api/iot/devices/{DEVICE_ID}/status",
        json={"battery_level": 55, "signal_strength": -70},
        headers=iot_device["headers"],
    )

    assert resp.status_code == 200
    # Govde de basarili islem bildirmeli (null donen bos 200 bir regresyon).
    assert resp.get_json()["status"] == "success"
    assert _current_status(mongodb) == "online"

    # Telemetri alanlari yine yazilmali
    doc = mongodb.devices.find_one({"device_id": DEVICE_ID})
    assert doc["battery_level"] == 55
    assert doc["signal_strength"] == -70


def test_gecerli_status_yazilir(client, mongodb, iot_device):
    """Gecerli bir enum degeri yazilmali."""
    resp = client.put(
        f"/api/iot/devices/{DEVICE_ID}/status",
        json={"status": "maintenance"},
        headers=iot_device["headers"],
    )

    assert resp.status_code == 200
    # 200 donen ucun gonderdigi govde de dogrulanmali. Bu uc cihazin
    # gercek durumunu degil, islem sonucunu ("success") bildirir;
    # kalicilik ayrica _current_status ile denetlenir.
    assert resp.get_json()["status"] == "success"
    assert _current_status(mongodb) == "maintenance"


def test_bos_payload_durumu_sifirlamaz(client, mongodb, iot_device):
    """Hem status hem telemetri yoksa alan null'a dusurulmemeli."""
    resp = client.put(
        f"/api/iot/devices/{DEVICE_ID}/status",
        json={},
        headers=iot_device["headers"],
    )

    assert resp.status_code == 200
    # Govde de eski durumun silinmedigini bildirmeli (null degil).
    assert resp.get_json()["status"] == "success"
    assert _current_status(mongodb) == "online"


def test_gecersiz_token_reddedilir(client, mongodb, iot_device):
    """Baska bir cihaza ait olmayan token 401/403 vermeli, veri degismemeli."""
    resp = client.put(
        f"/api/iot/devices/{DEVICE_ID}/status",
        json={"status": "offline"},
        headers={"device-token": "yanlis-token"},
    )

    assert resp.status_code in (401, 403)
    assert _current_status(mongodb) == "online"
