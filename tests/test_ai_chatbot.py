"""AI Chatbot (allowlist tool) testleri.

Kapsam:
- Kimlik dogrulama
- Kullaniciya ait veri okuma
- Kullanicilar arasi izolasyon
- Admin-only arac engeli
- Registry disi arac engeli
- Parametre dogrulama
- Onaysiz mutating islem engeli
- Onayli islemin yalniz hedefi degistirmesi / idempotency
- Baska kullanicinin onay tokeni reddi
- AI saglayici hatasinda kontrollu yanit
- Frontend XSS ve navigasyon
"""

import json
import subprocess
import sys
import threading
import time
from datetime import datetime
from datetime import timedelta
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from bson import ObjectId

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email

TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "frontend" / "templates" / "aichatbot.html"


def _chat(client, token, **payload):
    return client.post("/api/ai/chat/", json=payload, headers=auth_headers(token))


def _confirm(client, token, confirmation_token):
    return client.post(
        "/api/ai/chat/confirm",
        json={"confirmation_token": confirmation_token},
        headers=auth_headers(token),
    )


def _insert_device(mongodb, user_id, name, status="offline"):
    oid = ObjectId()
    mongodb.devices.insert_one(
        {
            "_id": oid,
            "device_id": str(oid),
            "user_id": user_id,
            "device_name": name,
            "status": status,
            "battery_level": 80,
            "created_at": datetime.utcnow(),
        }
    )
    return oid


def test_chatbot_requires_auth(anon_client):
    resp = anon_client.post("/api/ai/chat/", json={"query": "merhaba"})
    assert resp.status_code == 401


def test_chatbot_confirm_requires_auth(anon_client):
    resp = anon_client.post(
        "/api/ai/chat/confirm", json={"confirmation_token": "x" * 20}
    )
    assert resp.status_code == 401


def test_chatbot_reads_own_device_via_natural_language(client, mongodb):
    auth_token, email = register_and_login_email(client)
    user = mongodb.users.find_one({"email": email})
    _insert_device(mongodb, str(user["_id"]), "Benim Sensorum", status="active")

    resp = _chat(client, auth_token, query="cihazlarimi goster")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert body["tool"] == "device_status"
    assert "Benim Sensorum" in body["reply"]
    assert body["data"]["count"] == 1


def test_chatbot_irrigation_history_aggregates_own_fields(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    user_a = mongodb.users.find_one({"email": email_a})
    user_b = mongodb.users.find_one({"email": email_b})

    field_a = ObjectId()
    field_b = ObjectId()
    mongodb.fields.insert_one(
        {"_id": field_a, "user_id": str(user_a["_id"]), "name": "A Parsel"}
    )
    mongodb.fields.insert_one(
        {"_id": field_b, "user_id": str(user_b["_id"]), "name": "B Parsel"}
    )
    now = datetime.utcnow()
    mongodb.irrigation_decisions.insert_many(
        [
            {
                "field_id": str(field_a),
                "user_id": str(user_a["_id"]),
                "should_irrigate": True,
                "_created_at": now,
            },
            {
                "field_id": str(field_b),
                "user_id": str(user_b["_id"]),
                "should_irrigate": True,
                "_created_at": now,
            },
        ]
    )

    resp = _chat(client, token_a, query="sulama gecmisim")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "irrigation_history"
    assert body["data"]["count"] == 1
    assert "A Parsel" in body["reply"]
    assert "B Parsel" not in resp.get_data(as_text=True)


def test_chatbot_cannot_read_other_users_device(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    user_a = mongodb.users.find_one({"email": email_a})
    user_b = mongodb.users.find_one({"email": email_b})

    other_device_id = _insert_device(mongodb, str(user_b["_id"]), "Gizli Sensor B")

    resp = _chat(
        client,
        token_a,
        tool="device_status",
        params={"device_id": str(other_device_id)},
    )
    assert resp.status_code == 404
    assert "Gizli Sensor B" not in resp.get_data(as_text=True)
    assert mongodb.devices.find_one({"_id": other_device_id})["user_id"] == str(
        user_b["_id"]
    )
    assert str(user_a["_id"]) != str(user_b["_id"])


def test_chatbot_admin_tool_forbidden_for_normal_user(client):
    token = register_and_login(client)
    resp = _chat(client, token, tool="admin_platform_stats", params={})
    assert resp.status_code == 403
    assert "yetki" in resp.get_json()["error"].lower()


def _promote_to_admin(mongodb, email):
    mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
    return str(mongodb.users.find_one({"email": email})["_id"])


def test_admin_available_tools_include_normal_and_admin_tools():
    from ai.services.assistant_tools import TOOLS
    from ai.services.assistant_tools import available_tools

    normal_names = {tool.name for tool in available_tools({"role": "user"})}
    admin_names = {tool.name for tool in available_tools({"role": "admin"})}
    public_names = {name for name, tool in TOOLS.items() if not tool.required_role}

    assert normal_names == public_names
    assert "admin_platform_stats" not in normal_names
    assert "admin_platform_stats" in admin_names
    # Admin, normal araclarin tamamini da gorur.
    assert normal_names <= admin_names
    assert admin_names == public_names | {"admin_platform_stats"}


def test_admin_can_use_normal_read_tools_and_admin_tool(client, mongodb):
    token, email = register_and_login_email(client)
    _promote_to_admin(mongodb, email)

    for tool, params in (("list_fields", {}), ("admin_platform_stats", {})):
        resp = _chat(client, token, tool=tool, params=params)
        assert resp.status_code == 200, (tool, resp.get_data(as_text=True))
        assert resp.get_json()["success"] is True


def test_admin_normal_tool_still_enforces_ownership(client, mongodb):
    token, email = register_and_login_email(client)
    _promote_to_admin(mongodb, email)
    _token_b, email_b = register_and_login_email(client)
    uid_b = str(mongodb.users.find_one({"email": email_b})["_id"])
    other_device = _insert_device(mongodb, uid_b, "Admin Disi Gizli Cihaz")

    resp = _chat(
        client,
        token,
        tool="device_status",
        params={"device_id": str(other_device)},
    )
    assert resp.status_code == 404
    assert "Admin Disi Gizli Cihaz" not in resp.get_data(as_text=True)


def test_admin_mutating_tool_still_requires_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _promote_to_admin(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Admin Cihaz", status="offline")

    resp = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["requires_confirmation"] is True
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "offline"

    approved = _confirm(client, token, body["confirmation"]["token"])
    assert approved.status_code == 200
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "active"


def test_admin_registry_outside_tool_is_rejected(client, mongodb):
    token, email = register_and_login_email(client)
    _promote_to_admin(mongodb, email)
    resp = _chat(
        client, token, tool="execute_shell", params={"command": "whoami"}
    )
    assert resp.status_code == 400
    assert "arac" in resp.get_json()["error"].lower()


def test_chatbot_rejects_tool_outside_registry(client):
    token = register_and_login(client)
    resp = _chat(
        client, token, tool="execute_shell", params={"command": "whoami"}
    )
    assert resp.status_code == 400
    assert "arac" in resp.get_json()["error"].lower()


def test_chatbot_rejects_invalid_params(client):
    token = register_and_login(client)
    resp = _chat(
        client,
        token,
        tool="device_status",
        params={"user_id": "baskasi"},
    )
    assert resp.status_code == 400
    assert "kimlik" in resp.get_json()["error"].lower()

    resp_status = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": "abc", "status": "hacked"},
    )
    assert resp_status.status_code == 400
    assert "durum" in resp_status.get_json()["error"].lower() or "status" in resp_status.get_json()["error"].lower()


def test_mutating_tool_does_not_run_without_confirmation(client, mongodb):
    auth_token, email = register_and_login_email(client)
    user = mongodb.users.find_one({"email": email})
    device_id = _insert_device(mongodb, str(user["_id"]), "Onayli Sensor", status="offline")

    resp = _chat(
        client,
        auth_token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["requires_confirmation"] is True
    assert body["confirmation"]["token"]

    stored = mongodb.devices.find_one({"_id": device_id})
    assert stored["status"] == "offline"


def test_confirmed_tool_changes_only_target_and_is_idempotent(client, mongodb):
    auth_token, email = register_and_login_email(client)
    user = mongodb.users.find_one({"email": email})
    target_id = _insert_device(mongodb, str(user["_id"]), "Hedef Sensor", status="offline")
    other_id = _insert_device(mongodb, str(user["_id"]), "Diger Sensor", status="offline")

    first = _chat(
        client,
        auth_token,
        tool="set_device_status",
        params={"device_id": str(target_id), "status": "active"},
    )
    confirmation_token = first.get_json()["confirmation"]["token"]

    approved = _confirm(client, auth_token, confirmation_token)
    assert approved.status_code == 200
    assert approved.get_json()["success"] is True

    assert mongodb.devices.find_one({"_id": target_id})["status"] == "active"
    assert mongodb.devices.find_one({"_id": other_id})["status"] == "offline"

    # Ayni token ikinci kez calistirilamaz.
    replay = _confirm(client, auth_token, confirmation_token)
    assert replay.status_code == 400
    assert "kullanildi" in replay.get_json()["error"].lower()

    history = list(mongodb.device_status_history.find({"device_id": str(target_id)}))
    assert len(history) == 1


def test_other_users_confirmation_token_is_rejected(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    token_b, _email_b = register_and_login_email(client)
    user_a = mongodb.users.find_one({"email": email_a})
    device_id = _insert_device(mongodb, str(user_a["_id"]), "A Sensor", status="offline")

    created = _chat(
        client,
        token_a,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    confirmation_token = created.get_json()["confirmation"]["token"]

    stolen = _confirm(client, token_b, confirmation_token)
    assert stolen.status_code == 404
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "offline"


def test_ai_provider_failure_returns_controlled_response(client, app, monkeypatch):
    import ai.api.chat as chat_api

    # TESTING modunda Flask istisnayi yeniden firlatir; uretim davranisini
    # (global 500 handler -> kontrollu JSON) dogrulamak icin kapatilir.
    app.config["PROPAGATE_EXCEPTIONS"] = False
    token = register_and_login(client)

    def _boom(*args, **kwargs):
        raise RuntimeError("provider secret stack")

    monkeypatch.setattr(chat_api._assistant, "respond", _boom)

    resp = _chat(client, token, query="merhaba")
    assert resp.status_code == 500
    body = resp.get_json()
    assert body["success"] is False
    assert "hata" in body["error"].lower()
    raw = resp.get_data(as_text=True)
    assert "provider secret stack" not in raw
    assert "Traceback" not in raw
    assert "RuntimeError" not in raw


def test_user_input_html_is_not_reflected_by_backend(client):
    token = register_and_login(client)
    resp = _chat(client, token, query="<script>alert(1)</script>")
    assert resp.status_code == 200
    assert "<script>" not in resp.get_data(as_text=True)


def test_chatbot_page_uses_safe_rendering():
    html = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "textContent" in html
    assert "innerHTML" not in html
    assert "localStorage.getItem('token')" in html
    assert "Authorization" in html
    assert "confirmation_token" in html
    assert "?token=" not in html


def test_chatbot_page_in_navigation_and_route(client):
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "/aichatbot" in dashboard.get_data(as_text=True)

    page = client.get("/aichatbot")
    assert page.status_code == 200
    assert "AI Asistan" in page.get_data(as_text=True)


# ── Faz 2: genisletilmis READ araclari ────────────────────────────────


def _uid_of(mongodb, email):
    return str(mongodb.users.find_one({"email": email})["_id"])


def _insert_farm(mongodb, user_id, name="Test Tarla"):
    oid = ObjectId()
    mongodb.farms.insert_one(
        {"_id": oid, "user_id": user_id, "name": name, "city": "Konya"}
    )
    return oid


def _insert_field(mongodb, user_id, farm_id, name="Test Parsel", **extra):
    oid = ObjectId()
    mongodb.fields.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "farm_id": str(farm_id),
            "name": name,
            **extra,
        }
    )
    return oid


def _insert_crop(mongodb, user_id, name, status="Planlandi", **extra):
    oid = ObjectId()
    mongodb.crops.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "crop_name": name,
            "status": status,
            "created_at": datetime.utcnow(),
            **extra,
        }
    )
    return oid


def _insert_notification(mongodb, user_id, device_id=None, read=False, title="Uyari"):
    oid = ObjectId()
    mongodb.notifications.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "type": "soil_low",
            "title": title,
            "message": title,
            "read": read,
            "device_id": device_id,
            "created_at": datetime.utcnow(),
        }
    )
    return oid


def test_dashboard_summary_via_natural_turkish(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid)
    _insert_field(mongodb, uid, farm_id)
    _insert_crop(mongodb, uid, "Misir")
    _insert_device(mongodb, uid, "Panel Sensor", status="active")
    _insert_notification(mongodb, uid)

    resp = _chat(client, token, query="Bugün tarlalarımın durumu nasıl?")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "dashboard_summary"
    assert body["data"]["farms"] == 1
    assert body["data"]["fields"] == 1
    assert body["data"]["crops"] == 1
    assert body["data"]["devices"] == 1
    assert body["data"]["unread_notifications"] == 1


def test_help_inventory_only_lists_real_pages(client, app):
    token = register_and_login(client)
    resp = _chat(client, token, query="hangi sayfalar var")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "system_help"
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    missing = [page["path"] for page in body["data"]["pages"] if page["path"] not in rules]
    assert missing == [], missing


def test_device_readings_supports_hour_range(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Okuma Sensoru")
    now = datetime.utcnow()
    mongodb.sensor_readings.insert_many(
        [
            {
                "metadata": {"device_id": str(device_id)},
                "timestamp": now - timedelta(hours=1),
                "soil_moisture": 40,
                "temperature": 22,
                "humidity": 55,
            },
            {
                "metadata": {"device_id": str(device_id)},
                "timestamp": now - timedelta(hours=2),
                "soil_moisture": 42,
                "temperature": 23,
                "humidity": 56,
            },
            {
                "metadata": {"device_id": str(device_id)},
                "timestamp": now - timedelta(hours=48),
                "soil_moisture": 10,
                "temperature": 30,
                "humidity": 30,
            },
        ]
    )

    resp = _chat(
        client,
        token,
        tool="device_readings",
        params={"device_id": str(device_id), "hours": 6},
    )
    assert resp.status_code == 200
    readings = resp.get_json()["data"]["readings"]
    assert len(readings) == 2
    assert all(item["timestamp"] for item in readings)

    stats = _chat(
        client,
        token,
        tool="device_stats",
        params={"device_id": str(device_id), "hours": 6},
    )
    assert stats.status_code == 200
    assert stats.get_json()["data"]["total_readings"] == 2
    assert stats.get_json()["data"]["soil_moisture"]["avg"] == 41.0


def test_crop_search_is_turkish_insensitive_and_user_scoped(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)

    _insert_crop(mongodb, uid_a, "Mısır")
    _insert_crop(mongodb, uid_a, "Buğday")
    _insert_crop(mongodb, uid_b, "Mısır Baska Kullanici")

    resp = _chat(client, token_a, query="misir kayitlarimi listele")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "list_crops"
    assert body["data"]["count"] == 1
    assert body["data"]["crops"][0]["crop_name"] == "Mısır"
    assert "Baska Kullanici" not in resp.get_data(as_text=True)


def test_field_and_crop_detail_are_owned(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)
    farm_a = _insert_farm(mongodb, uid_a)
    field_b = _insert_field(mongodb, uid_b, ObjectId(), "Gizli Parsel B")
    crop_b = _insert_crop(mongodb, uid_b, "Gizli Urun B")

    resp = _chat(
        client, token_a, tool="field_detail", params={"field_id": str(field_b)}
    )
    assert resp.status_code == 404
    assert "Gizli Parsel B" not in resp.get_data(as_text=True)

    resp = _chat(
        client, token_a, tool="crop_detail", params={"crop_id": str(crop_b)}
    )
    assert resp.status_code == 404
    assert "Gizli Urun B" not in resp.get_data(as_text=True)

    own_field = _insert_field(mongodb, uid_a, farm_a, "Kendi Parselim")
    detail = _chat(
        client, token_a, tool="field_detail", params={"field_id": str(own_field)}
    )
    assert detail.status_code == 200
    assert detail.get_json()["data"]["name"] == "Kendi Parselim"


def test_notifications_unread_and_cross_user_isolation(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)

    _insert_notification(mongodb, uid_a, title="A okunmamis", read=False)
    _insert_notification(mongodb, uid_a, title="A okunmus", read=True)
    _insert_notification(mongodb, uid_b, title="B gizli", read=False)

    resp = _chat(client, token_a, query="Okunmamış bildirilerim var mı?")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "list_notifications"
    assert body["data"]["unread"] == 1
    assert body["data"]["count"] == 1
    raw = resp.get_data(as_text=True)
    assert "A okunmamis" in raw
    assert "B gizli" not in raw


def test_alert_summary_finds_top_device(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)
    device_a = _insert_device(mongodb, uid_a, "Kuru Sensor")
    device_b = _insert_device(mongodb, uid_b, "Baska Sensor")

    for _ in range(3):
        _insert_notification(mongodb, uid_a, device_id=str(device_a))
    for _ in range(7):
        _insert_notification(mongodb, uid_b, device_id=str(device_b))

    resp = _chat(
        client, token_a, query="Son bir haftada en çok hangi cihaz uyarı verdi?"
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "alert_summary"
    assert body["data"]["total"] == 3
    assert body["data"]["by_device"][0]["device_name"] == "Kuru Sensor"
    assert "Baska Sensor" not in resp.get_data(as_text=True)


def test_preferences_and_thresholds_are_readable_without_secrets(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    mongodb.users.update_one(
        {"_id": ObjectId(uid)},
        {"$set": {"settings": {"weekly_email": False}, "thresholds": {"soil_moisture_min": 25}}},
    )

    prefs = _chat(client, token, tool="get_preferences", params={})
    assert prefs.status_code == 200
    assert prefs.get_json()["data"]["preferences"]["weekly_email"] is False

    limits = _chat(client, token, tool="get_thresholds", params={})
    assert limits.status_code == 200
    raw = limits.get_data(as_text=True)
    assert "thresholds" in raw
    assert "password" not in raw.lower()


def test_valves_and_schedules_are_user_scoped(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)
    mongodb.irrigation.insert_one(
        {"_id": ObjectId(), "user_id": uid_a, "name": "A Vanasi", "status": "kapalı"}
    )
    mongodb.irrigation.insert_one(
        {"_id": ObjectId(), "user_id": uid_b, "name": "B Vanasi", "status": "açık"}
    )
    mongodb.irrigation_schedules.insert_one(
        {
            "_id": ObjectId(),
            "user_id": uid_a,
            "farm_id": str(ObjectId()),
            "device_id": str(ObjectId()),
            "start_time": "08:00",
            "end_time": "09:00",
            "frequency": "daily",
            "duration_minutes": 30,
            "status": "active",
        }
    )

    valves = _chat(client, token_a, query="Vanalarımı göster")
    assert valves.status_code == 200
    assert valves.get_json()["tool"] == "list_valves"
    assert "A Vanasi" in valves.get_data(as_text=True)
    assert "B Vanasi" not in valves.get_data(as_text=True)

    plans = _chat(client, token_a, query="Sulama planlarımı göster")
    assert plans.status_code == 200
    assert plans.get_json()["tool"] == "list_schedules"
    assert plans.get_json()["data"]["count"] == 1


def test_map_summary_and_compare_tools(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid)
    mongodb.farms.update_one(
        {"_id": farm_id}, {"$set": {"latitude": 37.8, "longitude": 32.4}}
    )
    device_a = _insert_device(mongodb, uid, "Karsilastirma A")
    device_b = _insert_device(mongodb, uid, "Karsilastirma B")
    mongodb.devices.update_one(
        {"_id": device_a}, {"$set": {"latitude": 37.9, "longitude": 32.5}}
    )
    now = datetime.utcnow()
    mongodb.sensor_readings.insert_many(
        [
            {
                "metadata": {"device_id": str(device_a)},
                "timestamp": now,
                "soil_moisture": 40,
                "temperature": 20,
            },
            {
                "metadata": {"device_id": str(device_b)},
                "timestamp": now,
                "soil_moisture": 60,
                "temperature": 30,
            },
        ]
    )

    map_resp = _chat(client, token, tool="map_summary", params={})
    assert map_resp.status_code == 200
    assert map_resp.get_json()["data"]["farms"][0]["latitude"] == 37.8

    cmp_resp = _chat(
        client,
        token,
        tool="compare_devices",
        params={"device_a": str(device_a), "device_b": str(device_b), "hours": 24},
    )
    assert cmp_resp.status_code == 200
    data = cmp_resp.get_json()["data"]
    assert data["device_a"]["soil_moisture"] == 40.0
    assert data["device_b"]["soil_moisture"] == 60.0


# ── Faz 2: CONFIRM araclari ───────────────────────────────────────────


def _create_and_confirm(client, token, tool, params):
    created = _chat(client, token, tool=tool, params=params)
    assert created.status_code == 200, created.get_data(as_text=True)
    body = created.get_json()
    assert body["requires_confirmation"] is True, body
    approved = _confirm(client, token, body["confirmation"]["token"])
    return approved


def test_create_field_requires_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid)

    created = _chat(
        client,
        token,
        tool="create_field",
        params={"farm_id": str(farm_id), "name": "Yeni Parsel", "area_hectare": 2.5},
    )
    assert created.get_json()["requires_confirmation"] is True
    assert mongodb.fields.count_documents({"user_id": uid}) == 0

    approved = _confirm(client, token, created.get_json()["confirmation"]["token"])
    assert approved.status_code == 200
    field = mongodb.fields.find_one({"user_id": uid, "name": "Yeni Parsel"})
    assert field is not None
    assert field["farm_id"] == str(farm_id)


def test_update_and_delete_field_require_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid)
    field_id = _insert_field(mongodb, uid, farm_id, "Eski Ad")

    updated = _create_and_confirm(
        client,
        token,
        "update_field",
        {"field_id": str(field_id), "name": "Yeni Ad", "crop_name": "Arpa"},
    )
    assert updated.status_code == 200
    stored = mongodb.fields.find_one({"_id": field_id})
    assert stored["name"] == "Yeni Ad"
    assert stored["crop_name"] == "Arpa"

    deleted = _create_and_confirm(
        client, token, "delete_field", {"field_id": str(field_id)}
    )
    assert deleted.status_code == 200
    assert mongodb.fields.find_one({"_id": field_id}) is None


def test_update_and_delete_crop_require_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    crop_id = _insert_crop(mongodb, uid, "Arpa", status="Planlandi")

    updated = _create_and_confirm(
        client,
        token,
        "update_crop",
        {"crop_id": str(crop_id), "status": "Hasat Edildi"},
    )
    assert updated.status_code == 200
    assert mongodb.crops.find_one({"_id": crop_id})["status"] == "Hasat Edildi"

    deleted = _create_and_confirm(
        client, token, "delete_crop", {"crop_id": str(crop_id)}
    )
    assert deleted.status_code == 200
    assert mongodb.crops.find_one({"_id": crop_id}) is None


def test_mark_notification_read_requires_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    notification_id = _insert_notification(mongodb, uid, read=False)

    approved = _create_and_confirm(
        client,
        token,
        "mark_notification_read",
        {"notification_id": str(notification_id), "read": True},
    )
    assert approved.status_code == 200
    assert mongodb.notifications.find_one({"_id": notification_id})["read"] is True


def test_mark_all_notifications_read_requires_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    _insert_notification(mongodb, uid, read=False)
    _insert_notification(mongodb, uid, read=False)
    _insert_notification(mongodb, uid, read=True)

    approved = _create_and_confirm(
        client, token, "mark_all_notifications_read", {}
    )
    assert approved.status_code == 200
    assert mongodb.notifications.count_documents({"user_id": uid, "read": False}) == 0


def test_valve_status_requires_confirmation_and_is_user_scoped(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    valve_id = ObjectId()
    mongodb.irrigation.insert_one(
        {"_id": valve_id, "user_id": uid, "name": "Ana Vana", "status": "kapalı"}
    )

    approved = _create_and_confirm(
        client,
        token,
        "set_valve_status",
        {"valve_id": str(valve_id), "status": "açık"},
    )
    assert approved.status_code == 200
    assert mongodb.irrigation.find_one({"_id": valve_id})["status"] == "açık"
    assert mongodb.irrigation.find_one({"_id": valve_id})["last_run"] is not None
    assert mongodb.notifications.count_documents({"user_id": uid}) == 1


def test_schedule_action_requires_confirmation(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    schedule_id = ObjectId()
    mongodb.irrigation_schedules.insert_one(
        {
            "_id": schedule_id,
            "user_id": uid,
            "farm_id": str(ObjectId()),
            "device_id": str(ObjectId()),
            "start_time": "08:00",
            "end_time": "09:00",
            "frequency": "daily",
            "duration_minutes": 30,
            "status": "active",
            "paused": False,
        }
    )

    created = _chat(
        client,
        token,
        tool="set_schedule_status",
        params={"schedule_id": str(schedule_id), "action": "start"},
    )
    assert created.get_json()["requires_confirmation"] is True
    assert mongodb.irrigation_schedules.find_one({"_id": schedule_id})["status"] == "active"

    approved = _confirm(client, token, created.get_json()["confirmation"]["token"])
    assert approved.status_code == 200
    assert mongodb.irrigation_schedules.find_one({"_id": schedule_id})["status"] == "running"


def test_expired_confirmation_is_rejected(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Sure Sensor", status="offline")

    created = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    confirmation_token = created.get_json()["confirmation"]["token"]
    from ai.services.assistant_tools import confirmation_token_digest

    updated = mongodb.ai_chat_confirmations.update_one(
        {"_id": confirmation_token_digest(confirmation_token)},
        {"$set": {"expires_at": datetime.utcnow() - timedelta(minutes=1)}},
    )
    assert updated.matched_count == 1

    resp = _confirm(client, token, confirmation_token)
    assert resp.status_code == 400
    assert "suresi doldu" in resp.get_json()["error"].lower()
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "offline"


def test_confirmation_params_are_bound_to_token(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    target_id = _insert_device(mongodb, uid, "Hedef A", status="offline")
    other_id = _insert_device(mongodb, uid, "Hedef B", status="offline")

    created = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": str(target_id), "status": "active"},
    )
    confirmation_token = created.get_json()["confirmation"]["token"]

    # Istemci onay isteginde parametre degistirmeye calisiyor; yok sayilmali.
    resp = client.post(
        "/api/ai/chat/confirm",
        json={
            "confirmation_token": confirmation_token,
            "params": {"device_id": str(other_id), "status": "offline"},
            "device_id": str(other_id),
            "status": "offline",
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert mongodb.devices.find_one({"_id": target_id})["status"] == "active"
    assert mongodb.devices.find_one({"_id": other_id})["status"] == "offline"


# ── Faz 2: LLM yonlendirme guvenligi ─────────────────────────────────


def _patch_llm(monkeypatch, selection=None, exc=None):
    import ai.services.llm_router as llm_router

    monkeypatch.setattr(llm_router, "is_configured", lambda: True)

    def _fake(user, message, tools):
        if exc is not None:
            raise exc
        return selection

    monkeypatch.setattr(llm_router, "select_tool", _fake)


def test_llm_invalid_tool_falls_back_to_deterministic(client, monkeypatch):
    _patch_llm(monkeypatch, selection={"tool": "execute_shell", "params": {}})
    token = register_and_login(client)
    resp = _chat(client, token, query="bu konuda ne dusunuyorsun")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] is None
    assert "Merhaba" in body["reply"]


def test_llm_invalid_params_falls_back(client, monkeypatch):
    _patch_llm(
        monkeypatch,
        selection={"tool": "device_status", "params": {"user_id": "baskasi"}},
    )
    token = register_and_login(client)
    resp = _chat(client, token, query="bu konuda ne dusunuyorsun")
    assert resp.status_code == 200
    assert resp.get_json()["tool"] is None


def test_llm_provider_error_and_timeout_fall_back(client, monkeypatch):
    _patch_llm(monkeypatch, exc=RuntimeError("provider timeout secret"))
    token = register_and_login(client)
    resp = _chat(client, token, query="bu konuda ne dusunuyorsun")
    assert resp.status_code == 200
    raw = resp.get_data(as_text=True)
    assert "provider timeout secret" not in raw
    assert "Traceback" not in raw


def test_llm_cannot_bypass_ownership(client, mongodb, monkeypatch):
    _token_a, email_a = register_and_login_email(client)
    token_b, _email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    other_device = _insert_device(mongodb, uid_a, "A Gizli Sensor")
    _patch_llm(
        monkeypatch,
        selection={
            "tool": "device_status",
            "params": {"device_id": str(other_device)},
        },
    )

    # LLM B kullanicisina A'nin cihazini sectirse bile sahiplik filtresi 404 verir.
    resp = _chat(client, token_b, query="bu konuda ne dusunuyorsun")
    assert resp.status_code == 404
    assert "A Gizli Sensor" not in resp.get_data(as_text=True)


def test_llm_mutating_tool_still_requires_confirmation(client, mongodb, monkeypatch):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "LLM Sensor", status="offline")
    _patch_llm(
        monkeypatch,
        selection={
            "tool": "set_device_status",
            "params": {"device_id": str(device_id), "status": "maintenance"},
        },
    )

    resp = _chat(client, token, query="bu konuda ne dusunuyorsun")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["requires_confirmation"] is True
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "offline"


def _configure_llm_env(monkeypatch):
    monkeypatch.setenv("AI_LLM_ENABLED", "true")
    monkeypatch.setenv("AI_LLM_API_KEY", "test-key-not-real")
    monkeypatch.setenv("AI_LLM_MODEL", "test-model")
    monkeypatch.setenv("AI_LLM_BASE_URL", "http://llm.invalid/v1")


def _llm_tools():
    from ai.services.assistant_tools import TOOLS

    return [TOOLS["device_status"]]


def test_llm_adapter_failures_return_none(monkeypatch):
    """Saglayici hatalari/yavaslik/bozuk yanit deterministik fallback'e doner."""
    import ai.services.llm_router as llm_router

    _configure_llm_env(monkeypatch)
    q = {"role": "user"}

    class Resp:
        def __init__(self, status=200, content=b"{}", body=None):
            self.status_code = status
            self.headers = {}
            self.content = (
                json.dumps(body).encode() if body is not None else content
            )

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def iter_content(self, chunk_size=8192):
            for start in range(0, len(self.content), chunk_size):
                yield self.content[start : start + chunk_size]

    monkeypatch.setattr(
        llm_router.requests, "post", lambda *a, **k: Resp(status=500)
    )
    assert llm_router.select_tool(q, "cihazlari goster", _llm_tools()) is None

    def _timeout(*a, **k):
        raise llm_router.requests.Timeout("provider timeout")

    monkeypatch.setattr(llm_router.requests, "post", _timeout)
    assert llm_router.select_tool(q, "cihazlari goster", _llm_tools()) is None

    monkeypatch.setattr(
        llm_router.requests,
        "post",
        lambda *a, **k: Resp(
            body={"choices": [{"message": {"content": "bu bir json degil"}}]}
        ),
    )
    assert llm_router.select_tool(q, "cihazlari goster", _llm_tools()) is None

    monkeypatch.setattr(
        llm_router.requests,
        "post",
        lambda *a, **k: Resp(content=b"x" * (llm_router.MAX_RESPONSE_BYTES + 1)),
    )
    assert llm_router.select_tool(q, "cihazlari goster", _llm_tools()) is None


def test_llm_adapter_parses_valid_selection(monkeypatch):
    import ai.services.llm_router as llm_router

    _configure_llm_env(monkeypatch)
    payload = '{"tool": "device_status", "params": {}}'

    class Resp:
        status_code = 200
        headers = {}
        content = json.dumps(
            {"choices": [{"message": {"content": payload}}]}
        ).encode()

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def iter_content(self, chunk_size=8192):
            for start in range(0, len(self.content), chunk_size):
                yield self.content[start : start + chunk_size]

    captured = {}

    def _post(url, **kwargs):
        captured.update(kwargs)
        return Resp()

    monkeypatch.setattr(llm_router.requests, "post", _post)
    selection = llm_router.select_tool({"role": "user"}, "cihazlari goster", _llm_tools())
    assert selection == {"tool": "device_status", "params": {}}
    assert "Authorization" in captured["headers"]
    assert captured.get("stream") is True
    assert "test-key-not-real" not in str(selection)


# ── Faz 2: kalici sohbet gecmisi ──────────────────────────────────────


def _history(client, token, method="get", **kwargs):
    if method == "get":
        return client.get(
            "/api/ai/chat/history", headers=auth_headers(token), **kwargs
        )
    return client.delete(
        "/api/ai/chat/history", headers=auth_headers(token), **kwargs
    )


def test_history_requires_auth(anon_client):
    assert anon_client.get("/api/ai/chat/history").status_code == 401
    assert anon_client.delete("/api/ai/chat/history").status_code == 401


def test_history_is_persisted_per_user(client, mongodb):
    token_a, _email_a = register_and_login_email(client)
    token_b, _email_b = register_and_login_email(client)

    _chat(client, token_a, query="cihazlarimi goster")

    hist_a = _history(client, token_a).get_json()
    assert hist_a["success"] is True
    roles = [item["role"] for item in hist_a["messages"]]
    assert roles == ["user", "assistant"]
    assert hist_a["messages"][0]["content"] == "cihazlarimi goster"

    hist_b = _history(client, token_b).get_json()
    assert hist_b["messages"] == []


def test_history_clear_requires_confirmation_and_is_user_scoped(client, mongodb):
    token_a, _email_a = register_and_login_email(client)
    token_b, _email_b = register_and_login_email(client)
    _chat(client, token_a, query="cihazlarimi goster")
    _chat(client, token_b, query="bildirimlerim")

    first = _history(client, token_a, method="delete").get_json()
    assert first["requires_confirmation"] is True
    purge_token = first["confirmation"]["token"]

    # Baska kullanici tokeni kullanamaz.
    stolen = _history(
        client, token_b, method="delete", json={"confirmation_token": purge_token}
    )
    assert stolen.status_code == 404
    assert len(_history(client, token_b).get_json()["messages"]) == 2

    approved = _history(
        client, token_a, method="delete", json={"confirmation_token": purge_token}
    )
    assert approved.status_code == 200
    assert _history(client, token_a).get_json()["messages"] == []
    assert len(_history(client, token_b).get_json()["messages"]) == 2

    replay = _history(
        client, token_a, method="delete", json={"confirmation_token": purge_token}
    )
    assert replay.status_code == 400


def test_purge_confirmation_token_is_hashed_at_rest(client, mongodb):
    """Gecmis silme onayi DB'de yalnizca SHA-256 ozetiyle saklanmali."""
    from ai.services.assistant_tools import confirmation_token_digest
    from ai.services.chat_history import CONFIRMATION_COLLECTION

    token, _email = register_and_login_email(client)
    _chat(client, token, query="cihazlarimi goster")

    first = _history(client, token, method="delete").get_json()
    purge_token = first["confirmation"]["token"]

    digest = confirmation_token_digest(purge_token)
    stored = mongodb[CONFIRMATION_COLLECTION].find_one({"_id": digest})
    assert stored is not None
    # Ham token ne _id ne de herhangi bir alanda bulunmamali.
    assert mongodb[CONFIRMATION_COLLECTION].find_one({"_id": purge_token}) is None
    assert purge_token not in json.dumps(stored, default=str)

    approved = _history(
        client, token, method="delete", json={"confirmation_token": purge_token}
    )
    assert approved.status_code == 200


def test_chat_confirmation_token_is_hashed_at_rest(client, mongodb):
    """Onay tokeni DB'de ham degil SHA-256 ozeti olarak saklanmali."""
    from ai.services.assistant_tools import confirmation_token_digest

    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Ozet Sensor", status="offline")

    created = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    body = created.get_json()
    assert body["requires_confirmation"] is True
    confirmation_token = body["confirmation"]["token"]

    digest = confirmation_token_digest(confirmation_token)
    stored = mongodb.ai_chat_confirmations.find_one({"_id": digest})
    assert stored is not None
    assert mongodb.ai_chat_confirmations.find_one({"_id": confirmation_token}) is None
    assert confirmation_token not in json.dumps(stored, default=str)
    # Kullanici/tool/params/TTL baglari korunmali.
    assert stored["user_id"] == uid
    assert stored["tool"] == "set_device_status"
    assert stored["params"] == {
        "device_id": str(device_id),
        "status": "active",
    }
    assert stored["expires_at"] > stored["created_at"]

    approved = _confirm(client, token, confirmation_token)
    assert approved.status_code == 200
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "active"


def test_history_never_stores_secrets_or_confirmation_tokens(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Gizli Token Sensor", status="offline")

    _chat(client, token, query="token=supersecret123")
    created = _chat(
        client,
        token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    confirmation_token = created.get_json()["confirmation"]["token"]

    stored = list(mongodb.ai_chat_history.find({"user_id": uid}))
    combined = "\n".join(item.get("content", "") for item in stored)
    assert "supersecret123" not in combined
    assert confirmation_token not in combined
    assert "[gizlendi]" in combined


def test_history_limit_is_capped(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    for index in range(120):
        mongodb.ai_chat_history.insert_one(
            {
                "user_id": uid,
                "role": "user",
                "content": f"mesaj {index}",
                "tool": None,
                "created_at": datetime.utcnow() + timedelta(seconds=index),
            }
        )
    body = _history(
        client, token, query_string={"limit": 10000}
    ).get_json()
    assert len(body["messages"]) <= 100
    assert body["messages"][0]["content"] == "mesaj 20"


def test_chatbot_page_has_history_controls():
    html = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "/api/ai/chat/history" in html
    assert "Gecmisi Temizle" in html
    assert "textContent" in html
    assert "innerHTML" not in html


def test_legacy_ai_chat_page_still_works(client):
    resp = client.get("/ai-chat")
    assert resp.status_code == 200


# ── Dogrudan import regresyonu (dairesel import) ─────────────────────

_REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "module",
    [
        "ai.services.assistant_tools",
        "ai.services.chat_assistant",
        "ai.services.chat_history",
        "ai.services.llm_router",
    ],
)
def test_ai_service_modules_import_directly_in_isolated_process(module):
    """Her servis modulu temiz bir process'te dogrudan import edilebilmelidir.

    Servis modulleri ust duzeyde ``app.database`` import ettiginde, Python
    once ``app`` paketini (ve modul duzeyindeki ``create_app()`` cagrisini)
    calistiriyor; bu da blueprint kaydinda ayni modulu tekrar import ederek
    dairesel import hatasi uretiyordu. Test her modulu ayri bir process'te
    import ederek regresyonu kalici olarak yakalar.
    """
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        cwd=str(_REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, (
        f"{module} dogrudan import edilemedi:\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
