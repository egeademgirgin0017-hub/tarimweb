"""Sensör verisi, simülasyon, sulama ve bildirim uçlarının testleri."""

from tests.conftest import (
    register_user,
    login_and_token,
    auth_headers,
    register_device_and_token,
)


def full_setup(client):
    """Kullanıcı + tarla + cihaz üretir; (token, device_token) döndürür."""
    register_user(client)
    token = login_and_token(client)
    headers = auth_headers(token)

    farm_resp = client.post(
        "/api/farms", json={"name": "Sulama Tarlası"}, headers=headers
    )
    farm_id = farm_resp.get_json()["farm_id"]

    device = register_device_and_token(client, token, farm_id=farm_id)
    return headers, farm_id, device["device_token"]


def test_sensor_data_flow(client):
    headers, farm_id, device_token = full_setup(client)

    # Geçersiz device-token
    resp = client.post(
        "/api/sensors/data", json={"temperature": 24}, headers={"device-token": "bad"}
    )
    assert resp.status_code == 401

    # Normal okuma
    resp = client.post(
        "/api/sensors/data",
        json={"temperature": 24.5, "humidity": 61, "soil_moisture": 38, "light": 720},
        headers={"device-token": device_token},
    )
    assert resp.status_code == 201

    # Aralık dışı değer reddedilir
    resp = client.post(
        "/api/sensors/data",
        json={"soil_moisture": 150},
        headers={"device-token": device_token},
    )
    assert resp.status_code == 400


def test_sensor_data_triggers_alert_notification(client):
    headers, farm_id, device_token = full_setup(client)

    # Düşük toprak nemi (eşik 25) -> soil_low bildirimi olmalı
    resp = client.post(
        "/api/sensors/data",
        json={"soil_moisture": 10, "temperature": 22, "humidity": 40, "light": 300},
        headers={"device-token": device_token},
    )
    assert resp.status_code == 201

    # Yüksek sıcaklık (eşik 40) -> high_temp bildirimi
    resp = client.post(
        "/api/sensors/data",
        json={"soil_moisture": 50, "temperature": 45, "humidity": 40, "light": 300},
        headers={"device-token": device_token},
    )
    assert resp.status_code == 201

    resp = client.get("/api/notifications", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()
    types = {n["type"] for n in body["notifications"]}
    assert "soil_low" in types
    assert "high_temp" in types


def test_sensor_simulate_and_analytics(client):
    headers, farm_id, device_token = full_setup(client)
    device_id = client.get("/api/devices", headers=headers).get_json()["devices"][0][
        "_id"
    ]

    resp = client.post(
        "/api/sensors/simulate",
        json={"device_id": device_id, "count": 12},
        headers=headers,
    )
    assert resp.status_code == 201
    assert resp.get_json()["count"] == 12

    # Analytics özeti
    resp = client.get("/api/analytics/summary", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["devices"]["total"] == 1
    assert body["sensor_readings"] == 12

    # Zaman serisi
    resp = client.get("/api/analytics/readings?device_id=" + device_id, headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 12
    assert resp.get_json()["avg"]["soil_moisture"] is not None


def test_irrigation_valve_and_notification(client):
    headers, farm_id, device_token = full_setup(client)

    # Vana oluştur
    resp = client.post(
        "/api/irrigation",
        json={
            "name": "Vana 1",
            "farm_id": farm_id,
            "schedule": "06:00",
            "status": "kapalı",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    valve_id = resp.get_json()["valve_id"]

    resp = client.get("/api/irrigation", headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    # Aç (bildirim: alert_irrigation_done varsayılan False, eşik üretmez)
    resp = client.patch(
        f"/api/irrigation/{valve_id}", json={"status": "açık"}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "açık"

    # Kapa
    resp = client.patch(
        f"/api/irrigation/{valve_id}", json={"status": "kapalı"}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "kapalı"

    # Geçersiz durum
    resp = client.patch(
        f"/api/irrigation/{valve_id}", json={"status": "patlak"}, headers=headers
    )
    assert resp.status_code == 400


def test_irrigation_valve_delete(client):
    """Vana silme (DELETE) testi."""
    headers, farm_id, device_token = full_setup(client)

    # Vana oluştur
    resp = client.post(
        "/api/irrigation",
        json={"name": "Vana Sil", "farm_id": farm_id, "schedule": "08:00"},
        headers=headers,
    )
    assert resp.status_code == 201
    valve_id = resp.get_json()["valve_id"]

    # Sil
    resp = client.delete(f"/api/irrigation/{valve_id}", headers=headers)
    assert resp.status_code == 200

    # Silindikten sonra liste boş olmalı
    resp = client.get("/api/irrigation", headers=headers)
    assert resp.get_json()["count"] == 0


def test_irrigation_valve_delete_not_found(client):
    """Var olmayan vana silme testi."""
    headers, farm_id, device_token = full_setup(client)
    resp = client.delete("/api/irrigation/600000000000000000000000", headers=headers)
    assert resp.status_code == 404


def test_notifications_read_flow(client):
    headers, farm_id, device_token = full_setup(client)

    # Uyarı üret
    client.post(
        "/api/sensors/data",
        json={"soil_moisture": 8},
        headers={"device-token": device_token},
    )

    resp = client.get("/api/notifications", headers=headers)
    notif = resp.get_json()["notifications"][0]

    # Okundu yap
    resp = client.patch(
        f"/api/notifications/{notif['_id']}", json={"read": True}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.get_json()["read"] is True

    # read-all
    resp = client.post("/api/notifications/read-all", json={}, headers=headers)
    assert resp.status_code == 200

    # hepsi okundu
    resp = client.get("/api/notifications", headers=headers)
    assert resp.get_json()["unread"] == 0
