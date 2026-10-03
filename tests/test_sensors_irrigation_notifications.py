"""Sensör verisi, simülasyon, sulama ve bildirim uçlarının testleri."""

from conftest import auth_headers
from conftest import register_and_login

from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


def full_setup(client):
    """Kullanıcı + tarla + cihaz üretir.

    9.52: dördüncü değer olarak cihazın kendi kimliğini de döndürür.
    Sensör okuması `metadata.device_id` ile etiketlendiği için, "okuma
    gerçekten tabloya yazıldı mı" sorusunu cihaza özel sorgulamak gerekiyor.
    """
    token = register_and_login(client)
    headers = auth_headers(token)

    farm_resp = client.post(
        "/api/farms", json={"name": "Sulama Tarlası"}, headers=headers
    )
    farm_id = farm_resp.get_json()["farm_id"]

    device = register_device_and_token(client, token, farm_id=farm_id)
    return headers, farm_id, device["device_token"], str(device["device_id"])


def test_sensor_data_flow(client):
    headers, farm_id, device_token, device_id = full_setup(client)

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

    # 9.52: 201 yeterli değildi — okuma gerçekten tabloya yazıldı mı?
    # Gövde + veritabanı kaydı kanıtlanır. Şekil app/sensors/routes.py ile
    # birebir eşleşiyor: ölçümler DÜZ alanlarda, cihaz kimliği
    # `metadata.device_id` içinde saklanıyor.
    assert resp.get_json()["message"] == "Veri kaydedildi"

    from app.database import db

    kayit = db.sensor_readings.find_one(
        {"metadata.device_id": device_id}, sort=[("timestamp", -1)]
    )
    assert kayit is not None, "201 döndü ama sensör kaydı veritabanında yok"
    assert kayit["soil_moisture"] == 38, kayit
    assert kayit["temperature"] == 24.5, kayit
    assert kayit["humidity"] == 61, kayit
    assert kayit["metadata"]["user_id"], kayit["metadata"]

    # Aralık dışı değer reddedilir VE yanlışlıkla kaydedilmez
    resp = client.post(
        "/api/sensors/data",
        json={"soil_moisture": 150},
        headers={"device-token": device_token},
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "Geçersiz sensör verisi"
    assert (
        db.sensor_readings.count_documents({"soil_moisture": 150}) == 0
    ), "400 dönen geçersiz okuma veritabanına yazıldı"


def test_sensor_data_triggers_alert_notification(client):
    headers, farm_id, device_token, _device_id = full_setup(client)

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
    headers, farm_id, device_token, _device_id = full_setup(client)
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
    headers, farm_id, device_token, _device_id = full_setup(client)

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
    headers, farm_id, device_token, _device_id = full_setup(client)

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
    headers, farm_id, device_token, _device_id = full_setup(client)
    resp = client.delete("/api/irrigation/600000000000000000000000", headers=headers)
    assert resp.status_code == 404


def test_irrigation_valve_validation_errors(client):
    """Vana oluşturma doğrulama hataları ve sahiplik kontrolü."""
    headers, farm_id, device_token, _device_id = full_setup(client)

    # name zorunlu
    resp = client.post("/api/irrigation", json={"farm_id": farm_id}, headers=headers)
    assert resp.status_code == 400

    # Geçersiz tarla id -> 404
    resp = client.post(
        "/api/irrigation", json={"name": "V1", "farm_id": "gecersiz"}, headers=headers
    )
    assert resp.status_code == 404

    # Başka kullanıcının tarlası -> 404
    register_user(client, email="diger@ciftci.com")
    token2 = login_and_token(client, email="diger@ciftci.com")
    resp = client.post(
        "/api/irrigation",
        json={"name": "V2", "farm_id": farm_id},
        headers=auth_headers(token2),
    )
    assert resp.status_code == 404

    # Geçersiz durum değeri "kapalı"ya normalize edilir
    resp = client.post(
        "/api/irrigation",
        json={"name": "V3", "status": "PATLAK"},
        headers=headers,
    )
    assert resp.status_code == 201
    valve_id = resp.get_json()["valve_id"]

    resp = client.get(f"/api/irrigation/{valve_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "kapalı"

    # acik -> açık normalizasyonu
    resp = client.post(
        "/api/irrigation", json={"name": "V4", "status": "acik"}, headers=headers
    )
    assert resp.status_code == 201
    resp = client.get(f"/api/irrigation/{resp.get_json()['valve_id']}", headers=headers)
    assert resp.get_json()["status"] == "açık"


def test_irrigation_valve_get_not_found_and_invalid_id(client):
    headers, farm_id, device_token, _device_id = full_setup(client)

    assert client.get("/api/irrigation/gecersiz-id", headers=headers).status_code == 404
    assert (
        client.get(
            "/api/irrigation/600000000000000000000000", headers=headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            "/api/irrigation/gecersiz-id", json={"status": "açık"}, headers=headers
        ).status_code
        == 404
    )


def test_irrigation_rules_crud_flow(client):
    """Otomatik sulama kuralı oluştur/güncelle/sil akışı."""
    headers, farm_id, device_token, _device_id = full_setup(client)

    valve_resp = client.post(
        "/api/irrigation",
        json={"name": "Kural Vanası", "farm_id": farm_id},
        headers=headers,
    )
    valve_id = valve_resp.get_json()["valve_id"]

    # Zorunlu alan
    assert (
        client.post("/api/irrigation/rules", json={}, headers=headers).status_code
        == 400
    )

    # Eşik aralık dışı
    resp = client.post(
        "/api/irrigation/rules",
        json={"valve_id": valve_id, "soil_below": 150},
        headers=headers,
    )
    assert resp.status_code == 400

    # Eşik tipi hatalı
    resp = client.post(
        "/api/irrigation/rules",
        json={"valve_id": valve_id, "soil_below": "dusuk"},
        headers=headers,
    )
    assert resp.status_code == 400

    # Bozuk vana id
    resp = client.post(
        "/api/irrigation/rules",
        json={"valve_id": "gecersiz", "soil_below": 30},
        headers=headers,
    )
    assert resp.status_code == 404

    # Var olmayan vana
    resp = client.post(
        "/api/irrigation/rules",
        json={"valve_id": "600000000000000000000000", "soil_below": 30},
        headers=headers,
    )
    assert resp.status_code == 404

    # Başarılı oluşturma
    resp = client.post(
        "/api/irrigation/rules",
        json={"valve_id": valve_id, "soil_below": 30},
        headers=headers,
    )
    assert resp.status_code == 201
    rule_id = resp.get_json()["rule"]["_id"]
    assert resp.get_json()["rule"]["soil_below"] == 30.0

    # Listeleme
    resp = client.get("/api/irrigation/rules", headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    # Güncelleme (enabled kapat + eşik değiştir)
    resp = client.patch(
        f"/api/irrigation/rules/{rule_id}",
        json={"soil_below": 45, "enabled": False},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["soil_below"] == 45.0
    assert resp.get_json()["enabled"] is False

    # Geçersiz eşik ile güncelleme
    resp = client.patch(
        f"/api/irrigation/rules/{rule_id}", json={"soil_below": -5}, headers=headers
    )
    assert resp.status_code == 400

    # Boş gövde ile güncelleme (değişiklik yok, yine 200)
    resp = client.patch(f"/api/irrigation/rules/{rule_id}", json={}, headers=headers)
    assert resp.status_code == 200

    # Geçersiz id ile güncelleme/silme
    assert (
        client.patch(
            "/api/irrigation/rules/gecersiz", json={}, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.delete("/api/irrigation/rules/gecersiz", headers=headers).status_code
        == 404
    )
    assert (
        client.patch(
            "/api/irrigation/rules/600000000000000000000000", json={}, headers=headers
        ).status_code
        == 404
    )

    # Silme
    resp = client.delete(f"/api/irrigation/rules/{rule_id}", headers=headers)
    assert resp.status_code == 200
    assert client.get("/api/irrigation/rules", headers=headers).get_json()["count"] == 0

    # Tekrar silme -> 404
    assert (
        client.delete(f"/api/irrigation/rules/{rule_id}", headers=headers).status_code
        == 404
    )


def test_irrigation_valve_schedule_and_partial_updates(client):
    """Zamanlı sulama ayarı ve kısmi vana güncellemeleri."""
    headers, farm_id, device_token, _device_id = full_setup(client)

    valve_id = client.post(
        "/api/irrigation",
        json={"name": "Programli Vana", "farm_id": farm_id},
        headers=headers,
    ).get_json()["valve_id"]

    # schedule zorunlu
    assert (
        client.post(
            f"/api/irrigation/{valve_id}/schedule", json={}, headers=headers
        ).status_code
        == 400
    )

    # duration_minutes sayısal değil
    resp = client.post(
        f"/api/irrigation/{valve_id}/schedule",
        json={"schedule": "05:30", "duration_minutes": "uzun"},
        headers=headers,
    )
    assert resp.status_code == 400

    # Başarılı zamanlama
    resp = client.post(
        f"/api/irrigation/{valve_id}/schedule",
        json={"schedule": "05:30", "duration_minutes": 20},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["schedule"] == "05:30"
    assert resp.get_json()["duration_minutes"] == 20

    # Bozuk/var olmayan vana id
    assert (
        client.post(
            "/api/irrigation/gecersiz/schedule",
            json={"schedule": "06:00"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/irrigation/600000000000000000000000/schedule",
            json={"schedule": "06:00"},
            headers=headers,
        ).status_code
        == 404
    )

    # Kısmi güncelleme: name + schedule + bekliyor durumu
    resp = client.patch(
        f"/api/irrigation/{valve_id}",
        json={"name": "Yeni Ad", "schedule": "", "status": "bekliyor"},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["name"] == "Yeni Ad"
    assert body["schedule"] is None
    assert body["status"] == "bekliyor"

    # Boş gövde: değişiklik yok, 200
    assert (
        client.patch(
            f"/api/irrigation/{valve_id}", json={}, headers=headers
        ).status_code
        == 200
    )


def test_notifications_read_flow(client):
    headers, farm_id, device_token, _device_id = full_setup(client)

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
