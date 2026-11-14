"""AI sohbet asistani icin allowlist tabanli arac (tool) kayit defteri.

Guvenlik kurallari:
- Yalnizca bu modulde tanimli araclar cagrilabilir.
- Kullanici kimligi her zaman authenticated request context'ten gelir; arac
  parametrelerinde ``user_id`` kabul edilmez.
- Her aracin parametre semasi sunucu tarafinda dogrulanir.
- Veri degistiren araclar acik onay (confirmation token) olmadan calismaz.
- Arac ciktilarinda token, parola, secret veya baska kullaniciya ait veri yer
  almaz.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any
from typing import Callable

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import PyMongoError


class _LazyDB:
    """``app.database.db`` icin tembel vekil.

    ``app.database`` importu ``app`` paketini (ve dolayisiyla modul duzeyindeki
    ``create_app()`` cagrisini) calistirir; o da blueprint kaydinda bu modulu
    tekrar import eder. Ust duzey import bu yuzden dogrudan
    ``import ai.services.assistant_tools`` sirasinda dongu olusturuyordu.
    Gercek import ilk erisime (calisma zamanina) ertelenir.
    """

    def __getattr__(self, name: str) -> Any:
        from app.database import db as _db

        return getattr(_db, name)


db = _LazyDB()

CONFIRMATION_TTL_MINUTES = 10
MAX_STRING_LENGTH = 2000


class ToolError(Exception):
    """Kullaniciya guvenli bir mesajla donebilecek arac hatasi."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
    required_role: str | None = None
    mutating: bool = False
    requires_confirmation: bool = False
    preview: Callable[[dict[str, Any], dict[str, Any]], str] | None = None


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def confirmation_token_digest(token: str) -> str:
    """Ham onay tokenini veritabaninda saklanacak SHA-256 ozetine cevirir."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _uid(user: dict[str, Any]) -> str:
    return str(user["_id"])


def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat() + "Z"
    return value


def _clean_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


_TR_FOLD = str.maketrans(
    {
        "ı": "i",
        "ş": "s",
        "ğ": "g",
        "ü": "u",
        "ö": "o",
        "ç": "c",
        "â": "a",
        "î": "i",
        "û": "u",
    }
)


def _fold(value: Any) -> str:
    """Turkce karakter/aksiyan duyarli arama anahtari uretir."""
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.translate(_TR_FOLD)).strip()


# ── Sahiplik yardimcilari ─────────────────────────────────────────────


def _user_id_values(user_id: str) -> list[Any]:
    values: list[Any] = [user_id]
    try:
        values.append(ObjectId(user_id))
    except (InvalidId, TypeError):
        pass
    return values


def _owns_field(user_id: str, field_id: str) -> bool:
    """field_id, kullaniciya ait bir parsel/cihaz ile eslesiyor mu?"""
    field_id = str(field_id)
    quoted = {"$in": _user_id_values(user_id)}
    try:
        field_oid = ObjectId(field_id)
    except (InvalidId, TypeError):
        field_oid = None

    queries: list[dict[str, Any]] = [{"field_id": field_id, "user_id": quoted}]
    if field_oid is not None:
        queries.append({"_id": field_oid, "user_id": quoted})
    for query in queries:
        if db.fields.find_one(query):
            return True
    return db.devices.find_one({"field_id": field_id, "user_id": quoted}) is not None


def _owned_device(user_id: str, device_id: str) -> dict[str, Any] | None:
    """Cihazi hem ObjectId hem de ozel device_id ile, sahiplik filtreli bul."""
    device_id = str(device_id)
    quoted = {"$in": _user_id_values(user_id)}
    queries: list[dict[str, Any]] = [{"device_id": device_id, "user_id": quoted}]
    try:
        queries.append({"_id": ObjectId(device_id), "user_id": quoted})
    except (InvalidId, TypeError):
        pass
    for query in queries:
        device: dict[str, Any] | None = db.devices.find_one(query)
        if device:
            return device
    return None


def _canonical_device_id(device: dict[str, Any]) -> str:
    return str(device.get("_id") or device.get("device_id"))


def _require_owned_device(user_id: str, device_id: str) -> dict[str, Any]:
    device = _owned_device(user_id, device_id)
    if not device:
        raise ToolError("Cihaz bulunamadi veya size ait degil", 404)
    return device


def _require_owned_field(user_id: str, field_id: str) -> str:
    field_id = str(field_id)
    if not _owns_field(user_id, field_id):
        raise ToolError("Tarla bulunamadi veya size ait degil", 404)
    return field_id


def _user_query(user_id: str, **extra: Any) -> dict[str, Any]:
    """Kullaniciya ait kayitlar icin (string/ObjectId uyumlu) sorgu uretir."""
    query: dict[str, Any] = {"user_id": {"$in": _user_id_values(user_id)}}
    query.update(extra)
    return query


def _owned_doc(collection, doc_id: str, user_id: str) -> dict[str, Any] | None:
    """Koleksiyonda _id + sahiplik ile dokuman arar (string/ObjectId uyumlu)."""
    doc_id = str(doc_id)
    quoted = {"$in": _user_id_values(user_id)}
    queries: list[dict[str, Any]] = [{"_id": doc_id, "user_id": quoted}]
    try:
        queries.insert(0, {"_id": ObjectId(doc_id), "user_id": quoted})
    except (InvalidId, TypeError):
        pass
    for query in queries:
        found: dict[str, Any] | None = collection.find_one(query)
        if found:
            return found
    return None


def _require_owned_farm(user_id: str, farm_id: str) -> dict[str, Any]:
    farm = _owned_doc(db.farms, farm_id, user_id)
    if not farm:
        raise ToolError("Tarla bulunamadi veya size ait degil", 404)
    return farm


def _require_owned_crop(user_id: str, crop_id: str) -> dict[str, Any]:
    crop = _owned_doc(db.crops, crop_id, user_id)
    if not crop:
        raise ToolError("Ekim kaydi bulunamadi veya size ait degil", 404)
    return crop


def _require_owned_valve(user_id: str, valve_id: str) -> dict[str, Any]:
    valve = _owned_doc(db.irrigation, valve_id, user_id)
    if not valve:
        raise ToolError("Vana bulunamadi veya size ait degil", 404)
    return valve


def _require_owned_schedule(user_id: str, schedule_id: str) -> dict[str, Any]:
    schedule = _owned_doc(db.irrigation_schedules, schedule_id, user_id)
    if not schedule:
        raise ToolError("Sulama plani bulunamadi veya size ait degil", 404)
    return schedule


# ── Parametre dogrulama ───────────────────────────────────────────────


def _reject_identity_params(params: dict[str, Any]) -> None:
    """Kullanici kimligi istemciden parametre olarak kabul edilmez."""
    forbidden = {"user_id", "uid", "owner_id"}
    supplied = forbidden.intersection(params)
    if supplied:
        raise ToolError(
            "Kimlik bilgisi parametre olarak gonderilemez: "
            + ", ".join(sorted(supplied)),
            400,
        )


def _check_type(value: Any, expected: str, key: str) -> None:
    if expected == "string":
        if not isinstance(value, str):
            raise ToolError(f"'{key}' metin olmalidir", 400)
    elif expected == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ToolError(f"'{key}' tamsayi olmalidir", 400)
    elif expected == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ToolError(f"'{key}' sayisal olmalidir", 400)
    elif expected == "boolean":
        if not isinstance(value, bool):
            raise ToolError(f"'{key}' true/false olmalidir", 400)


def validate_params(tool: Tool, params: dict[str, Any]) -> None:
    if not isinstance(params, dict):
        raise ToolError("Parametreler nesne (object) olmalidir", 400)

    _reject_identity_params(params)

    schema = tool.parameters
    properties = schema.get("properties", {})
    required = schema.get("required", [])

    missing = [key for key in required if key not in params]
    if missing:
        raise ToolError("Zorunlu parametre eksik: " + ", ".join(sorted(missing)), 400)

    if schema.get("additionalProperties") is False:
        unknown = [key for key in params if key not in properties]
        if unknown:
            raise ToolError("Gecersiz parametre: " + ", ".join(sorted(unknown)), 400)

    for key, value in params.items():
        spec = properties.get(key)
        if not spec:
            continue
        expected = spec.get("type")
        if expected:
            _check_type(value, expected, key)
        if expected == "string":
            max_length = min(
                spec.get("maxLength", MAX_STRING_LENGTH), MAX_STRING_LENGTH
            )
            if len(value) > max_length:
                raise ToolError(f"'{key}' en fazla {max_length} karakter olabilir", 400)
            if "minLength" in spec and len(value) < spec["minLength"]:
                raise ToolError(
                    f"'{key}' en az {spec['minLength']} karakter olmalidir", 400
                )
        if "enum" in spec and value not in spec["enum"]:
            allowed = ", ".join(str(item) for item in spec["enum"])
            raise ToolError(f"'{key}' su degerlerden biri olmali: {allowed}", 400)
        if expected in ("integer", "number"):
            if "minimum" in spec and value < spec["minimum"]:
                raise ToolError(f"'{key}' en az {spec['minimum']} olmalidir", 400)
            if "maximum" in spec and value > spec["maximum"]:
                raise ToolError(f"'{key}' en fazla {spec['maximum']} olabilir", 400)


def _check_role(tool: Tool, user: dict[str, Any]) -> None:
    if tool.required_role and user.get("role", "user") != tool.required_role:
        raise ToolError("Bu islem icin yetkiniz yok", 403)


# ── Arac uygulamalari (read-only) ─────────────────────────────────────


def _list_devices(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.devices.service import DeviceService

    payload, status = DeviceService().list_devices(_uid(user))
    if status != 200:
        raise ToolError("Cihazlar getirilemedi", 503)

    devices = payload.get("devices", [])
    requested = params.get("device_id")
    if requested:
        requested = str(requested)
        devices = [
            device
            for device in devices
            if str(device.get("_id")) == requested
            or str(device.get("device_id")) == requested
        ]
        if not devices:
            raise ToolError("Cihaz bulunamadi veya size ait degil", 404)

    compact = []
    for device in devices:
        compact.append(
            {
                "device_id": str(device.get("_id") or device.get("device_id")),
                "name": device.get("device_name") or device.get("name"),
                "status": device.get("status"),
                "battery_level": device.get("battery_level"),
                "farm_name": device.get("farm_name"),
                "last_seen": _iso(device.get("last_seen")),
                "last_soil_moisture": device.get("last_soil_moisture"),
                "last_temperature": device.get("last_temperature"),
            }
        )

    if not compact:
        summary = "Hesabinizda kayitli cihaz yok."
    else:
        lines = [f"{len(compact)} cihaziniz var:"]
        for device in compact:
            name = device["name"] or device["device_id"]
            lines.append(
                f"- {name}: durum={device['status'] or 'bilinmiyor'}, "
                f"pil={device['battery_level'] if device['battery_level'] is not None else '-'}"
            )
        summary = "\n".join(lines)

    return {"summary": summary, "data": {"count": len(compact), "devices": compact}}


def _device_stats(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    device = _require_owned_device(_uid(user), params["device_id"])
    canonical_id = _canonical_device_id(device)
    hours = int(params.get("hours", 24))
    since = _now() - timedelta(hours=hours)
    readings = list(
        db.sensor_readings.find(
            {
                "$or": [
                    {"metadata.device_id": canonical_id},
                    {"device_id": canonical_id},
                ],
                "timestamp": {"$gte": since},
            }
        )
        .sort("timestamp", -1)
        .limit(5000)
    )

    stats: dict[str, Any] = {
        "device_id": canonical_id,
        "device_name": device.get("device_name"),
        "status": device.get("status"),
        "total_readings": len(readings),
        "period_hours": hours,
    }
    for key in ("soil_moisture", "temperature", "humidity"):
        values = [r.get(key) for r in readings if r.get(key) is not None]
        stats[key] = {
            "avg": round(sum(values) / len(values), 1) if values else None,
            "min": min(values) if values else None,
            "max": max(values) if values else None,
            "latest": values[0] if values else None,
        }
    if readings:
        stats["last_reading_at"] = _iso(readings[0].get("timestamp"))

    name = device.get("device_name") or canonical_id
    summary = (
        f"{name} icin son {hours} saatte {stats['total_readings']} okuma var. "
        f"Ortalama toprak nemi: {stats['soil_moisture']['avg'] if stats['soil_moisture']['avg'] is not None else '-'}, "
        f"sicaklik: {stats['temperature']['avg'] if stats['temperature']['avg'] is not None else '-'}, "
        f"hava nemi: {stats['humidity']['avg'] if stats['humidity']['avg'] is not None else '-'}."
    )
    return {"summary": summary, "data": stats}


def _irrigation_latest(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.services.smart_irrigation import get_latest_decision

    field_id = params.get("field_id")
    if field_id:
        field_id = _require_owned_field(_uid(user), field_id)
        decision = get_latest_decision(field_id, user_id=_uid(user))
        if not decision:
            return {
                "summary": f"{field_id} icin kayitli sulama karari yok.",
                "data": {"field_id": field_id, "decision": None},
            }
        must = "evet" if decision.get("should_irrigate") else "hayir"
        summary = (
            f"{field_id} icin son sulama karari: sulama gerekli mi: {must}, "
            f"oncelik: {decision.get('priority')}, "
            f"tarih: {decision.get('decision_made_at') or decision.get('_created_at')}."
        )
        return {
            "summary": summary,
            "data": {"field_id": field_id, "decision": decision},
        }

    fields = list(
        db.fields.find({"user_id": {"$in": _user_id_values(_uid(user))}}).limit(10)
    )
    if not fields:
        return {
            "summary": "Hesabinizda kayitli parsel yok; sulama karari sorgulanamadi.",
            "data": {"count": 0, "decisions": []},
        }

    decisions = []
    for field in fields:
        field_id = str(field["_id"])
        decision = get_latest_decision(field_id, user_id=_uid(user))
        if decision:
            decisions.append(
                {
                    "field_id": field_id,
                    "should_irrigate": decision.get("should_irrigate"),
                    "priority": decision.get("priority"),
                    "decision_made_at": decision.get("decision_made_at"),
                }
            )

    if not decisions:
        summary = "Parcelleriniz icin kayitli sulama karari bulunmuyor."
    else:
        lines = [f"{len(decisions)} parsel icin son sulama kararlari:"]
        for item in decisions:
            lines.append(
                f"- {item['field_id']}: "
                f"{'sulama oneriliyor' if item['should_irrigate'] else 'sulama gerekmiyor'}"
                f" (oncelik: {item['priority']})"
            )
        summary = "\n".join(lines)
    return {
        "summary": summary,
        "data": {"count": len(decisions), "decisions": decisions},
    }


def _irrigation_history(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.services.smart_irrigation import get_decision_history

    days = int(params.get("days", 7))
    field_id = params.get("field_id")
    if not field_id:
        # Field secilmemisse yalnizca kullanicinin kendi parsellerini gez.
        fields = list(
            db.fields.find({"user_id": {"$in": _user_id_values(_uid(user))}}).limit(20)
        )
        if not fields:
            return {
                "summary": "Hesabinizda kayitli parsel yok; sulama gecmisi sorgulanamadi.",
                "data": {"count": 0, "fields": []},
            }
        aggregated = []
        for field in fields:
            fid = str(field["_id"])
            history = get_decision_history(fid, days=days, user_id=_uid(user))
            aggregated.append(
                {
                    "field_id": fid,
                    "field_name": field.get("name"),
                    "count": len(history),
                    "history": history,
                }
            )
        total = sum(item["count"] for item in aggregated)
        lines = [f"Son {days} gunde {total} sulama karari kaydi var:"]
        for item in aggregated:
            lines.append(
                f"- {item['field_name'] or item['field_id']}: {item['count']} kayit"
            )
        return {
            "summary": "\n".join(lines),
            "data": {"count": total, "days": days, "fields": aggregated},
        }

    field_id = _require_owned_field(_uid(user), field_id)
    history = get_decision_history(field_id, days=days, user_id=_uid(user))
    summary = (
        f"{field_id} icin son {days} gunde {len(history)} sulama karari kaydi var."
    )
    return {
        "summary": summary,
        "data": {"field_id": field_id, "count": len(history), "history": history},
    }


def _list_fields(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    query = _user_query(_uid(user))
    if params.get("farm_id"):
        query["farm_id"] = str(params["farm_id"])

    fields = list(db.fields.find(query).sort("created_at", -1).limit(200))
    search = _fold(params.get("search"))
    if search:
        fields = [
            field
            for field in fields
            if search
            in _fold(
                " ".join(
                    str(field.get(key) or "")
                    for key in ("name", "crop_name", "farm_name", "notes")
                )
            )
        ]
    fields = fields[:50]

    compact = [
        {
            "field_id": str(field["_id"]),
            "name": field.get("name"),
            "farm_id": field.get("farm_id"),
            "farm_name": field.get("farm_name"),
            "crop_name": field.get("crop_name"),
            "area_hectare": field.get("area_hectare"),
        }
        for field in fields
    ]
    if not compact:
        summary = (
            "Aramaniza uyan parsel bulunamadi." if search else "Kayitli parseliniz yok."
        )
    else:
        lines = [f"{len(compact)} parsel bulundu:"]
        for field in compact:
            lines.append(
                f"- {field['name'] or field['field_id']}"
                f" (urun: {field['crop_name'] or '-'}, "
                f"alan: {field['area_hectare'] if field['area_hectare'] is not None else '-'} ha)"
            )
        summary = "\n".join(lines)
    return {"summary": summary, "data": {"count": len(compact), "fields": compact}}


def _field_detail(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    field = _owned_doc(db.fields, params["field_id"], _uid(user))
    if not field:
        raise ToolError("Parsel bulunamadi veya size ait degil", 404)
    field_id = str(field["_id"])
    devices = list(
        db.devices.find(_user_query(_uid(user), field_id=field_id), {"device_name": 1})
    )
    from app.services.smart_irrigation import get_latest_decision

    decision = get_latest_decision(field_id, user_id=_uid(user))
    data = {
        "field_id": field_id,
        "name": field.get("name"),
        "farm_id": field.get("farm_id"),
        "farm_name": field.get("farm_name"),
        "crop_name": field.get("crop_name"),
        "area_hectare": field.get("area_hectare"),
        "notes": field.get("notes"),
        "device_count": len(devices),
        "latest_irrigation_decision": decision,
    }
    summary = (
        f"{field.get('name') or field_id}: urun={field.get('crop_name') or '-'}, "
        f"tarla={field.get('farm_name') or '-'}, "
        f"alan={field.get('area_hectare') if field.get('area_hectare') is not None else '-'} ha, "
        f"cihaz={len(devices)}."
    )
    if decision:
        summary += (
            " Son sulama karari: "
            + (
                "sulama oneriliyor"
                if decision.get("should_irrigate")
                else "sulama gerekmiyor"
            )
            + f" (oncelik: {decision.get('priority')})."
        )
    return {"summary": summary, "data": data}


def _list_crops(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    query = _user_query(_uid(user))
    if params.get("farm_id"):
        query["farm_id"] = str(params["farm_id"])
    if params.get("status"):
        query["status"] = str(params["status"])

    crops = list(db.crops.find(query).sort("created_at", -1).limit(200))
    search = _fold(params.get("search"))
    if search:
        crops = [
            crop
            for crop in crops
            if search
            in _fold(
                " ".join(
                    str(crop.get(key) or "")
                    for key in ("crop_name", "farm_name", "status")
                )
            )
        ]
    crops = crops[:50]

    compact = [
        {
            "crop_id": str(crop["_id"]),
            "crop_name": crop.get("crop_name"),
            "farm_id": crop.get("farm_id"),
            "farm_name": crop.get("farm_name"),
            "status": crop.get("status"),
            "plant_date": crop.get("plant_date"),
            "harvest_date": crop.get("harvest_date"),
        }
        for crop in crops
    ]
    if not compact:
        summary = (
            "Aramaniza uyan ekim kaydi bulunamadi."
            if search
            else "Kayitli ekim planiniz yok."
        )
    else:
        lines = [f"{len(compact)} ekim kaydi bulundu:"]
        for crop in compact:
            lines.append(
                f"- {crop['crop_name'] or '-'} (durum: {crop['status'] or '-'}, "
                f"tarla: {crop['farm_name'] or '-'})"
            )
        summary = "\n".join(lines)
    return {"summary": summary, "data": {"count": len(compact), "crops": compact}}


def _crop_detail(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    crop = _require_owned_crop(_uid(user), params["crop_id"])
    data = {
        "crop_id": str(crop["_id"]),
        "crop_name": crop.get("crop_name"),
        "farm_id": crop.get("farm_id"),
        "farm_name": crop.get("farm_name"),
        "status": crop.get("status"),
        "plant_date": crop.get("plant_date"),
        "harvest_date": crop.get("harvest_date"),
        "created_at": _iso(crop.get("created_at")),
    }
    summary = (
        f"{crop.get('crop_name') or data['crop_id']}: durum={crop.get('status') or '-'}, "
        f"tarla={crop.get('farm_name') or '-'}, "
        f"ekim={crop.get('plant_date') or '-'}, hasat={crop.get('harvest_date') or '-'}."
    )
    return {"summary": summary, "data": data}


def _list_notifications(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    limit = int(params.get("limit", 10))
    query = _user_query(_uid(user))
    if params.get("unread_only"):
        query["read"] = False

    notifications = list(
        db.notifications.find(query).sort("created_at", -1).limit(limit)
    )
    unread = db.notifications.count_documents(_user_query(_uid(user), read=False))
    compact = [
        {
            "notification_id": str(item["_id"]),
            "title": item.get("title") or item.get("subject"),
            "message": item.get("message") or item.get("body"),
            "read": bool(item.get("read")),
            "created_at": _iso(item.get("created_at")),
        }
        for item in notifications
    ]
    summary = f"{len(compact)} bildirim gosteriliyor; okunmamis toplam: {unread}."
    if compact:
        summary += "\n" + "\n".join(
            f"- {'(okunmadi) ' if not item['read'] else ''}{item['title'] or item['notification_id']}"
            for item in compact[:5]
        )
    return {
        "summary": summary,
        "data": {"count": len(compact), "unread": unread, "notifications": compact},
    }


def _dashboard_summary(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    farms = db.farms.count_documents(_user_query(uid))
    fields = db.fields.count_documents(_user_query(uid))
    crops = db.crops.count_documents(_user_query(uid))
    devices = list(db.devices.find(_user_query(uid)))
    online = sum(
        1 for device in devices if device.get("status") in ("online", "active")
    )
    valves_open = db.irrigation.count_documents(
        _user_query(uid, status={"$in": ["açık", "acik"]})
    )
    unread = db.notifications.count_documents(_user_query(uid, read=False))
    device_ids = list({_canonical_device_id(device) for device in devices})
    device_ids += [
        str(device.get("device_id")) for device in devices if device.get("device_id")
    ]
    since = _now() - timedelta(hours=24)
    readings = (
        db.sensor_readings.count_documents(
            {
                "metadata.device_id": {"$in": device_ids},
                "timestamp": {"$gte": since},
            }
        )
        if device_ids
        else 0
    )
    summary = (
        f"Genel durum: {farms} tarla, {fields} parsel, {crops} ekim kaydi, "
        f"{len(devices)} cihaz ({online} aktif/online), {valves_open} acik vana, "
        f"{unread} okunmamis bildirim. Son 24 saatte {readings} sensor okumasi alindi."
    )
    return {
        "summary": summary,
        "data": {
            "farms": farms,
            "fields": fields,
            "crops": crops,
            "devices": len(devices),
            "devices_online": online,
            "valves_open": valves_open,
            "unread_notifications": unread,
            "readings_last_24h": readings,
        },
    }


def _device_readings(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    device = _require_owned_device(_uid(user), params["device_id"])
    device_id = _canonical_device_id(device)
    hours = int(params.get("hours", 24))
    limit = int(params.get("limit", 20))
    since = _now() - timedelta(hours=hours)
    readings = list(
        db.sensor_readings.find(
            {
                "$or": [
                    {"metadata.device_id": device_id},
                    {"device_id": device_id},
                ],
                "timestamp": {"$gte": since},
            }
        )
        .sort("timestamp", -1)
        .limit(limit)
    )
    compact = [
        {
            "timestamp": _iso(reading.get("timestamp")),
            "soil_moisture": reading.get("soil_moisture"),
            "temperature": reading.get("temperature"),
            "humidity": reading.get("humidity"),
            "light": reading.get("light"),
        }
        for reading in readings
    ]
    name = device.get("device_name") or device_id
    summary = (
        f"{name} icin son {hours} saatte {len(compact)} okuma listelendi."
        if compact
        else f"{name} icin son {hours} saatte sensor okumasi bulunamadi."
    )
    return {
        "summary": summary,
        "data": {"device_id": device_id, "hours": hours, "readings": compact},
    }


def _list_farms(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    farms = list(db.farms.find(_user_query(uid)).sort("created_at", -1).limit(50))
    search = _fold(params.get("search"))
    if search:
        farms = [
            farm
            for farm in farms
            if search
            in _fold(
                " ".join(
                    str(farm.get(key) or "")
                    for key in ("name", "city", "district", "location")
                )
            )
        ]
    compact = []
    for farm in farms:
        farm_id = str(farm["_id"])
        compact.append(
            {
                "farm_id": farm_id,
                "name": farm.get("name"),
                "city": farm.get("city"),
                "district": farm.get("district"),
                "area_hectare": farm.get("area_hectare") or farm.get("area"),
                "field_count": db.fields.count_documents(
                    _user_query(uid, farm_id=farm_id)
                ),
                "device_count": db.devices.count_documents(
                    _user_query(uid, farm_id=farm_id)
                ),
            }
        )
    if not compact:
        summary = (
            "Aramaniza uyan tarla bulunamadi." if search else "Kayitli tarlaniz yok."
        )
    else:
        lines = [f"{len(compact)} tarla bulundu:"]
        for farm in compact:
            lines.append(
                f"- {farm['name'] or farm['farm_id']} "
                f"({farm['district'] or '-'}/{farm['city'] or '-'}): "
                f"{farm['field_count']} parsel, {farm['device_count']} cihaz"
            )
        summary = "\n".join(lines)
    return {"summary": summary, "data": {"count": len(compact), "farms": compact}}


def _list_valves(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    valves = list(db.irrigation.find(_user_query(uid)).sort("created_at", -1).limit(50))
    compact = [
        {
            "valve_id": str(valve["_id"]),
            "name": valve.get("name"),
            "status": valve.get("status"),
            "schedule": valve.get("schedule"),
            "farm_name": valve.get("farm_name"),
            "last_run": _iso(valve.get("last_run")),
        }
        for valve in valves
    ]
    if not compact:
        summary = "Kayitli vananiz yok."
    else:
        lines = [f"{len(compact)} vana bulundu:"]
        for valve in compact:
            lines.append(
                f"- {valve['name'] or valve['valve_id']}: "
                f"durum={valve['status'] or '-'}, plan={valve['schedule'] or '-'}"
            )
        summary = "\n".join(lines)
    return {"summary": summary, "data": {"count": len(compact), "valves": compact}}


def _list_schedules(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    query = _user_query(uid)
    if params.get("farm_id"):
        query["farm_id"] = str(params["farm_id"])
    schedules = list(
        db.irrigation_schedules.find(query).sort("created_at", -1).limit(50)
    )
    compact = [
        {
            "schedule_id": str(schedule["_id"]),
            "farm_id": schedule.get("farm_id"),
            "device_id": schedule.get("device_id"),
            "start_time": schedule.get("start_time"),
            "end_time": schedule.get("end_time"),
            "frequency": schedule.get("frequency"),
            "duration_minutes": schedule.get("duration_minutes"),
            "status": schedule.get("status"),
            "paused": bool(schedule.get("paused")),
        }
        for schedule in schedules
    ]
    if not compact:
        summary = "Kayitli sulama planiniz yok."
    else:
        lines = [f"{len(compact)} sulama plani bulundu:"]
        for schedule in compact:
            lines.append(
                f"- {schedule['schedule_id']}: {schedule['start_time']}-"
                f"{schedule['end_time']} ({schedule['frequency']}), "
                f"durum={schedule['status'] or '-'}"
                + (", duraklatildi" if schedule["paused"] else "")
            )
        summary = "\n".join(lines)
    return {
        "summary": summary,
        "data": {"count": len(compact), "schedules": compact},
    }


def _map_summary(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    farms = list(
        db.farms.find(
            _user_query(uid, latitude={"$ne": None}, longitude={"$ne": None})
        ).limit(100)
    )
    devices = list(db.devices.find(_user_query(uid)).limit(200))
    farm_coords = {str(farm["_id"]): farm for farm in farms}
    device_markers = []
    for device in devices:
        lat = device.get("latitude")
        lon = device.get("longitude")
        farm = farm_coords.get(str(device.get("farm_id")))
        if lat is None and farm:
            lat = farm.get("latitude")
            lon = farm.get("longitude")
        if lat is None or lon is None:
            continue
        device_markers.append(
            {
                "device_id": _canonical_device_id(device),
                "name": device.get("device_name"),
                "latitude": lat,
                "longitude": lon,
                "status": device.get("status"),
            }
        )
    farm_markers = [
        {
            "farm_id": str(farm["_id"]),
            "name": farm.get("name"),
            "latitude": farm.get("latitude"),
            "longitude": farm.get("longitude"),
            "city": farm.get("city"),
            "district": farm.get("district"),
        }
        for farm in farms
    ]
    summary = (
        f"Haritada {len(farm_markers)} tarla ve {len(device_markers)} cihaz "
        "konumu gosterilebilir."
    )
    return {
        "summary": summary,
        "data": {"farms": farm_markers, "devices": device_markers},
    }


def _compare_devices(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    device_a_id = str(params["device_a"])
    device_b_id = str(params["device_b"])
    if device_a_id == device_b_id:
        raise ToolError("Farkli iki cihaz secin", 400)
    device_a = _require_owned_device(_uid(user), device_a_id)
    device_b = _require_owned_device(_uid(user), device_b_id)
    hours = int(params.get("hours", 24))
    since = _now() - timedelta(hours=hours)

    def _stats(device):
        canonical = _canonical_device_id(device)
        readings = list(
            db.sensor_readings.find(
                {
                    "$or": [
                        {"metadata.device_id": canonical},
                        {"device_id": canonical},
                    ],
                    "timestamp": {"$gte": since},
                }
            ).limit(2000)
        )
        out = {
            "device_id": canonical,
            "name": device.get("device_name"),
            "count": len(readings),
        }
        for key in ("soil_moisture", "temperature", "humidity"):
            values = [r.get(key) for r in readings if r.get(key) is not None]
            out[key] = round(sum(values) / len(values), 1) if values else None
        return out

    stats_a = _stats(device_a)
    stats_b = _stats(device_b)
    summary = (
        f"Son {hours} saat karsilastirmasi: "
        f"{stats_a['name'] or stats_a['device_id']} (toprak nemi {stats_a['soil_moisture']}, "
        f"sicaklik {stats_a['temperature']}) vs "
        f"{stats_b['name'] or stats_b['device_id']} (toprak nemi {stats_b['soil_moisture']}, "
        f"sicaklik {stats_b['temperature']})."
    )
    return {
        "summary": summary,
        "data": {"hours": hours, "device_a": stats_a, "device_b": stats_b},
    }


def _get_preferences(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.users.routes import DEFAULT_USER_SETTINGS
    from app.users.routes import PREFERENCES_KEYS

    merged = dict(DEFAULT_USER_SETTINGS)
    if isinstance(user.get("settings"), dict):
        merged.update(
            {key: value for key, value in user["settings"].items() if key in merged}
        )
    prefs = {key: merged.get(key) for key in sorted(PREFERENCES_KEYS)}
    summary = "Bildirim tercihleriniz: " + ", ".join(
        f"{key}={'acik' if value else 'kapali'}" for key, value in prefs.items()
    )
    return {"summary": summary, "data": {"preferences": prefs}}


def _get_thresholds(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.services.notifications import THRESHOLD_LIMITS
    from app.services.notifications import _user_thresholds

    thresholds = _user_thresholds(_uid(user))
    summary = "Uyari esikleriniz: " + ", ".join(
        f"{key}={thresholds.get(key, THRESHOLD_LIMITS[key])}"
        for key in sorted(THRESHOLD_LIMITS)
    )
    return {
        "summary": summary,
        "data": {"thresholds": thresholds, "limits": THRESHOLD_LIMITS},
    }


def _alert_summary(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    uid = _uid(user)
    days = int(params.get("days", 7))
    since = _now() - timedelta(days=days)
    notifications = list(
        db.notifications.find(_user_query(uid, created_at={"$gte": since})).limit(2000)
    )
    devices = list(db.devices.find(_user_query(uid)))
    names: dict[str, str] = {}
    for device in devices:
        name = device.get("device_name") or "Cihaz"
        names[_canonical_device_id(device)] = name
        if device.get("device_id"):
            names[str(device["device_id"])] = name

    by_device: dict[str, dict[str, Any]] = {}
    unread = 0
    for item in notifications:
        if not item.get("read"):
            unread += 1
        key = str(item.get("device_id") or "genel")
        bucket = by_device.setdefault(
            key, {"device_id": key, "device_name": names.get(key, "Genel"), "count": 0}
        )
        bucket["count"] += 1

    ranked = sorted(by_device.values(), key=lambda item: item["count"], reverse=True)
    if not notifications:
        summary = f"Son {days} gunde uyari/bildirim kaydi yok."
    else:
        top = ranked[0]
        summary = (
            f"Son {days} gunde {len(notifications)} uyari/bildirim var "
            f"({unread} okunmamis). En cok uyari veren: "
            f"{top['device_name']} ({top['count']} uyari)."
        )
    return {
        "summary": summary,
        "data": {
            "days": days,
            "total": len(notifications),
            "unread": unread,
            "by_device": ranked[:10],
        },
    }


# key: (etiket, yol, aciklama, mod)
#   READ       -> asistan kullanicinin kendi verisini okuyabilir
#   CONFIRM    -> asistan yalnizca acik onayla veri degistirebilir
#   HELP_ONLY  -> sayfa/akis anlatilir; asistan islemi kendisi yapmaz
_HELP_PAGES = {
    "dashboard": ("Panel", "/dashboard", "Genel durum ve ozetler.", "READ"),
    "cihazlar": (
        "Cihazlar",
        "/cihazlar",
        "Cihaz listesi, durum ve sensor okumalari.",
        "READ",
    ),
    "sensiler": (
        "Sensorler",
        "/cihazlar",
        "Cihaz bazli olcumler ve istatistikler.",
        "READ",
    ),
    "tarlalar": (
        "Tarlalar",
        "/dashboard",
        "Paneldeki tarla ozeti ve isimlendirme.",
        "READ",
    ),
    "parseller": (
        "Parseller",
        "/dashboard",
        "Parsel ozeti; detaylar asistan sorgulariyla.",
        "READ",
    ),
    "ekim": ("Ekim Plani", "/ekim-plani", "Ekim kayitlari ve planlama.", "CONFIRM"),
    "sulama": ("Sulama", "/sulama", "Sulama kararlari, vanalar ve planlar.", "CONFIRM"),
    "bildirimler": (
        "Bildirimler",
        "/dashboard",
        "Uyarilar panelde listelenir; okundu isaretleme onay ister.",
        "CONFIRM",
    ),
    "harita": ("Harita", "/harita", "Tarla ve cihaz konumlari.", "READ"),
    "karsilastirma": (
        "Karsilastirma",
        "/karsilastirma",
        "Iki cihazin olcumlerini karsilastirma.",
        "READ",
    ),
    "ayarlar": (
        "Ayarlar",
        "/ayarlar",
        "Bildirim tercihleri ve uyari esikleri.",
        "READ",
    ),
    "toprak": (
        "Toprak Analizi",
        "/toprak-analizi",
        "Toprak analiz sonuclari.",
        "HELP_ONLY",
    ),
    "gubre": (
        "Gubre Onerisi",
        "/guubre-oneri",
        "Urun bazli gubre onerileri.",
        "HELP_ONLY",
    ),
    "hasat": (
        "Hasat Tahmini",
        "/hasat-tahmini",
        "Hasat tarihi ve verim tahminleri.",
        "HELP_ONLY",
    ),
    "donusum": (
        "Tarla Dongusu",
        "/tarla-dongusu",
        "Urun rotasyonu planlamasi.",
        "HELP_ONLY",
    ),
    "raporlar": (
        "Raporlar",
        "/ayarlar",
        "Rapor ve Excel disa aktarma; asistan dosya indirmez.",
        "HELP_ONLY",
    ),
    "asistan": ("AI Chatbot", "/aichatbot", "Bu asistan sayfasi.", "HELP_ONLY"),
}

# HELP_ONLY sayfalar icin amac/eylem/girdi/API ayrintilari. Bu sayfalar
# asistan tarafindan calistirilmaz; yalnizca dogru sayfaya yonlendirilir.
_HELP_DETAILS = {
    "toprak": {
        "purpose": "Parsel bazli toprak testi kaydi ve PH/besin analizi.",
        "actions": [
            "Yeni toprak testi kaydet ve analiz et",
            "Kayitli testleri listele ve detayini gor",
            "Parsel analiz ozetini gor",
        ],
        "required_inputs": (
            "field_id, ph, nitrogen, phosphorus, potassium, "
            "organic_matter, salinity, test_date"
        ),
        "permission": "Giris yapmis kullanici (yalnizca kendi parseli).",
        "api": [
            "/api/soil/tests",
            "/api/soil/analysis/<field_id>",
            "/api/soil/summary",
        ],
    },
    "gubre": {
        "purpose": "Urun ve toprak degerlerine gore gubre miktari onerisi.",
        "actions": [
            "Urun secip gubre onerisi al",
            "Desteklenen urun listesini gor",
        ],
        "required_inputs": "crop_type, soil_n, soil_p, soil_k, ph, field_size_da",
        "permission": "Giris yapmis kullanici.",
        "api": ["/api/fertilizer/recommend", "/api/fertilizer/crops"],
    },
    "hasat": {
        "purpose": "Ekim tarihi ve hava kosuluna gore hasat tarihi tahmini.",
        "actions": [
            "Hasat tarihi tahmini al",
            "Urun asamalarini gor",
        ],
        "required_inputs": "crop_type, planting_date, weather_condition, field_id",
        "permission": "Giris yapmis kullanici.",
        "api": [
            "/api/harvest/predict",
            "/api/harvest/crops",
            "/api/harvest/stages/<crop_type>",
        ],
    },
    "donusum": {
        "purpose": "Parsel gecmisine gore urun rotasyonu onerisi.",
        "actions": [
            "Rotasyon onerisi al",
            "Parsel urun gecmisini listele ve yeni urun ekle",
        ],
        "required_inputs": "field_id, current_crop, gecmis urunler",
        "permission": "Giris yapmis kullanici (yalnizca kendi parseli).",
        "api": ["/api/crop-rotation/suggest", "/api/crop-rotation/history/<field_id>"],
    },
    "raporlar": {
        "purpose": "Haftalik/aylik rapor ve Excel disa aktarma.",
        "actions": [
            "Ayarlar sayfasindaki Raporlar bolumunden indir",
            "Haftalik/aylik PDF veya Excel ciktisi al",
        ],
        "required_inputs": "farm_id (tarla ozeti icin), days (Excel icin), format",
        "permission": "Giris yapmis kullanici; indirme yalnizca kendi verisini kapsar.",
        "api": [
            "/api/reports/weekly",
            "/api/reports/monthly",
            "/api/reports/farm-summary",
            "/api/reports/crop-yield",
            "/api/excel/all",
            "/api/export/data",
        ],
    },
}

_CAPABILITIES = {
    "READ": (
        "Kendi tarla/parsel/ekim kayitlarinizi, cihaz durumunuzu ve sensor "
        "okumalarinizi, sulama kararlarini, vanalari/planlari, bildirimlerinizi, "
        "harita ozetini, iki cihaz karsilastirmasini, tercih ve esiklerinizi "
        "sorabilirsiniz."
    ),
    "CONFIRM": (
        "Su islemler yalnizca acik onayinizdan sonra uygulanir: cihaz durumu, "
        "ekim kaydi ekleme/guncelleme/silme, parsel ekleme/guncelleme/silme, "
        "bildirim okundu isaretleme, vana durumu ve sulama plani baslat/durdur/"
        "duraklat/devam."
    ),
    "HELP_ONLY": (
        "Toprak analizi, gubre/hasat onerileri, rapor indirme, sifre degistirme "
        "ve hesap ayarlari sayfalarindan yapilir; asistan bu islemleri calistirmaz."
    ),
    "EXCLUDED": (
        "Asistan rol degistirme, baska kullanici yonetimi, parola/token/secret "
        "goruntuleme veya degistirme, hesap silme, admin islemleri, serbest "
        "API/MongoDB sorgusu, dosya/kabuk/SQL/Python calistirma yapamaz."
    ),
}


def _system_help(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    topic = _fold(params.get("topic"))
    pages = []

    def _page(key: str, value: tuple[str, str, str, str]) -> dict[str, Any]:
        label, path, description, mode = value
        page: dict[str, Any] = {
            "key": key,
            "label": label,
            "path": path,
            "description": description,
            "mode": mode,
        }
        page.update(_HELP_DETAILS.get(key, {}))
        return page

    for key, value in _HELP_PAGES.items():
        haystack = _fold(f"{key} {value[0]} {value[2]}")
        if topic and topic not in haystack:
            continue
        pages.append(_page(key, value))

    if not pages:
        pages = [_page(key, value) for key, value in _HELP_PAGES.items()]

    summary_lines = []
    for page in pages:
        summary_lines.append(
            f"- {page['label']}: {page['path']} [{page['mode']}] - "
            f"{page['description']}"
        )
        if page.get("actions"):
            summary_lines.append("  Yapabilecekleriniz: " + "; ".join(page["actions"]))
            summary_lines.append("  Gerekli girdiler: " + page["required_inputs"])
            summary_lines.append("  Yetki: " + page["permission"])
            summary_lines.append("  Ilgili API: " + ", ".join(page["api"]))
    summary = "Kullanabileceginiz sayfalar:\n" + "\n".join(summary_lines)
    if not topic:
        summary += "\n\nOzet:\n" + "\n".join(
            f"- {mode}: {text}" for mode, text in _CAPABILITIES.items()
        )
        summary += (
            "\n\nOrnek sorular: 'bugun tarlalarinin durumu nasil', "
            "'son bir haftada en cok hangi cihaz uyari verdi', "
            "'misir kayitlarimi listele', 'okunmamis bildirimlerim', "
            "'sulama sayfasinda ne yapabilirim', 'cihazi bakima al' (onay ister)."
        )
    return {
        "summary": summary,
        "data": {"pages": pages, "capabilities": _CAPABILITIES},
    }


def _admin_platform_stats(
    user: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    stats = {
        "users": db.users.count_documents({}),
        "farms": db.farms.count_documents({}),
        "fields": db.fields.count_documents({}),
        "devices": db.devices.count_documents({}),
        "crops": db.crops.count_documents({}),
        "notifications": db.notifications.count_documents({}),
    }
    summary = (
        "Platform ozeti: "
        f"{stats['users']} kullanici, {stats['farms']} tarla, "
        f"{stats['fields']} parsel, {stats['devices']} cihaz, "
        f"{stats['crops']} ekim kaydi, {stats['notifications']} bildirim."
    )
    return {"summary": summary, "data": stats}


# ── Arac uygulamalari (mutating, onay gerekli) ────────────────────────


def _short_ref(value: Any) -> str:
    """Onay kartinda kullanilacak kisaltilmis kimlik."""
    text = str(value or "")
    return text[-6:] if len(text) > 6 else text


def _farm_name_for(user_id: str, farm_id: Any) -> str | None:
    """Sahiplik dogrulanmis tarlanin adini verir; yoksa None."""
    if not farm_id:
        return None
    farm = _owned_doc(db.farms, str(farm_id), user_id)
    return farm.get("name") if farm else None


def _display_name(doc: dict[str, Any], keys: tuple[str, ...], fallback: str) -> str:
    for key in keys:
        value = _clean_text(doc.get(key))
        if value:
            return value
    return fallback


def _notification_label(notification: dict[str, Any]) -> str:
    text = _display_name(
        notification,
        ("title", "subject", "message", "body"),
        "bildirim",
    )
    return text.splitlines()[0][:60]


def _schedule_label(schedule: dict[str, Any]) -> str:
    name = _display_name(schedule, ("name", "description"), "")
    if name:
        return name
    start = _clean_text(schedule.get("start_time")) or "-"
    end = _clean_text(schedule.get("end_time")) or "-"
    frequency = _clean_text(schedule.get("frequency"))
    label = f"{start}-{end}"
    if frequency:
        label += f" ({frequency})"
    return label


def _preview_set_device_status(user: dict[str, Any], params: dict[str, Any]) -> str:
    device = _require_owned_device(_uid(user), params["device_id"])
    canonical_id = _canonical_device_id(device)
    name = _display_name(device, ("device_name", "name"), canonical_id)
    return (
        f"'{name}' cihazinin durumunu '{params['status']}' olarak degistirmek "
        f"uzereyim (Cihaz ID: ...{_short_ref(canonical_id)})."
    )


def _set_device_status(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    from app.devices.service import DeviceService

    device = _require_owned_device(_uid(user), params["device_id"])
    canonical_id = _canonical_device_id(device)
    result, status = DeviceService().update_device_status(
        canonical_id, {"status": params["status"]}, _uid(user)
    )
    if status != 200:
        raise ToolError(result.get("error", "Cihaz durumu guncellenemedi"), status)
    name = device.get("device_name") or canonical_id
    return {
        "summary": f"{name} cihazinin durumu '{params['status']}' olarak guncellendi.",
        "data": {"device_id": canonical_id, "status": params["status"]},
    }


def _preview_create_crop(user: dict[str, Any], params: dict[str, Any]) -> str:
    target = f"'{params.get('crop_name')}' urunu"
    if params.get("farm_id"):
        farm = _require_owned_farm(_uid(user), str(params["farm_id"]))
        target += f" ('{_display_name(farm, ('name',), 'isimsiz tarla')}' tarlasinda)"
    return (
        f"{target} icin yeni bir ekim kaydi "
        f"(durum: {params.get('status', 'Planlandi')}) olusturulacak."
    )


def _create_crop(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    crop_name = _clean_text(params.get("crop_name"))
    if not crop_name:
        raise ToolError("crop_name zorunludur", 400)

    farm_id = params.get("farm_id")
    farm_name = None
    if farm_id:
        farm_id = str(farm_id)
        quoted = {"$in": _user_id_values(_uid(user))}
        try:
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            farm_oid = None
        farm = db.farms.find_one(
            {"_id": farm_oid, "user_id": quoted}
            if farm_oid
            else {"_id": farm_id, "user_id": quoted}
        )
        if not farm:
            raise ToolError("Tarla bulunamadi veya size ait degil", 404)
        farm_name = farm.get("name")

    doc = {
        "user_id": _uid(user),
        "farm_id": farm_id,
        "farm_name": farm_name,
        "crop_name": crop_name,
        "plant_date": _clean_text(params.get("plant_date")) or None,
        "harvest_date": _clean_text(params.get("harvest_date")) or None,
        "status": _clean_text(params.get("status"), "Planlandi"),
        "created_at": _now(),
    }
    result = db.crops.insert_one(doc)
    return {
        "summary": f"'{crop_name}' icin ekim kaydi olusturuldu.",
        "data": {"crop_id": str(result.inserted_id), "crop_name": crop_name},
    }


def _preview_update_crop(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    crop = _require_owned_crop(uid, params["crop_id"])
    name = _display_name(crop, ("crop_name",), "isimsiz ekim")
    farm_name = _clean_text(crop.get("farm_name")) or _farm_name_for(
        uid, crop.get("farm_id")
    )
    if params.get("farm_id"):
        farm = _require_owned_farm(uid, str(params["farm_id"]))
        farm_name = _display_name(farm, ("name",), "isimsiz tarla")
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    fields = ", ".join(sorted(key for key in params if key != "crop_id"))
    return (
        f"Ekim kaydi '{name}'{farm_part} guncellenecek. "
        f"Degisecek alanlar: {fields}. Bu islem kaydi degistirecek."
    )


def _update_crop(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    crop = _require_owned_crop(_uid(user), params["crop_id"])
    updates: dict[str, Any] = {}
    for key in ("crop_name", "plant_date", "harvest_date", "status"):
        if key in params:
            updates[key] = _clean_text(params.get(key)) or None
    if "farm_id" in params:
        farm_id = _clean_text(params.get("farm_id"))
        if farm_id:
            farm = _require_owned_farm(_uid(user), farm_id)
            updates["farm_id"] = str(farm["_id"])
            updates["farm_name"] = farm.get("name")
        else:
            updates["farm_id"] = None
            updates["farm_name"] = None
    if not updates:
        raise ToolError("Guncellenecek alan belirtilmedi", 400)
    if updates.get("crop_name") == "":
        raise ToolError("crop_name bos olamaz", 400)

    db.crops.update_one({"_id": crop["_id"]}, {"$set": updates})
    name = _display_name(crop, ("crop_name",), "isimsiz ekim")
    farm_name = updates.get("farm_name") or _clean_text(crop.get("farm_name"))
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    return {
        "summary": f"Ekim kaydi '{name}'{farm_part} guncellendi.",
        "data": {"crop_id": str(crop["_id"]), "updated": sorted(updates)},
    }


def _preview_delete_crop(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    crop = _require_owned_crop(uid, params["crop_id"])
    name = _display_name(crop, ("crop_name",), "isimsiz ekim")
    farm_name = _clean_text(crop.get("farm_name")) or _farm_name_for(
        uid, crop.get("farm_id")
    )
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    return (
        f"Ekim kaydi '{name}'{farm_part} kalici olarak silinecek. "
        "Bu islem geri alinamaz."
    )


def _delete_crop(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    crop = _require_owned_crop(_uid(user), params["crop_id"])
    name = _display_name(crop, ("crop_name",), "isimsiz ekim")
    result = db.crops.delete_one({"_id": crop["_id"]})
    if result.deleted_count != 1:
        raise ToolError("Ekim kaydi silinemedi", 503)
    return {
        "summary": f"Ekim kaydi '{name}' silindi.",
        "data": {"crop_id": str(crop["_id"]), "deleted": True},
    }


def _preview_create_field(user: dict[str, Any], params: dict[str, Any]) -> str:
    farm = _require_owned_farm(_uid(user), params["farm_id"])
    farm_name = _display_name(farm, ("name",), "isimsiz tarla")
    return (
        f"'{params.get('name')}' adinda yeni parsel "
        f"('{farm_name}' tarlasinda) olusturulacak."
    )


def _create_field(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    farm = _require_owned_farm(_uid(user), params["farm_id"])
    name = _clean_text(params.get("name"))
    if not name:
        raise ToolError("name zorunludur", 400)
    doc = {
        "user_id": _uid(user),
        "farm_id": str(farm["_id"]),
        "farm_name": farm.get("name"),
        "name": name,
        "area_hectare": params.get("area_hectare"),
        "crop_name": _clean_text(params.get("crop_name")),
        "latitude": params.get("latitude"),
        "longitude": params.get("longitude"),
        "notes": _clean_text(params.get("notes")),
        "created_at": _now(),
    }
    result = db.fields.insert_one(doc)
    return {
        "summary": f"'{name}' parseli olusturuldu.",
        "data": {"field_id": str(result.inserted_id), "name": name},
    }


def _preview_update_field(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    field = _owned_doc(db.fields, params["field_id"], uid)
    if not field:
        raise ToolError("Parsel bulunamadi veya size ait degil", 404)
    name = _display_name(field, ("name",), "isimsiz parsel")
    farm_name = _clean_text(field.get("farm_name")) or _farm_name_for(
        uid, field.get("farm_id")
    )
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    fields = ", ".join(sorted(key for key in params if key != "field_id"))
    return f"Parsel '{name}'{farm_part} guncellenecek. " f"Degisecek alanlar: {fields}."


def _update_field(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    field = _owned_doc(db.fields, params["field_id"], _uid(user))
    if not field:
        raise ToolError("Parsel bulunamadi veya size ait degil", 404)
    updates: dict[str, Any] = {}
    for key in ("name", "crop_name", "notes"):
        if key in params:
            updates[key] = _clean_text(params.get(key))
    for key in ("area_hectare", "latitude", "longitude"):
        if key in params:
            updates[key] = params.get(key)
    if not updates:
        raise ToolError("Guncellenecek alan belirtilmedi", 400)
    if "name" in updates and not updates["name"]:
        raise ToolError("name bos olamaz", 400)
    db.fields.update_one({"_id": field["_id"]}, {"$set": updates})
    name = _display_name(field, ("name",), "isimsiz parsel")
    return {
        "summary": f"Parsel '{name}' guncellendi.",
        "data": {"field_id": str(field["_id"]), "updated": sorted(updates)},
    }


def _preview_delete_field(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    field = _owned_doc(db.fields, params["field_id"], uid)
    if not field:
        raise ToolError("Parsel bulunamadi veya size ait degil", 404)
    name = _display_name(field, ("name",), "isimsiz parsel")
    farm_name = _clean_text(field.get("farm_name")) or _farm_name_for(
        uid, field.get("farm_id")
    )
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    return (
        f"Parsel '{name}'{farm_part} kalici olarak silinecek. "
        "Bu islem geri alinamaz."
    )


def _delete_field(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    field = _owned_doc(db.fields, params["field_id"], _uid(user))
    if not field:
        raise ToolError("Parsel bulunamadi veya size ait degil", 404)
    name = _display_name(field, ("name",), "isimsiz parsel")
    result = db.fields.delete_one({"_id": field["_id"]})
    if result.deleted_count != 1:
        raise ToolError("Parsel silinemedi", 503)
    return {
        "summary": f"Parsel '{name}' silindi.",
        "data": {"field_id": str(field["_id"]), "deleted": True},
    }


def _preview_mark_notification_read(
    user: dict[str, Any], params: dict[str, Any]
) -> str:
    notification = _owned_doc(db.notifications, params["notification_id"], _uid(user))
    if not notification:
        raise ToolError("Bildirim bulunamadi veya size ait degil", 404)
    state = "okundu" if params.get("read", True) else "okunmadi"
    label = _notification_label(notification)
    return f"'{label}' bildirimi {state} olarak isaretlenecek."


def _mark_notification_read(
    user: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    notification = _owned_doc(db.notifications, params["notification_id"], _uid(user))
    if not notification:
        raise ToolError("Bildirim bulunamadi veya size ait degil", 404)
    read = bool(params.get("read", True))
    db.notifications.update_one({"_id": notification["_id"]}, {"$set": {"read": read}})
    label = _notification_label(notification)
    return {
        "summary": (
            f"'{label}' bildirimi okundu olarak isaretlendi."
            if read
            else f"'{label}' bildirimi okunmadi olarak isaretlendi."
        ),
        "data": {"notification_id": str(notification["_id"]), "read": read},
    }


def _preview_mark_all_notifications_read(
    user: dict[str, Any], params: dict[str, Any]
) -> str:
    count = db.notifications.count_documents(_user_query(_uid(user), read=False))
    if count == 0:
        return "Okunmamis bildiriminiz yok; onaylarsaniz degisiklik olmayacak."
    return f"{count} okunmamis bildirim okundu olarak isaretlenecek."


def _mark_all_notifications_read(
    user: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    result = db.notifications.update_many(
        _user_query(_uid(user), read=False), {"$set": {"read": True}}
    )
    return {
        "summary": f"{result.modified_count} bildirim okundu olarak isaretlendi.",
        "data": {"modified": result.modified_count},
    }


def _preview_set_valve_status(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    valve = _require_owned_valve(uid, params["valve_id"])
    name = _display_name(valve, ("name",), "isimsiz vana")
    details = []
    device_name = _clean_text(valve.get("device_name") or valve.get("device_id"))
    if device_name:
        details.append(f"cihaz: '{device_name}'")
    farm_name = _clean_text(valve.get("farm_name")) or _farm_name_for(
        uid, valve.get("farm_id")
    )
    if farm_name:
        details.append(f"tarla: '{farm_name}'")
    detail_part = f" ({', '.join(details)})" if details else ""
    return (
        f"'{name}' vanasinin durumu '{params.get('status')}' "
        f"olarak degistirilecek.{detail_part}"
    )


def _set_valve_status(user: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    valve = _require_owned_valve(_uid(user), params["valve_id"])
    status = _clean_text(params.get("status")).casefold()
    status = {"acik": "açık", "kapali": "kapalı"}.get(status, status)
    if status not in ("açık", "kapalı", "bekliyor"):
        raise ToolError("Gecersiz vana durumu", 400)
    updates: dict[str, Any] = {"status": status}
    if status == "açık":
        updates["last_run"] = _now()
    db.irrigation.update_one({"_id": valve["_id"]}, {"$set": updates})
    if status in ("açık", "kapalı"):
        from app.services.notifications import record_irrigation_event

        valve.update(updates)
        record_irrigation_event(_uid(user), valve, status)
    return {
        "summary": f"Vana '{valve.get('name') or params['valve_id']}' durumu '{status}' yapildi.",
        "data": {"valve_id": str(valve["_id"]), "status": status},
    }


_SCHEDULE_ACTIONS = {
    "start": "baslatildi",
    "stop": "durduruldu",
    "pause": "duraklatildi",
    "resume": "devam ettirildi",
}


_SCHEDULE_PREVIEW_ACTIONS = {
    "start": "baslatilacak",
    "stop": "durdurulacak",
    "pause": "duraklatilacak",
    "resume": "devam ettirilecek",
}


def _preview_set_schedule_status(user: dict[str, Any], params: dict[str, Any]) -> str:
    uid = _uid(user)
    schedule = _require_owned_schedule(uid, params["schedule_id"])
    label = _schedule_label(schedule)
    farm_name = _clean_text(schedule.get("farm_name")) or _farm_name_for(
        uid, schedule.get("farm_id")
    )
    farm_part = f" ('{farm_name}' tarlasinda)" if farm_name else ""
    action_key = str(params.get("action"))
    action = _SCHEDULE_PREVIEW_ACTIONS.get(action_key, action_key)
    return f"Sulama plani '{label}'{farm_part} {action}."


def _set_schedule_status(
    user: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    from app.irrigation.service import IrrigationService

    schedule = _require_owned_schedule(_uid(user), params["schedule_id"])
    action = params["action"]
    service = IrrigationService()
    methods = {
        "start": service.start_farm_schedule,
        "stop": service.stop_farm_schedule,
        "pause": service.pause_farm_schedule,
        "resume": service.resume_farm_schedule,
    }
    payload, status = methods[action](
        str(schedule.get("farm_id")), str(schedule["_id"]), _uid(user)
    )
    if status != 200:
        raise ToolError(payload.get("error", "Sulama plani guncellenemedi"), status)
    return {
        "summary": (
            f"Sulama plani '{_schedule_label(schedule)}' "
            f"{_SCHEDULE_ACTIONS.get(action, action)}."
        ),
        "data": {
            "schedule_id": str(schedule["_id"]),
            "status": payload.get("status"),
            "paused": payload.get("paused"),
        },
    }


# ── Kayit defteri ─────────────────────────────────────────────────────

_STRING_ID = {"type": "string", "minLength": 1, "maxLength": 64}
_DEVICE_STATUS_ENUM = ["active", "inactive", "offline", "maintenance", "online"]

_SEARCH_PARAM = {"type": "string", "maxLength": 80}
_HOURS_PARAM = {"type": "integer", "minimum": 1, "maximum": 720}
_DAYS_PARAM = {"type": "integer", "minimum": 1, "maximum": 30}
_OPTIONAL_FLOAT = {"type": "number", "minimum": -90, "maximum": 100000}

TOOLS: dict[str, Tool] = {
    # ── READ ─────────────────────────────────────────────────────────
    "dashboard_summary": Tool(
        name="dashboard_summary",
        description="Kullanicinin genel durum ozetini verir (tarla, parsel, ekim, cihaz, vana, bildirim).",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_dashboard_summary,
    ),
    "device_status": Tool(
        name="device_status",
        description="Kullanicinin cihazlarini ve durumlarini listeler.",
        parameters={
            "type": "object",
            "properties": {"device_id": _STRING_ID},
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_devices,
    ),
    "device_stats": Tool(
        name="device_stats",
        description="Bir cihazin belirtilen saat araligindaki ortalama/min/max sensor istatistiklerini verir.",
        parameters={
            "type": "object",
            "properties": {"device_id": _STRING_ID, "hours": _HOURS_PARAM},
            "required": ["device_id"],
            "additionalProperties": False,
        },
        handler=_device_stats,
    ),
    "device_readings": Tool(
        name="device_readings",
        description="Bir cihazin son sensor okumalarini zaman damgasiyla listeler.",
        parameters={
            "type": "object",
            "properties": {
                "device_id": _STRING_ID,
                "hours": _HOURS_PARAM,
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
            "required": ["device_id"],
            "additionalProperties": False,
        },
        handler=_device_readings,
    ),
    "irrigation_latest": Tool(
        name="irrigation_latest",
        description="Kullanicinin parseli icin son sulama kararini verir.",
        parameters={
            "type": "object",
            "properties": {"field_id": _STRING_ID},
            "required": [],
            "additionalProperties": False,
        },
        handler=_irrigation_latest,
    ),
    "irrigation_history": Tool(
        name="irrigation_history",
        description="Kullanicinin parseli icin sulama karar gecmisini verir.",
        parameters={
            "type": "object",
            "properties": {"field_id": _STRING_ID, "days": _DAYS_PARAM},
            "required": [],
            "additionalProperties": False,
        },
        handler=_irrigation_history,
    ),
    "list_fields": Tool(
        name="list_fields",
        description="Kullanicinin parsel kayitlarini listeler ve Turkce duyarli arar.",
        parameters={
            "type": "object",
            "properties": {"search": _SEARCH_PARAM, "farm_id": _STRING_ID},
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_fields,
    ),
    "field_detail": Tool(
        name="field_detail",
        description="Tek bir parselin detayini, cihaz sayisini ve son sulama kararini verir.",
        parameters={
            "type": "object",
            "properties": {"field_id": _STRING_ID},
            "required": ["field_id"],
            "additionalProperties": False,
        },
        handler=_field_detail,
    ),
    "list_crops": Tool(
        name="list_crops",
        description="Kullanicinin ekim/urun kayitlarini listeler ve Turkce duyarli arar.",
        parameters={
            "type": "object",
            "properties": {
                "search": _SEARCH_PARAM,
                "farm_id": _STRING_ID,
                "status": {"type": "string", "maxLength": 32},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_crops,
    ),
    "crop_detail": Tool(
        name="crop_detail",
        description="Tek bir ekim kaydinin detayini verir.",
        parameters={
            "type": "object",
            "properties": {"crop_id": _STRING_ID},
            "required": ["crop_id"],
            "additionalProperties": False,
        },
        handler=_crop_detail,
    ),
    "list_farms": Tool(
        name="list_farms",
        description="Kullanicinin tarlalarini parsel ve cihaz sayilariyla listeler.",
        parameters={
            "type": "object",
            "properties": {"search": _SEARCH_PARAM},
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_farms,
    ),
    "list_valves": Tool(
        name="list_valves",
        description="Kullanicinin sulama vanalarini ve durumlarini listeler.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_valves,
    ),
    "list_schedules": Tool(
        name="list_schedules",
        description="Kullanicinin sulama planlarini listeler.",
        parameters={
            "type": "object",
            "properties": {"farm_id": _STRING_ID},
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_schedules,
    ),
    "list_notifications": Tool(
        name="list_notifications",
        description="Kullanicinin bildirimlerini ve uyarilarini listeler.",
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                "unread_only": {"type": "boolean"},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=_list_notifications,
    ),
    "alert_summary": Tool(
        name="alert_summary",
        description="Belirtilen gun sayisinda uyarilari cihaz bazinda ozetler.",
        parameters={
            "type": "object",
            "properties": {"days": _DAYS_PARAM},
            "required": [],
            "additionalProperties": False,
        },
        handler=_alert_summary,
    ),
    "map_summary": Tool(
        name="map_summary",
        description="Haritada gosterilebilen tarla ve cihaz konumlarini ozetler.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_map_summary,
    ),
    "compare_devices": Tool(
        name="compare_devices",
        description="Iki cihazin belirtilen saat araligindaki sensor ortalamalarini karsilastirir.",
        parameters={
            "type": "object",
            "properties": {
                "device_a": _STRING_ID,
                "device_b": _STRING_ID,
                "hours": _HOURS_PARAM,
            },
            "required": ["device_a", "device_b"],
            "additionalProperties": False,
        },
        handler=_compare_devices,
    ),
    "get_preferences": Tool(
        name="get_preferences",
        description="Kullanicinin bildirim tercihlerini getirir.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_get_preferences,
    ),
    "get_thresholds": Tool(
        name="get_thresholds",
        description="Kullanicinin uyari esiklerini ve gecerli sinirlarini getirir.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_get_thresholds,
    ),
    "system_help": Tool(
        name="system_help",
        description="Sayfalari ve asistanin READ/CONFIRM/HELP_ONLY yeteneklerini aciklar.",
        parameters={
            "type": "object",
            "properties": {"topic": {"type": "string", "maxLength": 40}},
            "required": [],
            "additionalProperties": False,
        },
        handler=_system_help,
    ),
    "admin_platform_stats": Tool(
        name="admin_platform_stats",
        description="Yalnizca admin kullanicilar icin platform sayilari.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_admin_platform_stats,
        required_role="admin",
    ),
    # ── CONFIRM (mutating) ───────────────────────────────────────────
    "set_device_status": Tool(
        name="set_device_status",
        description="Kullanicinin cihaz durumunu degistirir (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "device_id": _STRING_ID,
                "status": {"type": "string", "enum": _DEVICE_STATUS_ENUM},
            },
            "required": ["device_id", "status"],
            "additionalProperties": False,
        },
        handler=_set_device_status,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_set_device_status,
    ),
    "create_crop": Tool(
        name="create_crop",
        description="Kullanici icin yeni bir ekim kaydi olusturur (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "crop_name": {"type": "string", "minLength": 1, "maxLength": 100},
                "farm_id": _STRING_ID,
                "plant_date": {"type": "string", "maxLength": 32},
                "harvest_date": {"type": "string", "maxLength": 32},
                "status": {"type": "string", "maxLength": 32},
            },
            "required": ["crop_name"],
            "additionalProperties": False,
        },
        handler=_create_crop,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_create_crop,
    ),
    "update_crop": Tool(
        name="update_crop",
        description="Bir ekim kaydini gunceller (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "crop_id": _STRING_ID,
                "crop_name": {"type": "string", "minLength": 1, "maxLength": 100},
                "farm_id": _STRING_ID,
                "plant_date": {"type": "string", "maxLength": 32},
                "harvest_date": {"type": "string", "maxLength": 32},
                "status": {"type": "string", "maxLength": 32},
            },
            "required": ["crop_id"],
            "additionalProperties": False,
        },
        handler=_update_crop,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_update_crop,
    ),
    "delete_crop": Tool(
        name="delete_crop",
        description="Bir ekim kaydini kalici olarak siler (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {"crop_id": _STRING_ID},
            "required": ["crop_id"],
            "additionalProperties": False,
        },
        handler=_delete_crop,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_delete_crop,
    ),
    "create_field": Tool(
        name="create_field",
        description="Kullanicinin tarlasina yeni parsel ekler (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "farm_id": _STRING_ID,
                "name": {"type": "string", "minLength": 1, "maxLength": 100},
                "area_hectare": {"type": "number", "minimum": 0, "maximum": 100000},
                "crop_name": {"type": "string", "maxLength": 80},
                "latitude": {"type": "number", "minimum": -90, "maximum": 90},
                "longitude": {"type": "number", "minimum": -180, "maximum": 180},
                "notes": {"type": "string", "maxLength": 500},
            },
            "required": ["farm_id", "name"],
            "additionalProperties": False,
        },
        handler=_create_field,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_create_field,
    ),
    "update_field": Tool(
        name="update_field",
        description="Bir parsel kaydini gunceller (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "field_id": _STRING_ID,
                "name": {"type": "string", "minLength": 1, "maxLength": 100},
                "area_hectare": _OPTIONAL_FLOAT,
                "crop_name": {"type": "string", "maxLength": 80},
                "latitude": {"type": "number", "minimum": -90, "maximum": 90},
                "longitude": {"type": "number", "minimum": -180, "maximum": 180},
                "notes": {"type": "string", "maxLength": 500},
            },
            "required": ["field_id"],
            "additionalProperties": False,
        },
        handler=_update_field,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_update_field,
    ),
    "delete_field": Tool(
        name="delete_field",
        description="Bir parsel kaydini kalici olarak siler (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {"field_id": _STRING_ID},
            "required": ["field_id"],
            "additionalProperties": False,
        },
        handler=_delete_field,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_delete_field,
    ),
    "mark_notification_read": Tool(
        name="mark_notification_read",
        description="Tek bir bildirimi okundu/okunmadi olarak isaretler (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "notification_id": _STRING_ID,
                "read": {"type": "boolean"},
            },
            "required": ["notification_id"],
            "additionalProperties": False,
        },
        handler=_mark_notification_read,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_mark_notification_read,
    ),
    "mark_all_notifications_read": Tool(
        name="mark_all_notifications_read",
        description="Tum okunmamis bildirimleri okundu isaretler (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=_mark_all_notifications_read,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_mark_all_notifications_read,
    ),
    "set_valve_status": Tool(
        name="set_valve_status",
        description="Bir sulama vanasinin durumunu degistirir (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "valve_id": _STRING_ID,
                "status": {
                    "type": "string",
                    "enum": ["açık", "kapalı", "bekliyor", "acik", "kapali"],
                },
            },
            "required": ["valve_id", "status"],
            "additionalProperties": False,
        },
        handler=_set_valve_status,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_set_valve_status,
    ),
    "set_schedule_status": Tool(
        name="set_schedule_status",
        description="Bir sulama planini baslatir/durdurur/duraklatir/devam ettirir (onay gerekir).",
        parameters={
            "type": "object",
            "properties": {
                "schedule_id": _STRING_ID,
                "action": {
                    "type": "string",
                    "enum": ["start", "stop", "pause", "resume"],
                },
            },
            "required": ["schedule_id", "action"],
            "additionalProperties": False,
        },
        handler=_set_schedule_status,
        mutating=True,
        requires_confirmation=True,
        preview=_preview_set_schedule_status,
    ),
}


def available_tools(user: dict[str, Any]) -> list[Tool]:
    """Kullanicinin rolune uygun araclari (LLM semasi icin) dondurur."""
    role = user.get("role", "user")
    return [
        tool
        for tool in TOOLS.values()
        if not tool.required_role or tool.required_role == role
    ]


def resolve_tool(tool_name: str, params: dict[str, Any], user: dict[str, Any]) -> Tool:
    tool = TOOLS.get(tool_name)
    if not tool:
        raise ToolError("Bilinmeyen arac", 400)
    _check_role(tool, user)
    validate_params(tool, params)
    return tool


def execute_tool(
    tool: Tool, params: dict[str, Any], user: dict[str, Any]
) -> dict[str, Any]:
    try:
        return tool.handler(user, params)
    except ToolError:
        raise
    except PyMongoError as exc:
        raise ToolError("Veritabani hatasi", 503) from exc


# ── Onay (confirmation) deposu ────────────────────────────────────────


def _confirmation_collection():
    from app.database import db_instance

    if db_instance.db is None:
        raise ToolError("Veritabani baglantisi yok", 503)
    return db_instance.db["ai_chat_confirmations"]


def create_confirmation(
    user_id: str, tool: Tool, params: dict[str, Any], summary: str
) -> str:
    # Ham token yalnizca istemciye doner; DB'de yalnizca SHA-256 ozeti kalir.
    token = secrets.token_urlsafe(32)
    now = _now()
    _confirmation_collection().insert_one(
        {
            "_id": confirmation_token_digest(token),
            "user_id": user_id,
            "tool": tool.name,
            "params": params,
            "summary": summary,
            "created_at": now,
            "expires_at": now + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
            "used": False,
        }
    )
    return token


def consume_confirmation(user_id: str, token: str) -> dict[str, Any]:
    if not isinstance(token, str) or not 10 <= len(token) <= 200:
        raise ToolError("Gecersiz onay tokeni", 400)

    collection = _confirmation_collection()
    digest = confirmation_token_digest(token)
    doc: dict[str, Any] | None = collection.find_one(
        {"_id": digest, "user_id": user_id}
    )
    if not doc:
        # Baska kullanicinin tokeni de ayni 404'u alir (varlik sizdirilmaz).
        raise ToolError("Onay istegi bulunamadi", 404)
    if doc.get("used"):
        raise ToolError("Bu onay daha once kullanildi", 400)
    if doc.get("expires_at") and doc["expires_at"] < _now():
        raise ToolError("Onay suresi doldu", 400)

    result = collection.update_one(
        {"_id": digest, "user_id": user_id, "used": False},
        {"$set": {"used": True, "used_at": _now()}},
    )
    if result.modified_count != 1:
        raise ToolError("Bu onay daha once kullanildi", 400)
    return doc
