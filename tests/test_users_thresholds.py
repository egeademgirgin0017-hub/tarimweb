"""Uyarı eşikleri (/api/users/thresholds) uçlarının testleri.

Regresyon: frontend (ayarlar.html) ve mobil uygulama bu yolu çağırıyordu ama
endpoint hiç tanımlı değildi; istek `/api/users/<user_id>` route'una düşüp
`thresholds` geçersiz ObjectId sayıldığı için 400 dönüyordu.
"""

from app.services.notifications import ALERT_TYPES
from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user


def setup_user(client):
    register_user(client)
    return login_and_token(client)


def test_thresholds_requires_auth(client):
    resp = client.get("/api/users/thresholds")
    assert resp.status_code == 401


def test_thresholds_returns_defaults(client):
    token = setup_user(client)
    resp = client.get("/api/users/thresholds", headers=auth_headers(token))
    assert resp.status_code == 200

    thresholds = resp.get_json()["thresholds"]
    # Varsayılanlar tek kaynaktan (ALERT_TYPES[...]["threshold"]) gelir
    assert thresholds == {
        key: template["threshold"] for key, template in ALERT_TYPES.items()
    }


def test_thresholds_put_persists_and_reads_back(client):
    token = setup_user(client)
    headers = auth_headers(token)

    resp = client.put(
        "/api/users/thresholds",
        json={"soil_low": 30, "high_temp": 45, "low_light": 80},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["thresholds"] == {"soil_low": 30, "high_temp": 45, "low_light": 80}
    assert set(body["updated"]) == {"soil_low", "high_temp", "low_light"}

    # Kalıcılık: tekrar okunduğunda aynı olmalı
    resp = client.get("/api/users/thresholds", headers=headers)
    assert resp.get_json()["thresholds"]["soil_low"] == 30
    assert resp.get_json()["thresholds"]["high_temp"] == 45


def test_thresholds_partial_merge(client):
    """İki ayrı güncelleme birbirini silmemeli (merge davranışı)."""
    token = setup_user(client)
    headers = auth_headers(token)

    client.put("/api/users/thresholds", json={"soil_low": 20}, headers=headers)
    client.put("/api/users/thresholds", json={"high_temp": 50}, headers=headers)

    resp = client.get("/api/users/thresholds", headers=headers)
    thresholds = resp.get_json()["thresholds"]
    assert thresholds["soil_low"] == 20
    assert thresholds["high_temp"] == 50


def test_thresholds_out_of_range_rejected(client):
    token = setup_user(client)
    headers = auth_headers(token)

    for payload in (
        {"soil_low": 999},
        {"soil_low": 0},
        {"high_temp": 5},
        {"low_light": -1},
    ):
        resp = client.put("/api/users/thresholds", json=payload, headers=headers)
        assert resp.status_code == 400, payload


def test_thresholds_non_numeric_rejected(client):
    token = setup_user(client)
    headers = auth_headers(token)

    for payload in ({"soil_low": True}, {"soil_low": "30"}, {"high_temp": None}):
        resp = client.put("/api/users/thresholds", json=payload, headers=headers)
        assert resp.status_code == 400, payload


def test_thresholds_unknown_keys_rejected(client):
    token = setup_user(client)
    resp = client.put(
        "/api/users/thresholds",
        json={"bilinmeyen_esik": 10},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400
