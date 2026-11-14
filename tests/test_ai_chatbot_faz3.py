"""AI Chatbot Faz 3: okunabilir onaylar, analitik yardimi ve ortak guvenlik.

Bu dosya, once basarisiz olacak sekilde yazilmis regresyon testlerini icerir:
- Tum mutating araclarin onay ozeti sahiplik kontrollu okunabilir isim icerir.
- HELP_ONLY analitik/rapor sayfalari gercek yol, eylem ve girdileri belirtir.
- Tum READ araclari auth, kullanici izolasyonu, gecersiz parametre ve bos
  sonuc sozlesmesini saglar.
- Tum CONFIRM araclari onaysiz calismaz; capraz kullanici kaynagi/tokeni,
  tekrar kullanim ve parametre degistirme reddedilir; yalnizca hedef degisir.
- Gecmis 200 mesaj siniri, 2000 karakter siniri, 1-100 okuma siniri ve dar
  maskeleme davranisi.
"""

import threading
from datetime import datetime
from datetime import timedelta

import pytest
from bson import ObjectId

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email


def _chat(client, token, **payload):
    return client.post("/api/ai/chat/", json=payload, headers=auth_headers(token))


def _confirm(client, token, confirmation_token):
    return client.post(
        "/api/ai/chat/confirm",
        json={"confirmation_token": confirmation_token},
        headers=auth_headers(token),
    )


def _uid_of(mongodb, email):
    return str(mongodb.users.find_one({"email": email})["_id"])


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


def _insert_farm(mongodb, user_id, name="Test Tarla"):
    oid = ObjectId()
    mongodb.farms.insert_one({"_id": oid, "user_id": user_id, "name": name})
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


def _insert_notification(mongodb, user_id, title="Uyari", read=False):
    oid = ObjectId()
    mongodb.notifications.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "type": "soil_low",
            "title": title,
            "message": title,
            "read": read,
            "created_at": datetime.utcnow(),
        }
    )
    return oid


def _insert_valve(mongodb, user_id, name="Ana Vana", **extra):
    oid = ObjectId()
    mongodb.irrigation.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "name": name,
            "status": "kapalı",
            **extra,
        }
    )
    return oid


def _insert_schedule(mongodb, user_id, farm_id, name="Sabah Sulama", **extra):
    oid = ObjectId()
    mongodb.irrigation_schedules.insert_one(
        {
            "_id": oid,
            "user_id": user_id,
            "farm_id": str(farm_id),
            "name": name,
            "start_time": "08:00",
            "end_time": "09:00",
            "frequency": "daily",
            "status": "active",
            "paused": False,
            **extra,
        }
    )
    return oid


def _two_users(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    token_b, email_b = register_and_login_email(client)
    return token_a, _uid_of(mongodb, email_a), token_b, _uid_of(mongodb, email_b)


# ── Okunabilir onay kartlari ─────────────────────────────────────────


def _confirmation_summary(client, token, tool, params):
    resp = _chat(client, token, tool=tool, params=params)
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert body["requires_confirmation"] is True, body
    return body["confirmation"]["summary"], body


def test_device_confirmation_preview_shows_name_and_short_id(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    device_id = _insert_device(mongodb, uid, "Ruzgar Sensoru", status="offline")

    summary, body = _confirmation_summary(
        client,
        token,
        "set_device_status",
        {"device_id": str(device_id), "status": "active"},
    )
    assert "Ruzgar Sensoru" in summary
    assert str(device_id) not in summary
    assert str(device_id)[-6:] in summary
    assert body["confirmation"]["summary"] == summary


def test_farm_field_and_crop_previews_show_owned_names(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid, "Merkez Tarla")
    field_id = _insert_field(mongodb, uid, farm_id, "Kuzey Parsel")
    crop_id = _insert_crop(
        mongodb,
        uid,
        "Misir",
        farm_id=str(farm_id),
        farm_name="Merkez Tarla",
    )

    summary, _ = _confirmation_summary(
        client,
        token,
        "create_field",
        {"farm_id": str(farm_id), "name": "Guney Parsel"},
    )
    assert "Guney Parsel" in summary
    assert "Merkez Tarla" in summary

    summary, _ = _confirmation_summary(
        client,
        token,
        "create_crop",
        {"crop_name": "Bugday", "farm_id": str(farm_id)},
    )
    assert "Bugday" in summary
    assert "Merkez Tarla" in summary

    summary, _ = _confirmation_summary(
        client,
        token,
        "update_field",
        {"field_id": str(field_id), "name": "Yeni Parsel Adi"},
    )
    assert "Kuzey Parsel" in summary
    assert "Merkez Tarla" in summary
    assert str(field_id) not in summary

    summary, _ = _confirmation_summary(
        client,
        token,
        "update_crop",
        {"crop_id": str(crop_id), "status": "Hasat Edildi"},
    )
    assert "Misir" in summary
    assert "Merkez Tarla" in summary
    assert str(crop_id) not in summary


def test_delete_previews_show_explicit_name_and_irreversibility(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid, "Merkez Tarla")
    field_id = _insert_field(mongodb, uid, farm_id, "Kuzey Parsel")
    crop_id = _insert_crop(mongodb, uid, "Misir")

    summary, _ = _confirmation_summary(
        client, token, "delete_field", {"field_id": str(field_id)}
    )
    assert "Kuzey Parsel" in summary
    assert "geri alinamaz" in summary.lower()
    assert str(field_id) not in summary

    summary, _ = _confirmation_summary(
        client, token, "delete_crop", {"crop_id": str(crop_id)}
    )
    assert "Misir" in summary
    assert "geri alinamaz" in summary.lower()
    assert str(crop_id) not in summary


def test_valve_schedule_notification_previews_are_readable(client, mongodb):
    token, email = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    uid_b = _uid_of(mongodb, email_b)
    farm_id = _insert_farm(mongodb, uid, "Merkez Tarla")
    valve_id = _insert_valve(
        mongodb,
        uid,
        "Ana Vana",
        farm_name="Merkez Tarla",
        device_name="Ruzgar Sensoru",
    )
    schedule_id = _insert_schedule(mongodb, uid, farm_id, "Sabah Sulama")
    notification_id = _insert_notification(mongodb, uid, title="Toprak nemi dusuk")
    _insert_notification(mongodb, uid, title="Ikinci uyari")
    _insert_notification(mongodb, uid_b, title="Baska kullanici uyarisi")

    summary, _ = _confirmation_summary(
        client,
        token,
        "set_valve_status",
        {"valve_id": str(valve_id), "status": "açık"},
    )
    assert "Ana Vana" in summary
    assert "Merkez Tarla" in summary or "Ruzgar Sensoru" in summary
    assert str(valve_id) not in summary

    summary, _ = _confirmation_summary(
        client,
        token,
        "set_schedule_status",
        {"schedule_id": str(schedule_id), "action": "start"},
    )
    assert "Sabah Sulama" in summary
    assert "baslatilacak" in summary.lower()
    assert str(schedule_id) not in summary

    summary, _ = _confirmation_summary(
        client,
        token,
        "mark_notification_read",
        {"notification_id": str(notification_id), "read": True},
    )
    assert "Toprak nemi dusuk" in summary
    assert str(notification_id) not in summary

    summary, _ = _confirmation_summary(client, token, "mark_all_notifications_read", {})
    assert "2" in summary
    assert "bildirim" in summary.lower()


def _create_and_confirm(client, token, tool, params):
    created = _chat(client, token, tool=tool, params=params)
    assert created.status_code == 200, created.get_data(as_text=True)
    body = created.get_json()
    assert body["requires_confirmation"] is True, body
    return _confirm(client, token, body["confirmation"]["token"])


def test_success_messages_use_target_names(client, mongodb):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = _insert_farm(mongodb, uid, "Merkez Tarla")
    field_id = _insert_field(mongodb, uid, farm_id, "Kuzey Parsel")
    crop_id = _insert_crop(mongodb, uid, "Misir")
    schedule_id = _insert_schedule(mongodb, uid, farm_id, "Sabah Sulama")
    notification_id = _insert_notification(mongodb, uid, title="Toprak nemi dusuk")

    approved = _create_and_confirm(
        client,
        token,
        "update_crop",
        {"crop_id": str(crop_id), "status": "Hasat Edildi"},
    )
    assert "Misir" in approved.get_json()["reply"]

    approved = _create_and_confirm(
        client,
        token,
        "update_field",
        {"field_id": str(field_id), "name": "Yeni Parsel"},
    )
    assert "Kuzey Parsel" in approved.get_json()["reply"]

    approved = _create_and_confirm(
        client,
        token,
        "set_schedule_status",
        {"schedule_id": str(schedule_id), "action": "start"},
    )
    assert "Sabah Sulama" in approved.get_json()["reply"]

    approved = _create_and_confirm(
        client,
        token,
        "mark_notification_read",
        {"notification_id": str(notification_id), "read": True},
    )
    assert "Toprak nemi dusuk" in approved.get_json()["reply"]

    approved = _create_and_confirm(
        client, token, "delete_crop", {"crop_id": str(crop_id)}
    )
    assert "Misir" in approved.get_json()["reply"]


# ── HELP_ONLY analitik ve rapor yardimi ──────────────────────────────

_HELP_INVENTORY = (
    (
        "toprak analizi nasil kullanilir",
        "toprak",
        "/toprak-analizi",
        "/api/soil/tests",
        "field_id",
    ),
    (
        "gubre onerisi nasil kullanilir",
        "gubre",
        "/guubre-oneri",
        "/api/fertilizer/recommend",
        "crop_type",
    ),
    (
        "hasat tahmini nasil kullanilir",
        "hasat",
        "/hasat-tahmini",
        "/api/harvest/predict",
        "planting_date",
    ),
    (
        "tarla donusumu nasil kullanilir",
        "donusum",
        "/tarla-dongusu",
        "/api/crop-rotation/suggest",
        "current_crop",
    ),
    (
        "rapor nasil indirilir",
        "raporlar",
        "/ayarlar",
        "/api/reports/weekly",
        "farm_id",
    ),
)


@pytest.mark.parametrize("query,key,path,api,input_token", _HELP_INVENTORY)
def test_help_only_pages_have_real_routes_actions_and_inputs(
    client, app, query, key, path, api, input_token
):
    token = register_and_login(client)
    resp = _chat(client, token, query=query)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] == "system_help"
    pages = body["data"]["pages"]
    assert len(pages) == 1, pages
    page = pages[0]
    assert page["key"] == key
    assert page["path"] == path
    assert page["mode"] == "HELP_ONLY"
    assert page.get("actions")
    assert input_token in page.get("required_inputs", "")
    assert api in page.get("api", [])

    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert path in rules
    assert api in rules


# ── Tum READ araclari icin ortak guvenlik sozlesmesi ─────────────────

_FAKE_ID = "a" * 24

_READ_PARAMS = {
    "dashboard_summary": {},
    "device_status": {},
    "device_stats": {"device_id": _FAKE_ID},
    "device_readings": {"device_id": _FAKE_ID},
    "irrigation_latest": {},
    "irrigation_history": {},
    "list_fields": {},
    "field_detail": {"field_id": _FAKE_ID},
    "list_crops": {},
    "crop_detail": {"crop_id": _FAKE_ID},
    "list_farms": {},
    "list_valves": {},
    "list_schedules": {},
    "list_notifications": {},
    "alert_summary": {},
    "map_summary": {},
    "compare_devices": {"device_a": _FAKE_ID, "device_b": "b" * 24},
    "get_preferences": {},
    "get_thresholds": {},
    "system_help": {},
    "admin_platform_stats": {},
}

_READ_ID_TOOLS = {
    "device_stats",
    "device_readings",
    "field_detail",
    "crop_detail",
    "compare_devices",
}

_FOREIGN_NAMES = (
    "Yabanci Tarla",
    "Yabanci Parsel",
    "Yabanci Urun",
    "Yabanci Cihaz A",
    "Yabanci Cihaz B",
    "Yabanci Bildirim",
    "Yabanci Vana",
    "Yabanci Plan",
)


def _seed_foreign_records(mongodb, uid):
    farm_id = _insert_farm(mongodb, uid, "Yabanci Tarla")
    field_id = _insert_field(mongodb, uid, farm_id, "Yabanci Parsel")
    crop_id = _insert_crop(mongodb, uid, "Yabanci Urun")
    device_a = _insert_device(mongodb, uid, "Yabanci Cihaz A")
    device_b = _insert_device(mongodb, uid, "Yabanci Cihaz B")
    notification_id = _insert_notification(mongodb, uid, title="Yabanci Bildirim")
    valve_id = _insert_valve(mongodb, uid, "Yabanci Vana")
    schedule_id = _insert_schedule(mongodb, uid, farm_id, "Yabanci Plan")
    return {
        "farm_id": farm_id,
        "field_id": field_id,
        "crop_id": crop_id,
        "device_a": device_a,
        "device_b": device_b,
        "notification_id": notification_id,
        "valve_id": valve_id,
        "schedule_id": schedule_id,
    }


def _foreign_params(tool, ids):
    if tool in ("device_stats", "device_readings"):
        return {"device_id": str(ids["device_a"])}
    if tool == "field_detail":
        return {"field_id": str(ids["field_id"])}
    if tool == "crop_detail":
        return {"crop_id": str(ids["crop_id"])}
    if tool == "compare_devices":
        return {
            "device_a": str(ids["device_a"]),
            "device_b": str(ids["device_b"]),
        }
    return dict(_READ_PARAMS[tool])


@pytest.mark.parametrize("tool", sorted(_READ_PARAMS))
def test_every_read_tool_requires_auth(anon_client, tool):
    resp = anon_client.post("/api/ai/chat/", json={"tool": tool, "params": {}})
    assert resp.status_code == 401


@pytest.mark.parametrize("tool", sorted(_READ_PARAMS))
def test_every_read_tool_rejects_unknown_params(client, mongodb, tool):
    token, email = register_and_login_email(client)
    if tool == "admin_platform_stats":
        mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
    params = dict(_READ_PARAMS[tool])
    params["unexpected_field_xyz"] = 1
    resp = _chat(client, token, tool=tool, params=params)
    assert resp.status_code == 400, resp.get_data(as_text=True)
    assert "gecersiz parametre" in resp.get_json()["error"].lower()


@pytest.mark.parametrize("tool", sorted(_READ_PARAMS))
def test_every_read_tool_is_user_isolated(client, mongodb, tool):
    token_a, _email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_b = _uid_of(mongodb, email_b)
    ids = _seed_foreign_records(mongodb, uid_b)

    resp = _chat(client, token_a, tool=tool, params=_foreign_params(tool, ids))
    raw = resp.get_data(as_text=True)
    for name in _FOREIGN_NAMES:
        assert name not in raw, (tool, name, raw)

    if tool == "admin_platform_stats":
        assert resp.status_code == 403
    elif tool in _READ_ID_TOOLS:
        assert resp.status_code == 404
    else:
        assert resp.status_code == 200
        assert resp.get_json()["success"] is True


@pytest.mark.parametrize("tool", sorted(_READ_PARAMS))
def test_every_read_tool_handles_empty_result(client, mongodb, tool):
    token = register_and_login(client)
    resp = _chat(client, token, tool=tool, params=dict(_READ_PARAMS[tool]))
    if tool == "admin_platform_stats":
        assert resp.status_code == 403
        return
    if tool in _READ_ID_TOOLS:
        assert resp.status_code == 404, resp.get_data(as_text=True)
    else:
        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert resp.get_json()["success"] is True
    assert _FOREIGN_NAMES[0] not in resp.get_data(as_text=True)


# ── Tum CONFIRM araclari icin ortak guvenlik sozlesmesi ──────────────

_CONFIRM_TOOLS = (
    "set_device_status",
    "create_crop",
    "update_crop",
    "delete_crop",
    "create_field",
    "update_field",
    "delete_field",
    "mark_notification_read",
    "mark_all_notifications_read",
    "set_valve_status",
    "set_schedule_status",
)


def _make_confirm_case(mongodb, uid_a, uid_b, tool):
    farm_a = _insert_farm(mongodb, uid_a, "A Tarla")
    farm_b = _insert_farm(mongodb, uid_b, "B Tarla")

    if tool == "set_device_status":
        target = _insert_device(mongodb, uid_a, "A Hedef Cihaz", status="offline")
        other = _insert_device(mongodb, uid_a, "A Diger Cihaz", status="offline")
        foreign = _insert_device(mongodb, uid_b, "B Cihaz", status="offline")
        return {
            "params": {"device_id": str(target), "status": "active"},
            "foreign_params": {"device_id": str(foreign), "status": "active"},
            "tamper_params": {"device_id": str(other), "status": "active"},
            "changed": lambda: mongodb.devices.find_one({"_id": target})["status"]
            == "active",
            "other_unchanged": lambda: mongodb.devices.find_one({"_id": other})[
                "status"
            ]
            == "offline",
            "foreign_unchanged": lambda: mongodb.devices.find_one({"_id": foreign})[
                "status"
            ]
            == "offline",
        }

    if tool == "create_crop":
        name = "A Yeni Urun"
        return {
            "params": {"crop_name": name, "farm_id": str(farm_a)},
            "foreign_params": {"crop_name": "Sizinti", "farm_id": str(farm_b)},
            "tamper_params": {"crop_name": "Tamper", "farm_id": str(farm_a)},
            "changed": lambda: mongodb.crops.count_documents(
                {"user_id": uid_a, "crop_name": name}
            )
            == 1,
            "other_unchanged": lambda: mongodb.crops.count_documents({"user_id": uid_b})
            == 0,
            "foreign_unchanged": lambda: mongodb.crops.count_documents(
                {"user_id": uid_b}
            )
            == 0,
        }

    if tool == "update_crop":
        target = _insert_crop(mongodb, uid_a, "A Bugday", farm_name="A Tarla")
        other = _insert_crop(mongodb, uid_a, "A Arpa")
        foreign = _insert_crop(mongodb, uid_b, "B Urun")
        return {
            "params": {"crop_id": str(target), "status": "Hasat Edildi"},
            "foreign_params": {"crop_id": str(foreign), "status": "Hasat Edildi"},
            "tamper_params": {"crop_id": str(other), "status": "Hasat Edildi"},
            "changed": lambda: mongodb.crops.find_one({"_id": target})["status"]
            == "Hasat Edildi",
            "other_unchanged": lambda: mongodb.crops.find_one({"_id": other})["status"]
            == "Planlandi",
            "foreign_unchanged": lambda: mongodb.crops.find_one({"_id": foreign})[
                "status"
            ]
            == "Planlandi",
        }

    if tool == "delete_crop":
        target = _insert_crop(mongodb, uid_a, "A Silinecek")
        other = _insert_crop(mongodb, uid_a, "A Kalacak")
        foreign = _insert_crop(mongodb, uid_b, "B Urun")
        return {
            "params": {"crop_id": str(target)},
            "foreign_params": {"crop_id": str(foreign)},
            "tamper_params": {"crop_id": str(other)},
            "changed": lambda: mongodb.crops.find_one({"_id": target}) is None,
            "other_unchanged": lambda: mongodb.crops.find_one({"_id": other})
            is not None,
            "foreign_unchanged": lambda: mongodb.crops.find_one({"_id": foreign})
            is not None,
        }

    if tool == "create_field":
        name = "A Yeni Parsel"
        return {
            "params": {"farm_id": str(farm_a), "name": name},
            "foreign_params": {"farm_id": str(farm_b), "name": "Sizinti"},
            "tamper_params": {"farm_id": str(farm_a), "name": "Tamper"},
            "changed": lambda: mongodb.fields.count_documents(
                {"user_id": uid_a, "name": name}
            )
            == 1,
            "other_unchanged": lambda: mongodb.fields.count_documents(
                {"user_id": uid_b}
            )
            == 0,
            "foreign_unchanged": lambda: mongodb.fields.count_documents(
                {"user_id": uid_b}
            )
            == 0,
        }

    if tool == "update_field":
        target = _insert_field(mongodb, uid_a, farm_a, "A Eski Parsel")
        other = _insert_field(mongodb, uid_a, farm_a, "A Diger Parsel")
        foreign = _insert_field(mongodb, uid_b, farm_b, "B Parsel")
        return {
            "params": {"field_id": str(target), "name": "A Yeni Parsel"},
            "foreign_params": {"field_id": str(foreign), "name": "Sizinti"},
            "tamper_params": {"field_id": str(other), "name": "Tamper"},
            "changed": lambda: mongodb.fields.find_one({"_id": target})["name"]
            == "A Yeni Parsel",
            "other_unchanged": lambda: mongodb.fields.find_one({"_id": other})["name"]
            == "A Diger Parsel",
            "foreign_unchanged": lambda: mongodb.fields.find_one({"_id": foreign})[
                "name"
            ]
            == "B Parsel",
        }

    if tool == "delete_field":
        target = _insert_field(mongodb, uid_a, farm_a, "A Silinecek")
        other = _insert_field(mongodb, uid_a, farm_a, "A Kalacak")
        foreign = _insert_field(mongodb, uid_b, farm_b, "B Parsel")
        return {
            "params": {"field_id": str(target)},
            "foreign_params": {"field_id": str(foreign)},
            "tamper_params": {"field_id": str(other)},
            "changed": lambda: mongodb.fields.find_one({"_id": target}) is None,
            "other_unchanged": lambda: mongodb.fields.find_one({"_id": other})
            is not None,
            "foreign_unchanged": lambda: mongodb.fields.find_one({"_id": foreign})
            is not None,
        }

    if tool == "mark_notification_read":
        target = _insert_notification(mongodb, uid_a, title="A Bildirim", read=False)
        other = _insert_notification(mongodb, uid_a, title="A Diger", read=False)
        foreign = _insert_notification(mongodb, uid_b, title="B Bildirim", read=False)
        return {
            "params": {"notification_id": str(target), "read": True},
            "foreign_params": {"notification_id": str(foreign), "read": True},
            "tamper_params": {"notification_id": str(other), "read": True},
            "changed": lambda: mongodb.notifications.find_one({"_id": target})["read"]
            is True,
            "other_unchanged": lambda: mongodb.notifications.find_one({"_id": other})[
                "read"
            ]
            is False,
            "foreign_unchanged": lambda: mongodb.notifications.find_one(
                {"_id": foreign}
            )["read"]
            is False,
        }

    if tool == "mark_all_notifications_read":
        target = _insert_notification(mongodb, uid_a, title="A Birinci", read=False)
        _insert_notification(mongodb, uid_a, title="A Ikinci", read=False)
        foreign = _insert_notification(mongodb, uid_b, title="B Bildirim", read=False)
        return {
            "params": {},
            "foreign_params": None,
            "tamper_params": {"notification_id": str(target)},
            "changed": lambda: mongodb.notifications.count_documents(
                {"user_id": uid_a, "read": False}
            )
            == 0,
            "other_unchanged": lambda: mongodb.notifications.find_one({"_id": foreign})[
                "read"
            ]
            is False,
            "foreign_unchanged": lambda: mongodb.notifications.find_one(
                {"_id": foreign}
            )["read"]
            is False,
        }

    if tool == "set_valve_status":
        target = _insert_valve(mongodb, uid_a, "A Vana")
        other = _insert_valve(mongodb, uid_a, "A Diger Vana")
        foreign = _insert_valve(mongodb, uid_b, "B Vana")
        return {
            "params": {"valve_id": str(target), "status": "açık"},
            "foreign_params": {"valve_id": str(foreign), "status": "açık"},
            "tamper_params": {"valve_id": str(other), "status": "açık"},
            "changed": lambda: mongodb.irrigation.find_one({"_id": target})["status"]
            == "açık",
            "other_unchanged": lambda: mongodb.irrigation.find_one({"_id": other})[
                "status"
            ]
            == "kapalı",
            "foreign_unchanged": lambda: mongodb.irrigation.find_one({"_id": foreign})[
                "status"
            ]
            == "kapalı",
        }

    if tool == "set_schedule_status":
        target = _insert_schedule(mongodb, uid_a, farm_a, "A Plan")
        other = _insert_schedule(mongodb, uid_a, farm_a, "A Diger Plan")
        foreign = _insert_schedule(mongodb, uid_b, farm_b, "B Plan")
        return {
            "params": {"schedule_id": str(target), "action": "start"},
            "foreign_params": {"schedule_id": str(foreign), "action": "start"},
            "tamper_params": {"schedule_id": str(other), "action": "start"},
            "changed": lambda: mongodb.irrigation_schedules.find_one({"_id": target})[
                "status"
            ]
            == "running",
            "other_unchanged": lambda: mongodb.irrigation_schedules.find_one(
                {"_id": other}
            )["status"]
            == "active",
            "foreign_unchanged": lambda: mongodb.irrigation_schedules.find_one(
                {"_id": foreign}
            )["status"]
            == "active",
        }

    raise AssertionError(f"bilinmeyen arac: {tool}")


@pytest.mark.parametrize("tool", _CONFIRM_TOOLS)
def test_confirm_tool_does_not_execute_without_confirmation(client, mongodb, tool):
    token_a, uid_a, _token_b, uid_b = _two_users(client, mongodb)
    case = _make_confirm_case(mongodb, uid_a, uid_b, tool)
    _summary, body = _confirmation_summary(client, token_a, tool, case["params"])
    assert body["confirmation"]["token"]
    assert case["changed"]() is False
    assert case["other_unchanged"]() is True
    assert case["foreign_unchanged"]() is True


@pytest.mark.parametrize("tool", _CONFIRM_TOOLS)
def test_confirm_tool_changes_only_target_after_approval(client, mongodb, tool):
    token_a, uid_a, _token_b, uid_b = _two_users(client, mongodb)
    case = _make_confirm_case(mongodb, uid_a, uid_b, tool)
    _summary, body = _confirmation_summary(client, token_a, tool, case["params"])
    approved = _confirm(client, token_a, body["confirmation"]["token"])
    assert approved.status_code == 200, approved.get_data(as_text=True)
    assert case["changed"]() is True
    assert case["other_unchanged"]() is True
    assert case["foreign_unchanged"]() is True


@pytest.mark.parametrize("tool", _CONFIRM_TOOLS)
def test_confirm_tool_rejects_cross_user_resource(client, mongodb, tool):
    token_a, uid_a, _token_b, uid_b = _two_users(client, mongodb)
    case = _make_confirm_case(mongodb, uid_a, uid_b, tool)
    if case["foreign_params"] is None:
        pytest.skip("arac parametresiz; sahiplik disi kaynak yok")
    resp = _chat(client, token_a, tool=tool, params=case["foreign_params"])
    assert resp.status_code == 404, resp.get_data(as_text=True)
    assert "requires_confirmation" not in resp.get_json()
    assert case["changed"]() is False
    assert case["foreign_unchanged"]() is True


@pytest.mark.parametrize("tool", _CONFIRM_TOOLS)
def test_confirm_tool_rejects_other_users_token(client, mongodb, tool):
    token_a, uid_a, token_b, uid_b = _two_users(client, mongodb)
    case = _make_confirm_case(mongodb, uid_a, uid_b, tool)
    _summary, body = _confirmation_summary(client, token_a, tool, case["params"])
    confirmation_token = body["confirmation"]["token"]

    stolen = _confirm(client, token_b, confirmation_token)
    assert stolen.status_code == 404
    assert case["changed"]() is False

    approved = _confirm(client, token_a, confirmation_token)
    assert approved.status_code == 200
    assert case["changed"]() is True


@pytest.mark.parametrize("tool", _CONFIRM_TOOLS)
def test_confirm_tool_rejects_replay_and_ignores_tampering(client, mongodb, tool):
    token_a, uid_a, _token_b, uid_b = _two_users(client, mongodb)
    case = _make_confirm_case(mongodb, uid_a, uid_b, tool)
    _summary, body = _confirmation_summary(client, token_a, tool, case["params"])
    confirmation_token = body["confirmation"]["token"]

    tampered = client.post(
        "/api/ai/chat/confirm",
        json={
            "confirmation_token": confirmation_token,
            "params": case["tamper_params"],
        },
        headers=auth_headers(token_a),
    )
    assert tampered.status_code == 200, tampered.get_data(as_text=True)
    assert case["changed"]() is True
    assert case["other_unchanged"]() is True
    assert case["foreign_unchanged"]() is True

    replay = _confirm(client, token_a, confirmation_token)
    assert replay.status_code == 400
    assert case["changed"]() is True
    assert case["other_unchanged"]() is True


def test_confirmation_token_is_consumed_once_under_concurrency(client, mongodb):
    """Ayni token iki es zamanli istekte yalnizca bir kez tuketilmelidir."""
    from ai.services.assistant_tools import TOOLS
    from ai.services.assistant_tools import ToolError
    from ai.services.assistant_tools import confirmation_token_digest
    from ai.services.assistant_tools import consume_confirmation
    from ai.services.assistant_tools import create_confirmation

    user_id = "concurrent-kullanici"
    token = create_confirmation(
        user_id,
        TOOLS["mark_all_notifications_read"],
        {},
        "es zamanli test",
    )
    barrier = threading.Barrier(2)
    results = []
    results_lock = threading.Lock()

    def worker():
        barrier.wait()
        try:
            consume_confirmation(user_id, token)
            outcome = "ok"
        except ToolError as exc:
            outcome = f"hata:{exc.status}"
        with results_lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert sorted(results) == ["hata:400", "ok"]
    stored = mongodb.ai_chat_confirmations.find_one(
        {"_id": confirmation_token_digest(token)}
    )
    assert stored is not None
    assert stored["used"] is True
    # Ham token veritabaninda hicbir alanda bulunmamali.
    assert mongodb.ai_chat_confirmations.find_one({"_id": token}) is None
    assert stored.get("token") is None


# ── Gecmis sinirlari ve dar maskeleme ───────────────────────────────


def _history(client, token, method="get", **kwargs):
    if method == "get":
        return client.get("/api/ai/chat/history", headers=auth_headers(token), **kwargs)
    return client.delete("/api/ai/chat/history", headers=auth_headers(token), **kwargs)


def test_history_prune_removes_only_oldest_own_messages(client, mongodb):
    token_a, email_a = register_and_login_email(client)
    token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)
    base = datetime.utcnow() - timedelta(days=1)
    for index in range(199):
        mongodb.ai_chat_history.insert_one(
            {
                "user_id": uid_a,
                "role": "user",
                "content": f"eski {index}",
                "tool": None,
                "created_at": base + timedelta(seconds=index),
            }
        )
    for index in range(5):
        mongodb.ai_chat_history.insert_one(
            {
                "user_id": uid_b,
                "role": "user",
                "content": f"b {index}",
                "tool": None,
                "created_at": base + timedelta(seconds=index),
            }
        )

    _chat(client, token_a, query="cihazlarimi goster")

    assert mongodb.ai_chat_history.count_documents({"user_id": uid_a}) == 200
    assert mongodb.ai_chat_history.count_documents({"user_id": uid_b}) == 5
    contents = {
        item["content"] for item in mongodb.ai_chat_history.find({"user_id": uid_a})
    }
    assert "eski 0" not in contents
    assert "eski 1" in contents
    assert "cihazlarimi goster" in contents
    assert _history(client, token_b).get_json()["messages"][0]["content"] == "b 0"


def test_chat_rejects_message_over_2000_chars(client):
    token = register_and_login(client)
    resp = _chat(client, token, query="x" * 2001)
    assert resp.status_code == 400
    assert "2000" in resp.get_json()["error"]


@pytest.mark.parametrize(
    "limit,expected",
    [(0, 1), (-7, 1), (1, 1), (10000, 100)],
)
def test_history_read_limit_is_clamped(client, mongodb, limit, expected):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    base = datetime.utcnow()
    for index in range(120):
        mongodb.ai_chat_history.insert_one(
            {
                "user_id": uid,
                "role": "user",
                "content": f"mesaj {index}",
                "tool": None,
                "created_at": base + timedelta(seconds=index),
            }
        )
    body = _history(client, token, query_string={"limit": limit}).get_json()
    assert len(body["messages"]) == expected


def test_history_masking_is_narrow_for_turkish_text_and_secrets():
    from ai.services.chat_history import sanitize_text

    long_turkish = "cokuzunbirturkcekelimeoldukcabuyukharfsiz"
    assert len(long_turkish) >= 32
    assert sanitize_text(long_turkish) == long_turkish

    token_like = "AbCdEf0123456789AbCdEf0123456789_x"
    assert sanitize_text(token_like) == "[gizlendi]"

    assert "supersecret123" not in sanitize_text("token=supersecret123")
    assert "sk-abcdefghijklmnop1234" not in sanitize_text("key sk-abcdefghijklmnop1234")
