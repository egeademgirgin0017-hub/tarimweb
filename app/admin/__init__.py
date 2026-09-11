"""Admin paneli modülü."""

from datetime import UTC, datetime, timedelta
import os
import secrets

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

from app.core.security import user_auth_required
from app.database import db
from app.iot.ota import OTAManager

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _require_admin(user_id):
    """Admin yetkisi kontrolü."""
    try:
        user = db.users.find_one({"_id": ObjectId(user_id)})
    except (InvalidId, TypeError):
        return None
    if not user or user.get("role") != "admin":
        return None
    return user


def _serialize_device(d):
    """Cihaz dokümanını JSON'a dönüştürür."""
    dt = d.get("created_at")
    last_seen = d.get("last_seen")
    auth_at = d.get("authorized_at")
    return {
        "device_id": str(d["_id"]),
        "device_name": d.get("device_name"),
        "device_token": d.get("device_token"),
        "device_unique_id": d.get("device_id"),
        "device_type": d.get("device_type"),
        "user_id": d.get("user_id"),
        "farm_id": d.get("farm_id"),
        "location": d.get("location"),
        "city": d.get("city"),
        "district": d.get("district"),
        "status": d.get("status", "offline"),
        "authorized": d.get("authorized", True),
        "registered_by": d.get("registered_by"),
        "authorized_at": (auth_at.isoformat() + "Z" if isinstance(auth_at, datetime) else None),
        "last_seen": (last_seen.isoformat() + "Z" if isinstance(last_seen, datetime) else None),
        "created_at": dt.isoformat() + "Z" if isinstance(dt, datetime) else None,
    }


def _serialize_user(u):
    """Kullanıcı dokümanını JSON'a dönüştürür."""
    return {
        "user_id": str(u["_id"]),
        "name": u.get("name"),
        "email": u.get("email"),
        "city": u.get("city"),
        "role": u.get("role", "user"),
        "created_at": (u.get("created_at").isoformat() + "Z" if isinstance(u.get("created_at"), datetime) else None),
        "last_login": (u.get("last_login").isoformat() + "Z" if isinstance(u.get("last_login"), datetime) else None),
    }


@admin_bp.route("/users", methods=["GET"])
@user_auth_required
def list_users():
    """Tüm kullanıcıları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    skip = (page - 1) * per_page

    total = db.users.count_documents({})
    users = list(db.users.find().skip(skip).limit(per_page).sort("created_at", -1))

    results = [_serialize_user(u) for u in users]

    return (
        jsonify(
            {
                "count": len(results),
                "total": total,
                "page": page,
                "per_page": per_page,
                "users": results,
            }
        ),
        200,
    )


@admin_bp.route("/users/<user_id>/role", methods=["PATCH"])
@user_auth_required
def update_user_role(user_id):
    """Kullanıcı rolünü güncelle (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    role = data.get("role")

    if role not in ("user", "admin", "viewer"):
        return jsonify({"error": "Gecersiz rol. user, admin veya viewer olmali"}), 400

    result = db.users.update_one({"_id": oid}, {"$set": {"role": role}})
    if result.matched_count == 0:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    return (
        jsonify({"message": "Rol güncellendi", "user_id": user_id, "role": role}),
        200,
    )


@admin_bp.route("/users/<user_id>", methods=["DELETE"])
@user_auth_required
def delete_user(user_id):
    """Kullanıcı sil (admin) - ilişkili verilerle birlikte."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    # Admin kendini silemez
    if str(oid) == request.user_id:
        return jsonify({"error": "Kendi hesabınızı silemezsiniz"}), 400

    # İlişkili verileri sil
    db.devices.delete_many({"user_id": user_id})
    db.farms.delete_many({"user_id": user_id})
    db.fields.delete_many({"user_id": user_id})
    db.crops.delete_many({"user_id": user_id})
    db.irrigation.delete_many({"user_id": user_id})
    db.notifications.delete_many({"user_id": user_id})
    db.sensor_readings.delete_many({"metadata.user_id": user_id})

    # Kullanıcıyı sil
    result = db.users.delete_one({"_id": oid})
    if result.deleted_count == 0:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    return jsonify({"message": "Kullanıcı ve ilişkili veriler silindi"}), 200


@admin_bp.route("/overview", methods=["GET"])
@user_auth_required
def admin_overview():
    """Kullanici bazli tarla ve cihaz takibi (admin).

    Optimizasyon: kullanıcı başına ayrı sorgu (N+1) yerine tüm tarlalar ve
    cihazlar tek seferde çekilip Python tarafında kullanıcı bazlı gruplanır.
    """
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    users = list(db.users.find({}, {"name": 1, "email": 1, "city": 1, "role": 1}))

    # Toplu çekim: 2 sorgu (kullanıcı sayısından bağımsız)
    farms_by_user = {}
    for f in db.farms.find({}):
        farms_by_user.setdefault(f.get("user_id"), []).append(f)

    devices_by_user = {}
    for d in db.devices.find({}):
        devices_by_user.setdefault(d.get("user_id"), []).append(d)

    overview = []
    for u in users:
        uid = str(u["_id"])
        farms = farms_by_user.get(uid, [])
        devices = devices_by_user.get(uid, [])

        farm_list = []
        farm_name_by_id = {}
        for f in farms:
            fid = str(f["_id"])
            farm_name_by_id[fid] = f.get("name")
            farm_list.append(
                {
                    "name": f.get("name"),
                    "city": f.get("city"),
                    "district": f.get("district"),
                    "latitude": f.get("latitude"),
                    "longitude": f.get("longitude"),
                }
            )

        device_list = []
        online = 0
        for d in devices:
            if d.get("status") == "online":
                online += 1
            device_list.append(
                {
                    "name": d.get("device_name"),
                    "status": d.get("status"),
                    "location": d.get("location"),
                    "farm": (farm_name_by_id.get(str(d.get("farm_id"))) if d.get("farm_id") else None),
                    "last_seen": (
                        d.get("last_seen").isoformat() + "Z" if isinstance(d.get("last_seen"), datetime) else None
                    ),
                }
            )

        overview.append(
            {
                "user_id": uid,
                "name": u.get("name"),
                "email": u.get("email"),
                "city": u.get("city"),
                "role": u.get("role", "user"),
                "farm_count": len(farm_list),
                "device_count": len(device_list),
                "online_devices": online,
                "farms": farm_list,
                "devices": device_list,
            }
        )

    return (
        jsonify(
            {
                "count": len(overview),
                "users": overview,
            }
        ),
        200,
    )


@admin_bp.route("/stats", methods=["GET"])
@user_auth_required
def admin_stats():
    """Platform istatistikleri (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    stats = {
        "total_users": db.users.count_documents({}),
        "total_farms": db.farms.count_documents({}),
        "total_devices": db.devices.count_documents({}),
        "total_readings": db.sensor_readings.count_documents({}),
        "total_crops": db.crops.count_documents({}),
        "total_valves": db.irrigation.count_documents({}),
        "total_notifications": db.notifications.count_documents({}),
        "online_devices": db.devices.count_documents({"status": "online"}),
    }

    return jsonify(stats), 200


# ---------------------------------------------------------------------------
# Cihaz (Device) yönetimi — sadece admin erişir
# ---------------------------------------------------------------------------


@admin_bp.route("/devices", methods=["GET"])
@user_auth_required
def list_devices():
    """Tüm cihazları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    skip = (page - 1) * per_page

    total = db.devices.count_documents({})
    devices = list(db.devices.find().skip(skip).limit(per_page).sort("created_at", -1))

    results = [_serialize_device(d) for d in devices]

    return (
        jsonify(
            {
                "count": len(results),
                "total": total,
                "page": page,
                "per_page": per_page,
                "devices": results,
            }
        ),
        200,
    )


@admin_bp.route("/farms", methods=["GET"])
@user_auth_required
def list_farms_admin():
    """Tüm tarlaları listele (sadece admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    farms = list(db.farms.find({}).sort("created_at", -1))

    # Optimizasyon: farm başına ayrı kullanıcı/cihaz sorgusu (N+1) yerine
    # toplu $in sorgularıyla lookup haritaları oluştur.
    def _valid_object_ids(values):
        oids = []
        for v in values:
            try:
                oids.append(ObjectId(v))
            except (InvalidId, TypeError):
                pass
        return oids

    user_oids = _valid_object_ids({f["user_id"] for f in farms if f.get("user_id")})
    users_by_id = (
        {str(u["_id"]): u.get("name") for u in db.users.find({"_id": {"$in": user_oids}}, {"name": 1})}
        if user_oids
        else {}
    )

    device_oids = _valid_object_ids({f["device_id"] for f in farms if f.get("device_id")})
    devices_by_id = (
        {
            str(d["_id"]): d.get("device_name")
            for d in db.devices.find({"_id": {"$in": device_oids}}, {"device_name": 1})
        }
        if device_oids
        else {}
    )

    result = []
    for f in farms:
        created = f.get("created_at")
        result.append(
            {
                "_id": str(f["_id"]),
                "name": f.get("name"),
                "city": f.get("city"),
                "district": f.get("district"),
                "user_id": f.get("user_id"),
                "owner_name": users_by_id.get(f.get("user_id")),
                "device_id": f.get("device_id"),
                "device_name": devices_by_id.get(f.get("device_id")),
                "created_at": (created.isoformat() + "Z" if isinstance(created, datetime) else None),
            }
        )

    return jsonify({"count": len(result), "farms": result}), 200


@admin_bp.route("/farms", methods=["POST"])
@user_auth_required
def create_farm_admin():
    """Yeni tarla ekle (sadece admin).

    name opsiyoneldir — verilmezse kullanıcı kendi ismini verebilir.
    user_id verilirse tarla o kullanıcıya atanır; verilmezse havuzda bekler
    ve isim veren kullanıcı tarafından sahiplenilir.
    """
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    city = data.get("city")
    district = data.get("district")
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    user_id = data.get("user_id")  # opsiyonel: kullanıcı ataması
    device_id = data.get("device_id")  # opsiyonel: cihaz bağlama

    if not city:
        return jsonify({"error": "city (il) zorunludur"}), 400

    # Kullanıcı ataması doğrula
    if user_id:
        try:
            user_oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404
        if not db.users.find_one({"_id": user_oid}):
            return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    farm_doc = {
        "name": name or "İsimsiz Tarla",
        "city": city,
        "district": district,
        "latitude": latitude,
        "longitude": longitude,
        "user_id": user_id,
        "created_by": request.user_id,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    # Cihaz bağlama
    selected_device = None
    if device_id:
        try:
            dev_oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        device = db.devices.find_one({"_id": dev_oid})
        if not device:
            return jsonify({"error": "Cihaz bulunamadı"}), 404
        if device.get("farm_id"):
            return jsonify({"error": "Bu cihaz zaten bir tarlaya bağlı"}), 409
        selected_device = device
        farm_doc["device_id"] = str(dev_oid)
        farm_doc["city"] = device.get("city") or city
        farm_doc["district"] = device.get("district") or district
        farm_doc["latitude"] = device.get("latitude") or latitude
        farm_doc["longitude"] = device.get("longitude") or longitude

    result = db.farms.insert_one(farm_doc)
    farm_id_str = str(result.inserted_id)

    # Cihazı tarlaya bağla
    if selected_device is not None:
        device_updates = {"farm_id": farm_id_str}
        if user_id:
            device_updates["user_id"] = user_id
        db.devices.update_one({"_id": selected_device["_id"]}, {"$set": device_updates})

    return (
        jsonify(
            {
                "message": "Tarla eklendi",
                "farm_id": farm_id_str,
                "name": farm_doc["name"],
            }
        ),
        201,
    )


@admin_bp.route("/farms/<farm_id>", methods=["DELETE"])
@user_auth_required
def delete_farm_admin(farm_id):
    """Tarla sil (sadece admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid})
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm_id_str = str(oid)
    # Tarlaya bağlı cihazların bağlantısını kaldır
    db.devices.update_many({"farm_id": farm_id_str}, {"$unset": {"farm_id": "", "user_id": ""}})

    db.farms.delete_one({"_id": oid})
    return jsonify({"message": "Tarla silindi"}), 200


@admin_bp.route("/devices/register", methods=["POST"])
@user_auth_required
def register_device_admin():
    """Yeni bir cihaz kaydet (admin). Aynı device_id ile çakışma → 409."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    device_unique_id = data.get("device_id")
    device_name = data.get("device_name")
    device_type = data.get("device_type")
    user_id = data.get("user_id")  # opsiyonel: kullanıcı ataması
    farm_id = data.get("farm_id")  # opsiyonel: tarla ataması
    location = data.get("location")
    city = data.get("city")
    district = data.get("district")

    if not device_unique_id:
        return (
            jsonify({"error": "device_id zorunludur (ESP32 tarafından rapor edilen kimlik)"}),
            400,
        )
    if not device_name:
        return jsonify({"error": "device_name zorunludur"}), 400

    # İl/ilçe verildiyse location alanını otomatik birleştir
    if not location and (city or district):
        location = ", ".join(x for x in (city, district) if x)

    # Aynı device_id'ye sahip cihaz zaten varsa 409 (çakışma) dön
    existing = db.devices.find_one({"device_id": device_unique_id})
    if existing:
        return (
            jsonify(
                {
                    "error": "Bu cihaz ID zaten kayitli",
                    "device_id": str(existing["_id"]),
                    "device_unique_id": device_unique_id,
                }
            ),
            409,
        )

    device_token = secrets.token_hex(32)

    device_doc = {
        "device_id": device_unique_id,
        "device_token": device_token,
        "device_name": device_name,
        "device_type": device_type,
        "user_id": user_id,
        "farm_id": farm_id,
        "location": location,
        "city": city,
        "district": district,
        "status": "offline",
        "authorized": True,  # admin tarafıdan kaydolduğu için otomatik yetkili
        "registered_by": request.user_id,
        "authorized_at": datetime.now(UTC).replace(tzinfo=None),
        "last_seen": None,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    result = db.devices.insert_one(device_doc)

    return (
        jsonify(
            {
                "message": "Cihaz kaydedildi",
                "device_id": str(result.inserted_id),
                "device_token": device_token,
                "device_unique_id": device_unique_id,
                "authorized": True,
            }
        ),
        201,
    )


@admin_bp.route("/devices/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_device_admin(device_id):
    """Cihaz sil (sadece admin). device_id ObjectId ya da ESP32 device_unique_id olabilir."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    # ObjectId mi yoksa device_id string mi?
    try:
        oid = ObjectId(device_id)
        query = {"_id": oid}
    except (InvalidId, TypeError):
        query = {"device_id": device_id}

    existing = db.devices.find_one(query)
    if not existing:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    db.devices.delete_one(query)
    # İlgili sensör verilerini de temizle
    uid = existing.get("device_id") or str(existing.get("_id"))
    db.sensor_readings.delete_many({"metadata.device_id": uid})

    return jsonify({"message": "Cihaz silindi", "device_id": str(existing["_id"])}), 200


@admin_bp.route("/devices/<device_id>/authorize", methods=["PATCH"])
@user_auth_required
def authorize_device(device_id):
    """Cihazı yetkilendir veya yetkisizleştir (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        oid = ObjectId(device_id)
        query = {"_id": oid}
    except (InvalidId, TypeError):
        query = {"device_id": device_id}

    device = db.devices.find_one(query)
    if not device:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    action = data.get("action", "authorize")

    if action == "authorize":
        db.devices.update_one(
            query,
            {
                "$set": {
                    "authorized": True,
                    "authorized_at": datetime.now(UTC).replace(tzinfo=None),
                }
            },
        )
        return jsonify({"message": "Cihaz yetklilestirildi", "authorized": True}), 200
    elif action == "unauthorize":
        db.devices.update_one(query, {"$set": {"authorized": False}})
        return (
            jsonify({"message": "Cihaz yetkisizlestirildi", "authorized": False}),
            200,
        )
    else:
        return jsonify({"error": "action 'authorize' veya 'unauthorize' olmali"}), 400


@admin_bp.route("/devices/pending", methods=["GET"])
@user_auth_required
def list_pending_devices():
    """Yetkisiz (beklemede) cihazları listele (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    devices = list(db.devices.find({"authorized": {"$ne": True}}).sort("created_at", -1))
    results = [_serialize_device(d) for d in devices]
    return jsonify({"count": len(results), "devices": results}), 200


@admin_bp.route("/devices/stats", methods=["GET"])
@user_auth_required
def device_stats_admin():
    """Cihaz istatistikleri (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    stats = {
        "total_devices": db.devices.count_documents({}),
        "authorized_devices": db.devices.count_documents({"authorized": True}),
        "unauthorized_devices": db.devices.count_documents({"authorized": {"$ne": True}}),
        "online_devices": db.devices.count_documents({"status": "online"}),
        "offline_devices": db.devices.count_documents({"status": {"$ne": "online"}}),
    }
    return jsonify(stats), 200


def _generate_sensor_value(sensor_type, profile, hour):
    """Sahte sensör değeri oluştur."""
    import random

    base_values = {
        "temperature": {
            "normal": 22,
            "hot": 32,
            "rainy": 18,
            "dry": 28,
            "greenhouse": 26,
        },
        "humidity": {"normal": 55, "hot": 35, "rainy": 80, "dry": 30, "greenhouse": 70},
        "soil_moisture": {
            "normal": 45,
            "hot": 25,
            "rainy": 75,
            "dry": 20,
            "greenhouse": 55,
        },
        "light": {
            "normal": 600,
            "hot": 900,
            "rainy": 300,
            "dry": 850,
            "greenhouse": 700,
        },
        "ph": {"normal": 6.5, "hot": 6.8, "rainy": 6.2, "dry": 7.0, "greenhouse": 6.4},
        "ec": {"normal": 1.2, "hot": 1.5, "rainy": 0.8, "dry": 1.8, "greenhouse": 1.3},
        "nitrogen": {"normal": 40, "hot": 30, "rainy": 50, "dry": 25, "greenhouse": 45},
        "phosphorus": {
            "normal": 25,
            "hot": 20,
            "rainy": 35,
            "dry": 18,
            "greenhouse": 28,
        },
        "potassium": {
            "normal": 200,
            "hot": 180,
            "rainy": 250,
            "dry": 160,
            "greenhouse": 220,
        },
    }
    base = base_values.get(sensor_type, {}).get(profile, 50)
    # Gün içinde değişim (gece/soğuk, sıcak/gündüz)
    if sensor_type == "temperature":
        base += 8 * ((6 <= hour <= 18) and 1 or -1) * 0.5
    elif sensor_type == "light":
        base = base if 6 <= hour <= 18 else random.randint(0, 10)
    return round(base + random.uniform(-base * 0.1, base * 0.1), 2)


@admin_bp.route("/esp/generate", methods=["POST"])
@user_auth_required
def esp_generate_data():
    """Sahte sensör verisi oluştur (admin only)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    days = min(int(data.get("days", 7)), 365)
    interval_minutes = max(int(data.get("interval_minutes", 60)), 5)
    profile = data.get("profile", "normal")

    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400

    # Cihaz var mı kontrol et
    device = db.devices.find_one({"device_id": device_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    sensor_types = ["temperature", "humidity", "soil_moisture", "light", "ph", "ec"]
    readings = []
    now = datetime.now(UTC).replace(tzinfo=None)

    total_intervals = int((days * 24 * 60) / interval_minutes)
    for i in range(total_intervals):
        ts = now - timedelta(minutes=i * interval_minutes)
        hour = ts.hour
        reading = {
            "device_id": device_id,
            "timestamp": ts,
            "readings": [
                {
                    "type": st,
                    "value": _generate_sensor_value(st, profile, hour),
                    "unit": _get_unit(st),
                }
                for st in sensor_types
            ],
            "metadata": {"source": "admin_generated", "profile": profile},
        }
        readings.append(reading)

    # Parçalı batch insert: büyük veri setlerinde (365 gün x 5dk = 105k kayıt)
    # tek istekte bellek/limit sorunlarını önler.
    inserted = 0
    CHUNK_SIZE = 5000
    for start in range(0, len(readings), CHUNK_SIZE):
        db.sensor_data.insert_many(readings[start : start + CHUNK_SIZE])
        inserted += min(CHUNK_SIZE, len(readings) - start)

    return (
        jsonify(
            {
                "message": f"{inserted} kayıt oluşturuldu",
                "count": inserted,
                "device_id": device_id,
                "days": days,
                "profile": profile,
            }
        ),
        201,
    )


@admin_bp.route("/esp/clear", methods=["POST"])
@user_auth_required
def esp_clear_data():
    """Cihazın tüm sensör verilerini temizle (admin only)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")

    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400

    result = db.sensor_data.delete_many({"device_id": device_id})
    return (
        jsonify(
            {
                "message": f"{result.deleted_count} kayıt silindi",
                "deleted": result.deleted_count,
                "device_id": device_id,
            }
        ),
        200,
    )


@admin_bp.route("/esp/status", methods=["GET"])
@user_auth_required
def esp_status():
    """Cihazın sensör verisi durumu (admin only)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    device_id = request.args.get("device_id")
    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400

    count = db.sensor_data.count_documents({"device_id": device_id})
    last = db.sensor_data.find_one({"device_id": device_id}, sort=[("timestamp", -1)])
    last_24h = db.sensor_data.count_documents(
        {
            "device_id": device_id,
            "timestamp": {"$gte": datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)},
        }
    )

    return (
        jsonify(
            {
                "count": count,
                "last_24h": last_24h,
                "last_reading": last["timestamp"] if last else None,
                "device_id": device_id,
            }
        ),
        200,
    )


def _get_unit(sensor_type):
    """Sensör tipi için birim döndür."""
    units = {
        "temperature": "°C",
        "humidity": "%",
        "soil_moisture": "%",
        "light": "lux",
        "ph": "pH",
        "ec": "mS/cm",
        "nitrogen": "mg/kg",
        "phosphorus": "mg/kg",
        "potassium": "mg/kg",
    }
    return units.get(sensor_type, "")


# --- OTA yonetimi (admin) ---------------------------------------------------

FIRMWARE_UPLOAD_DIR = os.path.join("data", "firmware")


@admin_bp.route("/ota/firmware", methods=["POST"])
@user_auth_required
def upload_firmware():
    """Firmware binary yukle (multipart: file, version, changelog)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    file = request.files.get("file")
    version = (request.form.get("version") or "").strip()
    if not file or not version:
        return jsonify({"error": "file ve version zorunlu"}), 400

    os.makedirs(FIRMWARE_UPLOAD_DIR, exist_ok=True)
    safe_name = secure_filename(file.filename or "firmware.bin")
    dest = os.path.join(FIRMWARE_UPLOAD_DIR, f"v{version}-{safe_name}")
    file.save(dest)

    firmware = OTAManager.upload_firmware(
        version=version,
        binary_path=dest,
        changelog=request.form.get("changelog", ""),
        device_types=request.form.get("device_types", "esp32-s3").split(","),
    )
    firmware.pop("_id", None)
    firmware["created_at"] = firmware["created_at"].isoformat() + "Z"
    return jsonify({"message": "Firmware yuklendi", "firmware": firmware}), 201


@admin_bp.route("/ota/firmware", methods=["GET"])
@user_auth_required
def list_firmware():
    """Yuklenmis firmware surumlerini listele."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    items = []
    for fw in db.firmware.find({}).sort("created_at", -1):
        fw["_id"] = str(fw["_id"])
        if isinstance(fw.get("created_at"), datetime):
            fw["created_at"] = fw["created_at"].isoformat() + "Z"
        items.append(fw)
    return jsonify({"firmware": items}), 200


@admin_bp.route("/ota/devices/<device_id>/start", methods=["POST"])
@user_auth_required
def start_ota_update(device_id):
    """Cihaz icin OTA guncellemesini baslat."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    device = db.devices.find_one({"device_id": device_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    version = data.get("version") or (OTAManager.check_update(device_id) or {}).get("version")
    if not version:
        return jsonify({"error": "Guncelleme bulunamadi veya version belirtilmedi"}), 400

    result = OTAManager.start_update(device_id, version)
    return jsonify({"message": f"OTA guncellemesi baslatildi (v{version})", **result}), 202


@admin_bp.route("/ota/devices/<device_id>/history", methods=["GET"])
@user_auth_required
def ota_history(device_id):
    """Cihazin OTA guncelleme gecmisi."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    history = []
    for upd in OTAManager.get_update_history(device_id):
        upd["_id"] = str(upd["_id"])
        for key in ("started_at", "completed_at"):
            if isinstance(upd.get(key), datetime):
                upd[key] = upd[key].isoformat() + "Z"
        history.append(upd)
    return jsonify({"device_id": device_id, "history": history}), 200


# --- Audit log (admin) -------------------------------------------------------


@admin_bp.route("/audit", methods=["GET"])
@user_auth_required
def audit_logs():
    """Audit kayitlarini listele (filtre: action, user_id, resource_type, limit, skip)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    query = {}
    action = request.args.get("action")
    user_id = request.args.get("user_id")
    resource_type = request.args.get("resource_type")
    if action:
        query["action"] = action
    if user_id:
        query["user_id"] = user_id
    if resource_type:
        query["resource_type"] = resource_type

    limit = min(int(request.args.get("limit", 50)), 500)
    skip = max(int(request.args.get("skip", 0)), 0)

    items = []
    for log in db.audit_logs.find(query).sort("timestamp", -1).skip(skip).limit(limit):
        log["_id"] = str(log["_id"])
        if isinstance(log.get("timestamp"), datetime):
            log["timestamp"] = log["timestamp"].isoformat() + "Z"
        items.append(log)

    total = db.audit_logs.count_documents(query)
    return jsonify({"total": total, "limit": limit, "skip": skip, "logs": items}), 200
