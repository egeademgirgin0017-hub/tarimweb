import re
import unicodedata
from datetime import UTC
from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db


def _norm_name(value):
    """Turkce karakter/aksiyan duyarsiz isim normalizasyonu."""
    if not value:
        return ""
    text = unicodedata.normalize("NFD", str(value).lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.replace("\u0131", "i").replace("\u0130", "i")
    return re.sub(r"\s+", " ", text).strip()


farms_bp = Blueprint("farms", __name__, url_prefix="/api/farms")

# Tarla silinince temizlenecek bağlı koleksiyonlar (CASCADE).
# `farm_id` hepsinde STRING saklanıyor — bkz. crops/routes.py:55,
# fields/__init__.py:59, devices/service.py:51, irrigation/service.py:165.
CASCADE_COLLECTIONS = ("crops", "fields", "irrigation", "irrigation_schedules")


@farms_bp.route("", methods=["POST"])
@user_auth_required
def create_farm():
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    city = data.get("city")
    district = data.get("district")
    latitude = data.get("latitude")
    longitude = data.get("longitude")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "name zorunludur ve metin olmalıdır"}), 400
    name = name.strip()

    # GPS dogrulamasi: saglanan koordinatlar gecerli aralikta olmali
    try:
        lat = float(latitude) if latitude is not None else None
        lon = float(longitude) if longitude is not None else None
    except (TypeError, ValueError):
        return jsonify({"error": "Koordinatlar sayısal olmalıdır"}), 400

    if lat is not None and not (-90 <= lat <= 90):
        return jsonify({"error": "latitude -90 ile 90 arasında olmalıdır"}), 400
    if lon is not None and not (-180 <= lon <= 180):
        return jsonify({"error": "longitude -180 ile 180 arasında olmalıdır"}), 400

    farm_doc = {
        "user_id": request.user_id,
        "name": name,
        "city": city,
        "district": district,
        "latitude": latitude,
        "longitude": longitude,
        "created_at": datetime.now(UTC).replace(tzinfo=None),
    }

    # Varsa ESP cihazi secildi: il/ilce ve konum bilgileri cihazdan kopyalanir.
    device_id = data.get("device_id")
    selected_device = None
    if device_id:
        try:
            dev_oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return jsonify({"error": "Cihaz bulunamadı"}), 404

        device = db.devices.find_one({"_id": dev_oid})
        if not device:
            return jsonify({"error": "Cihaz bulunamadı"}), 404

        # Cihaz baska bir kullaniciya bagliysa kullanilamaz
        if device.get("user_id") and device.get("user_id") != request.user_id:
            return jsonify({"error": "Bu cihaz başka bir kullanıcıya atanmış"}), 403

        if device.get("farm_id"):
            return jsonify({"error": "Bu cihaz zaten bir tarlaya bağlı"}), 409

        selected_device = device
        farm_doc["device_id"] = str(dev_oid)
        farm_doc["city"] = device.get("city") or city
        farm_doc["district"] = device.get("district") or district
        farm_doc["latitude"] = device.get("latitude") or latitude
        farm_doc["longitude"] = device.get("longitude") or longitude

    # Il/ilce secilmisse koordinatlari sehirler koleksiyonundan otomatik doldur
    if (
        farm_doc.get("latitude") is None or farm_doc.get("longitude") is None
    ) and farm_doc.get("city"):
        # Hizli yol: exact eslesme (indeks dostu tek sorgu)
        sehir = db.sehirler.find_one({"name": farm_doc["city"]})
        if sehir is None:
            # Yedek: Turkce karakter/aksan duyarsiz karsilastirma
            city_norm = _norm_name(farm_doc["city"])
            sehir = next(
                (
                    d
                    for d in db.sehirler.find(
                        {}, {"name": 1, "latitude": 1, "longitude": 1, "ilceler": 1}
                    )
                    if _norm_name(d.get("name")) == city_norm
                ),
                None,
            )
        if sehir:
            if farm_doc.get("district"):
                for ilce in sehir.get("ilceler", []):
                    if (
                        _norm_name(ilce.get("name")) == _norm_name(farm_doc["district"])
                        and ilce.get("latitude") is not None
                    ):
                        farm_doc["latitude"] = ilce.get("latitude")
                        farm_doc["longitude"] = ilce.get("longitude")
                        break
            if farm_doc.get("latitude") is None and sehir.get("latitude") is not None:
                farm_doc["latitude"] = sehir.get("latitude")
                farm_doc["longitude"] = sehir.get("longitude")

    result = db.farms.insert_one(farm_doc)
    farm_id_str = str(result.inserted_id)

    # Cihazi tarlaya ve kullaniciya bagla
    if selected_device is not None:
        device_updates = {"farm_id": farm_id_str, "user_id": request.user_id}
        db.devices.update_one({"_id": selected_device["_id"]}, {"$set": device_updates})

    return jsonify({"message": "Tarla oluşturuldu", "farm_id": farm_id_str}), 201


@farms_bp.route("", methods=["GET"])
@user_auth_required
def list_farms():
    """Kendi tarlaları + admin'in henüz kimseye atamadığı tarlalar (havuz).

    Sorgu parametreleri (liste ucu ilk sürümde yoktu):
      ?limit=N&page=P : sayfalama. `page` 1'den başlar.
      ?sort=<alan>&order=asc|desc : sıralama.
    Alan yalnızca beyaz listeden seçilebilir; kullanıcı girdisi doğrudan
    Mongo'ya geçmez (keyfi alan sıralaması/operator enjeksiyonu engellenir).
    """
    query = {
        "$or": [
            {"user_id": request.user_id},
            {"user_id": None},
            {"user_id": {"$exists": False}},
        ]
    }

    # --- sayfalama ---------------------------------------------------
    # Üst sınır şart: istemci `limit=1000000` gönderip tüm koleksiyonu
    # belleğe çekemez. 1..100 aralığına kırpılır, bozuk değerler varsayılana
    # düşer (400 döndürmek istemcileri kırar).
    try:
        limit = int(request.args.get("limit", 20))
    except (TypeError, ValueError):
        limit = 20
    limit = max(1, min(limit, 100))

    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1
    page = max(1, page)

    # --- sıralama ---------------------------------------------------
    # Alan yalnızca beyaz listeden; `order` asc/desc.
    SORTABLE = {
        "name",
        "created_at",
        "city",
        "district",
        "latitude",
        "longitude",
    }
    sort_field = request.args.get("sort", "created_at")
    if sort_field not in SORTABLE:
        sort_field = "created_at"
    sort_dir = -1 if request.args.get("order", "desc").lower() == "desc" else 1

    total = db.farms.count_documents(query)
    farms = list(
        db.farms.find(query)
        .sort(sort_field, sort_dir)
        .skip((page - 1) * limit)
        .limit(limit)
    )

    for f in farms:
        f["_id"] = str(f["_id"])
        f["owned"] = f.get("user_id") == request.user_id
        if isinstance(f.get("created_at"), datetime):
            f["created_at"] = f["created_at"].isoformat() + "Z"

    return (
        jsonify(
            {
                "count": len(farms),  # bu sayfadaki kayıt sayısı
                "total": total,  # tüm eşleşen kayıt (istemci toplamı bu)
                "page": page,
                "limit": limit,
                "farms": farms,
            }
        ),
        200,
    )


@farms_bp.route("/<farm_id>", methods=["GET"])
@user_auth_required
def get_farm(farm_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})

    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm["_id"] = str(farm["_id"])
    if isinstance(farm.get("created_at"), datetime):
        farm["created_at"] = farm["created_at"].isoformat() + "Z"
    return jsonify(farm), 200


@farms_bp.route("/<farm_id>", methods=["PATCH"])
@user_auth_required
def update_farm(farm_id):
    """Tarla güncelle (isim verme).

    Admin'in havuza eklediği (kimseye atanmamış) tarlaya isim veren kullanıcı
    tarlayı sahiplenir. Atanmış tarlayı yalnızca sahibi güncelleyebilir.
    """
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    farm = db.farms.find_one({"_id": oid})
    if not farm:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    data = request.get_json(silent=True) or {}

    if not farm.get("user_id"):
        # Havuzdaki tarla: isim vererek sahiplenme
        new_name = str(data.get("name", "")).strip()
        if not new_name:
            return (
                jsonify({"error": "Bu tarlaya isim vererek sahiplenebilirsiniz"}),
                400,
            )
        updates = {"name": new_name, "user_id": request.user_id}
    else:
        # Sahipli tarla: yalnızca sahibi güncelleyebilir
        if farm.get("user_id") != request.user_id:
            return jsonify({"error": "Tarla bulunamadı"}), 404

        updates = {}
        if "name" in data:
            updates["name"] = str(data["name"]).strip()
        if "city" in data:
            updates["city"] = str(data["city"]).strip() or None
        if "district" in data:
            updates["district"] = str(data["district"]).strip() or None
        if "latitude" in data:
            try:
                updates["latitude"] = float(data["latitude"])
            except (TypeError, ValueError):
                pass
        if "longitude" in data:
            try:
                updates["longitude"] = float(data["longitude"])
            except (TypeError, ValueError):
                pass

    if updates:
        db.farms.update_one({"_id": oid}, {"$set": updates})
        farm.update(updates)

    farm["_id"] = str(farm["_id"])
    farm["owned"] = farm.get("user_id") == request.user_id
    if isinstance(farm.get("created_at"), datetime):
        farm["created_at"] = farm["created_at"].isoformat() + "Z"
    return jsonify(farm), 200


@farms_bp.route("/<farm_id>", methods=["DELETE"])
@user_auth_required
def delete_farm(farm_id):
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadı"}), 404

    result = db.farms.delete_one({"_id": oid, "user_id": request.user_id})
    if result.deleted_count == 0:
        return jsonify({"error": "Tarla bulunamadı"}), 404

    # CASCADE: Tarla silinince bağlı kayıtlar da silinir. Önceden yalnız
    # `farms` siliniyordu; `crops`/`irrigation` `farm_id`'siyle birlikte
    # ölü kayıt olarak kalıyordu ve kullanıcı "çiftliğim temiz" sanıyordu
    # (9.24 / veri bütünlüğü açığı).
    #
    # `farm_id` her yazıcıda STRING saklanıyor (crops/routes.py:55,
    # fields/__init__.py:59, devices/service.py:51, irrigation/service.py:165)
    # → silme de string eşleşmesiyle yapılır. Cihazlar SİLİNMEZ: cihaz
    # kullanıcının envanterindedir, yalnız tarla bağı çözülür.
    farm_key = str(oid)
    cascade = {}
    for collection in CASCADE_COLLECTIONS:
        cascade[collection] = (
            getattr(db, collection).delete_many({"farm_id": farm_key}).deleted_count
        )

    released = db.devices.update_many(
        {"farm_id": farm_key}, {"$set": {"farm_id": None, "field_id": None}}
    ).modified_count
    cascade["devices_released"] = released

    return (
        jsonify(
            {
                "message": "Tarla silindi",
                "cascade": cascade,
                "total_removed": sum(cascade.values()),
            }
        ),
        200,
    )


@farms_bp.route("/<farm_id>/stats", methods=["GET"])
@user_auth_required
def farm_stats(farm_id):
    """Tarla ozeti - cihazlar, sensor okumaları ve sulama bilgileri."""
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
    if not farm:
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm_id_str = str(farm["_id"])

    # Tarlaya bagli cihazlar
    devices = list(
        db.devices.find({"farm_id": farm_id_str, "user_id": request.user_id})
    )
    device_ids = [str(d["_id"]) for d in devices]

    # Sensor okumalari sayisi
    total_readings = db.sensor_readings.count_documents(
        {"metadata.device_id": {"$in": device_ids}}
    )

    # Sulama vanaları
    valves = list(
        db.irrigation.find({"farm_id": farm_id_str, "user_id": request.user_id})
    )

    stats = {
        "farm_id": farm_id_str,
        "farm_name": farm.get("name"),
        "city": farm.get("city"),
        "district": farm.get("district"),
        "device_count": len(devices),
        "devices": [
            {
                "id": str(d["_id"]),
                "name": d.get("device_name"),
                "status": d.get("status"),
            }
            for d in devices
        ],
        "total_readings": total_readings,
        "valve_count": len(valves),
        "valves": [
            {"id": str(v["_id"]), "name": v.get("name"), "status": v.get("status")}
            for v in valves
        ],
    }

    return jsonify(stats), 200
