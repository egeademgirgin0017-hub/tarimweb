"""Endpoint sertleştirme testleri.

Kapsam:
- /api/smart-irrigation: auth, sahiplik (IDOR), admin-only /run-auto, 500 regresyonu
- /api/simulator: admin zorunluluğu, production'da devre dışı
- /api/notifications/send-email: sahiplik, kendi adrese izin, rate limit
- /api/ai/chat: auth, desteklenmeyen sorgu tipi
"""

from bson import ObjectId

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email


# ── Smart irrigation ────────────────────────────────────────────


def test_smart_irrigation_decision_requires_auth(client):
    resp = client.post(
        "/api/smart-irrigation/decision",
        json={"field_id": "field-1", "crop_type": "buğday"},
    )
    assert resp.status_code == 401


def test_smart_irrigation_ownership_and_no_500(app, client, mongodb):
    token_a, email_a = register_and_login_email(client)
    token_b, email_b = register_and_login_email(client)
    user_a = mongodb.users.find_one({"email": email_a})
    user_b = mongodb.users.find_one({"email": email_b})
    assert user_a and user_b

    own_field = ObjectId()
    other_field = ObjectId()
    mongodb.fields.insert_many(
        [
            {
                "_id": own_field,
                "user_id": str(user_a["_id"]),
                "farm_id": str(ObjectId()),
                "name": "A tarla",
            },
            {
                "_id": other_field,
                "user_id": str(user_b["_id"]),
                "farm_id": str(ObjectId()),
                "name": "B tarla",
            },
        ]
    )

    payload = {
        "crop_type": "buğday",
        "soil_moisture": 40,
        "temperature": 25,
        "humidity": 50,
    }

    # Başka kullanıcının tarlası: 404
    resp_other = client.post(
        "/api/smart-irrigation/decision",
        json={"field_id": str(other_field), **payload},
        headers=auth_headers(token_a),
    )
    assert resp_other.status_code == 404

    # Kendi tarlası: 200 ve 500 olmamalı
    resp_own = client.post(
        "/api/smart-irrigation/decision",
        json={"field_id": str(own_field), **payload},
        headers=auth_headers(token_a),
    )
    assert resp_own.status_code != 500
    assert resp_own.status_code == 200
    assert resp_own.get_json().get("field_id") == str(own_field)

    # GET /history/<id>: sahibi 200, diğeri 404
    resp_hist_own = client.get(
        f"/api/smart-irrigation/history/{own_field}",
        headers=auth_headers(token_a),
    )
    assert resp_hist_own.status_code == 200
    resp_hist_other = client.get(
        f"/api/smart-irrigation/history/{other_field}",
        headers=auth_headers(token_a),
    )
    assert resp_hist_other.status_code == 404


def test_smart_irrigation_run_auto_requires_admin(client):
    token = register_and_login(client)
    resp = client.post(
        "/api/smart-irrigation/run-auto", headers=auth_headers(token)
    )
    assert resp.status_code == 403


# ── Sensor simulator ────────────────────────────────────────────


def test_simulator_requires_admin(client):
    token = register_and_login(client)
    resp = client.get("/api/simulator/status", headers=auth_headers(token))
    assert resp.status_code == 403


def test_simulator_disabled_in_production(app, client, mongodb, monkeypatch):
    token, email = register_and_login_email(client)
    mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})

    monkeypatch.setitem(app.config, "FLASK_ENV", "production")
    resp = client.get("/api/simulator/status", headers=auth_headers(token))
    assert resp.status_code == 403
    assert "production" in resp.get_json().get("error", "").lower()


# ── Notification send ───────────────────────────────────────────


def test_send_email_other_address_forbidden(client):
    token, _email = register_and_login_email(client)
    resp = client.post(
        "/api/notifications/send-email",
        json={"to": "baska@example.com", "template": "soil_moisture_low"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 403


def test_send_email_own_address_allowed(client, monkeypatch):
    import app.api.notification_send as ns

    monkeypatch.setattr(
        ns,
        "send_email",
        lambda *args, **kwargs: {"success": True, "channel": "email"},
    )

    token, email = register_and_login_email(client)
    resp = client.post(
        "/api/notifications/send-email",
        json={"to": email, "template": "soil_moisture_low", "context": {}},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json().get("success") is True


def test_send_email_rate_limited(client, monkeypatch):
    import app.api.notification_send as ns
    from app import limiter

    monkeypatch.setattr(
        ns,
        "send_email",
        lambda *args, **kwargs: {"success": True, "channel": "email"},
    )
    token, email = register_and_login_email(client)

    limiter.reset()
    limiter.enabled = True
    try:
        responses = [
            client.post(
                "/api/notifications/send-email",
                json={"to": email, "template": "soil_moisture_low", "context": {}},
                headers=auth_headers(token),
            )
            for _ in range(6)
        ]
    finally:
        limiter.enabled = False
        limiter.reset()

    assert [r.status_code for r in responses[:5]] == [200] * 5
    assert all(r.get_json()["success"] is True for r in responses[:5])
    assert responses[5].status_code == 429
    assert responses[5].get_json().get("error")


# ── AI chat ─────────────────────────────────────────────────────


def test_chat_requires_auth(client):
    resp = client.post(
        "/api/ai/chat/", json={"type": "general", "query": "merhaba"}
    )
    assert resp.status_code == 401


def test_chat_unsupported_type_returns_400(client):
    token = register_and_login(client)
    resp = client.post(
        "/api/ai/chat/",
        json={"type": "general", "query": "merhaba"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400
    assert "Desteklenmeyen" in resp.get_json().get("error", "")


# ── Smart irrigation: kalıcı karar, sahiplik ve yayın ────────────


def test_smart_irrigation_decision_persisted_and_owned(app, client, mongodb):
    token, email = register_and_login_email(client)
    other_token = register_and_login(client)
    user = mongodb.users.find_one({"email": email})
    assert user is not None
    user_id = str(user["_id"])

    field_oid = ObjectId()
    field_id = str(field_oid)
    mongodb.fields.insert_one(
        {
            "_id": field_oid,
            "user_id": user_id,
            "farm_id": str(ObjectId()),
            "name": "Karar tarlasi",
        }
    )
    mongodb.devices.insert_one(
        {
            "device_id": f"dev_{field_id}",
            "field_id": field_id,
            "user_id": user_id,
            "status": "active",
        }
    )

    payload = {
        "field_id": field_id,
        "crop_type": "buğday",
        "soil_moisture": 40,
        "temperature": 25,
        "humidity": 50,
    }

    try:
        created = client.post(
            "/api/smart-irrigation/decision",
            json=payload,
            headers=auth_headers(token),
        )
        assert created.status_code == 200
        body = created.get_json()
        assert body.get("field_id") == field_id
        assert isinstance(body.get("should_irrigate"), bool)

        stored = mongodb.irrigation_decisions.find_one({"field_id": field_id})
        assert stored is not None
        assert stored.get("user_id") == user_id

        latest = client.get(
            f"/api/smart-irrigation/decision/{field_id}",
            headers=auth_headers(token),
        )
        assert latest.status_code == 200
        assert latest.get_json()["data"]["field_id"] == field_id

        history = client.get(
            f"/api/smart-irrigation/history/{field_id}",
            headers=auth_headers(token),
        )
        assert history.status_code == 200
        assert history.get_json()["data"]["count"] >= 1

        other_latest = client.get(
            f"/api/smart-irrigation/decision/{field_id}",
            headers=auth_headers(other_token),
        )
        assert other_latest.status_code == 404

        other_history = client.get(
            f"/api/smart-irrigation/history/{field_id}",
            headers=auth_headers(other_token),
        )
        assert other_history.status_code == 404
    finally:
        mongodb.irrigation_decisions.delete_many({"field_id": field_id})


def test_broadcast_alert_only_targets_device_room():
    from unittest.mock import patch

    from app.services.websocket import broadcast_alert
    from app.services.websocket import socketio

    alert = {"type": "irrigation", "message": "test"}
    with patch.object(socketio, "emit") as mock_emit:
        broadcast_alert("dev1", alert)

    assert mock_emit.call_count == 1
    mock_emit.assert_called_once_with("alert", alert, room="device_dev1")
