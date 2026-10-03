"""Cihaz karşılaştırma (/api/compare) uçlarının testleri."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from conftest import auth_headers
from conftest import register_and_login

from app.database import db
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


def setup_two_devices(client):
    token = register_and_login(client)
    dev_a = register_device_and_token(client, token, device_name="Cihaz A")
    dev_b = register_device_and_token(client, token, device_name="Cihaz B")
    return token, dev_a["device_id"], dev_b["device_id"]


def insert_reading(device_id, temperature, hours_ago):
    """Okumayı doğrudan test DB'sine yazar (UTC naive timestamp)."""
    ts = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours_ago)
    db.sensor_readings.insert_one(
        {
            "metadata": {"device_id": device_id},
            "timestamp": ts,
            "temperature": temperature,
            "humidity": 50,
            "soil_moisture": 40,
            "light": 500,
        }
    )


def test_compare_requires_params(client):
    token, dev_a, dev_b = setup_two_devices(client)

    # Parametre eksik
    resp = client.get("/api/compare/devices", headers=auth_headers(token))
    assert resp.status_code == 400

    # Aynı cihaz
    resp = client.get(
        f"/api/compare/devices?device_a={dev_a}&device_b={dev_a}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 400


def test_compare_device_not_found(client):
    token, dev_a, _ = setup_two_devices(client)
    fake = "600000000000000000000000"
    resp = client.get(
        f"/api/compare/devices?device_a={dev_a}&device_b={fake}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 404


def test_compare_devices_stats(client):
    token, dev_a, dev_b = setup_two_devices(client)

    # Cihaz A: 20C (2 okuma), Cihaz B: 30C (1 okuma)
    insert_reading(dev_a, 20.0, 5)
    insert_reading(dev_a, 22.0, 10)
    insert_reading(dev_b, 30.0, 5)

    resp = client.get(
        f"/api/compare/devices?device_a={dev_a}&device_b={dev_b}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()

    assert body["device_a"]["total_readings"] == 2
    assert body["device_b"]["total_readings"] == 1
    assert body["device_a"]["temperature"]["avg"] == 21.0
    assert body["device_a"]["temperature"]["max"] == 22.0

    # Özet: toprak nemi eşit (40-40) -> "Esit"; sıcaklıkta B daha yüksek (30 > 21) -> B kazanır
    summary = {s["metric"]: s for s in body["summary"]}
    assert summary["Toprak Nemi (%)"]["better"] == "Esit"
    assert summary["Sicaklik (C)"]["better"] == "B"


def test_compare_other_users_device_rejected(client):
    """Başka kullanıcının cihazı karşılaştırmada kullanılamamalı."""
    token_a, dev_a, _ = setup_two_devices(client)

    register_user(client, email="baska@ciftci.com")
    token_b = login_and_token(client, email="baska@ciftci.com")
    dev_other = register_device_and_token(
        client, token_b, device_name="Başkasının Cihazı"
    )["device_id"]

    resp = client.get(
        f"/api/compare/devices?device_a={dev_a}&device_b={dev_other}",
        headers=auth_headers(token_a),
    )
    assert resp.status_code == 404


def test_compare_chart_series(client):
    token, dev_a, dev_b = setup_two_devices(client)

    insert_reading(dev_a, 25.0, 3)
    insert_reading(dev_b, 28.0, 3)

    resp = client.get(
        f"/api/compare/devices/chart?device_a={dev_a}&device_b={dev_b}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    body = resp.get_json()

    assert body["device_a"]["name"] == "Cihaz A"
    assert len(body["device_a"]["temperature"]) == 1
    assert body["device_a"]["temperature"][0]["value"] == 25.0
    assert body["device_b"]["temperature"][0]["value"] == 28.0
    assert body["device_a"]["temperature"][0]["timestamp"].endswith("Z")
