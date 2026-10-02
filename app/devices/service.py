"""Device use cases and MongoDB persistence rules.

HTTP concerns live in :mod:`app.devices.routes`; this module owns validation,
ownership filters, mutations, and response serialization.
"""

import secrets
from datetime import UTC
from datetime import datetime
from math import asin
from math import cos
from math import radians
from math import sin
from math import sqrt

from bson import ObjectId
from bson.errors import InvalidId

from app.core.security import hash_device_token
from app.database import db

VALID_DEVICE_STATUSES = {"active", "inactive", "offline", "maintenance", "online"}


def _validate_status(data):
    """status alanını doğrula; (status, hata_demeti) döndür.

    Hata sözleşmesi:
      - eksik/None -> (None, ({"error": "status gerekli"}, 400))
      - enum dışı  -> (None, ({"error": "Geçersiz status"}, 400))

    `status` string değilse doğrudan reddedilir: `value in SET` operatörü
    dict/list gibi unhashable tiplerde TypeError fırlatır ve bu route'lar
    yakalamadığı için istemciye 500 gider. Sözlük/liste/sayı için de
    TypeError fırlatmadan aynı 400 cevabını döndürüyoruz.
    """
    status = (data or {}).get("status")
    if status is None:
        return None, ({"error": "status gerekli"}, 400)
    if not isinstance(status, str) or status not in VALID_DEVICE_STATUSES:
        return None, ({"error": "Geçersiz status"}, 400)
    return status, None


def _haversine_distance(lat1, lon1, lat2, lon2):
    """Return great-circle distance between two coordinates in kilometres."""
    earth_radius_km = 6371
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    haversine = (
        sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    )
    return 2 * earth_radius_km * asin(sqrt(haversine))


class DeviceService:
    """Stateless application service for user and farm-scoped devices."""

    def register_device(self, data, user_id):
        data = data or {}
        device_name = data.get("device_name")
        location = data.get("location")
        farm_id = data.get("farm_id")
        if not device_name:
            return ({"error": "device_name zorunludur"}, 400)
        device_token = secrets.token_hex(32)
        oid = ObjectId()
        device_doc = {
            "_id": oid,
            "device_id": str(oid),
            "user_id": user_id,
            "farm_id": farm_id,
            "device_name": device_name,
            "location": location,
            "device_token_hash": hash_device_token(device_token),
            "status": "offline",
            "last_seen": None,
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }
        result = db.devices.insert_one(device_doc)
        return (
            {
                "message": "Cihaz kaydedildi",
                "device_id": str(result.inserted_id),
                "device_token": device_token,
            },
            201,
        )

    def list_devices(self, user_id):
        devices = list(
            db.devices.find(
                {
                    "$or": [
                        {"user_id": user_id},
                        {"user_id": None, "authorized": True},
                        {"user_id": {"$exists": False}, "authorized": True},
                    ]
                }
            )
        )
        farms = {
            str(f["_id"]): f.get("name") for f in db.farms.find({"user_id": user_id})
        }
        for d in devices:
            device_id = str(d["_id"])
            d["_id"] = device_id
            # `device_token_hash` = kimlik doğrulama anahtarının kendisi
            # (core/security.py:162 `find_one` sorgu anahtarı). Sızdırmak
            # cihaz taklit etmeye yeter → 9.25 / P0-13.
            d.pop("device_token", None)
            d.pop("device_token_hash", None)
            d["farm_name"] = farms.get(d.get("farm_id")) if d.get("farm_id") else None
            if d.get("last_seen"):
                d["last_seen"] = d["last_seen"].isoformat() + "Z"
            if d.get("created_at"):
                d["created_at"] = d["created_at"].isoformat() + "Z"
            last = db.sensor_readings.find_one(
                {"metadata.device_id": device_id}, sort=[("timestamp", -1)]
            )
            d["last_soil_moisture"] = last.get("soil_moisture") if last else None
            d["last_temperature"] = last.get("temperature") if last else None
        return ({"count": len(devices), "devices": devices}, 200)

    def get_device(self, device_id, user_id):
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        device["_id"] = str(device["_id"])
        device.pop("device_token", None)
        device.pop("device_token_hash", None)
        if device.get("last_seen"):
            device["last_seen"] = device["last_seen"].isoformat() + "Z"
        if device.get("created_at"):
            device["created_at"] = device["created_at"].isoformat() + "Z"
        return (device, 200)

    def update_device(self, device_id, data, user_id):
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        data = data or {}
        updates = {}
        if "device_name" in data:
            updates["device_name"] = str(data["device_name"]).strip()
        if "location" in data:
            updates["location"] = str(data["location"]).strip() or None
        if "farm_id" in data:
            updates["farm_id"] = data.get("farm_id") or None
        if "status" in data:
            status = str(data["status"]).strip().lower()
            if status in ("online", "offline"):
                updates["status"] = status
        if updates:
            db.devices.update_one({"_id": oid}, {"$set": updates})
            device.update(updates)
        device["_id"] = str(device["_id"])
        device.pop("device_token", None)
        device.pop("device_token_hash", None)
        for key in ("last_seen", "created_at"):
            if isinstance(device.get(key), datetime):
                device[key] = device[key].isoformat() + "Z"
        return (device, 200)

    def delete_device(self, device_id, user_id):
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        result = db.devices.delete_one({"_id": oid, "user_id": user_id})
        if result.deleted_count == 0:
            return ({"error": "Cihaz bulunamadı"}, 404)
        return ({"message": "Cihaz silindi"}, 200)

    def device_stats(self, device_id, user_id):
        """Cihaz istatistikleri (son 24 saat)."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        device_id_str = str(device["_id"])
        from datetime import timedelta

        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)
        readings = list(
            db.sensor_readings.find(
                {"metadata.device_id": device_id_str, "timestamp": {"$gte": since}}
            ).sort("timestamp", -1)
        )
        stats = {
            "device_id": device_id_str,
            "device_name": device.get("device_name"),
            "status": device.get("status"),
            "total_readings": len(readings),
            "period_hours": 24,
        }
        if readings:
            soil_values = [
                r.get("soil_moisture")
                for r in readings
                if r.get("soil_moisture") is not None
            ]
            temp_values = [
                r.get("temperature")
                for r in readings
                if r.get("temperature") is not None
            ]
            humidity_values = [
                r.get("humidity") for r in readings if r.get("humidity") is not None
            ]
            stats["soil_moisture"] = {
                "avg": (
                    round(sum(soil_values) / len(soil_values), 1)
                    if soil_values
                    else None
                ),
                "min": min(soil_values) if soil_values else None,
                "max": max(soil_values) if soil_values else None,
                "latest": soil_values[0] if soil_values else None,
            }
            stats["temperature"] = {
                "avg": (
                    round(sum(temp_values) / len(temp_values), 1)
                    if temp_values
                    else None
                ),
                "min": min(temp_values) if temp_values else None,
                "max": max(temp_values) if temp_values else None,
                "latest": temp_values[0] if temp_values else None,
            }
            stats["humidity"] = {
                "avg": (
                    round(sum(humidity_values) / len(humidity_values), 1)
                    if humidity_values
                    else None
                ),
                "min": min(humidity_values) if humidity_values else None,
                "max": max(humidity_values) if humidity_values else None,
                "latest": humidity_values[0] if humidity_values else None,
            }
            stats["last_reading_at"] = (
                readings[0]["timestamp"].isoformat() + "Z"
                if readings[0].get("timestamp")
                else None
            )
        return (stats, 200)

    def reassign_device_farm(self, device_id, data, user_id):
        """Move a device to a different farm."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        data = data or {}
        new_farm_id = data.get("farm_id")
        if not new_farm_id:
            return ({"error": "farm_id gerekli"}, 400)
        try:
            new_farm_oid = ObjectId(new_farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Geçersiz farm_id"}, 400)
        target_farm = db.farms.find_one({"_id": new_farm_oid, "user_id": user_id})
        if not target_farm:
            return ({"error": "Tarla bulunamadı"}, 404)
        db.devices.update_one(
            {"_id": oid}, {"$set": {"farm_id": str(new_farm_oid), "field_id": None}}
        )
        return ({"message": "Cihaz taşındı"}, 200)

    def unassign_device_farm(self, device_id, user_id):
        """Unassign a device from its current farm."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        db.devices.update_one(
            {"_id": oid}, {"$set": {"farm_id": None, "field_id": None}}
        )
        return ({"message": "Cihaz çıkarıldı"}, 200)

    def update_device_status(self, device_id, data, user_id):
        """Update status for a device (legacy flat path)."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        status, err = _validate_status(data)
        if err:
            return err
        now = datetime.now(UTC).replace(tzinfo=None)
        db.devices.update_one({"_id": oid}, {"$set": {"status": status}})
        db.device_status_history.insert_one(
            {
                "device_id": str(oid),
                "old_status": device.get("status"),
                "new_status": status,
                "changed_at": now,
            }
        )
        device["status"] = status
        device["_id"] = str(device["_id"])
        return ({"message": "Durum güncellendi", "status": status}, 200)

    def get_device_status(self, device_id, user_id):
        """Get status for a device (legacy flat path)."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        return ({"device_id": str(oid), "status": device.get("status")}, 200)

    def get_device_status_history(self, device_id, user_id):
        """Get status history for a device (legacy flat path)."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        history = list(
            db.device_status_history.find(
                {"device_id": str(oid)}, sort=[("changed_at", -1)]
            )
        )
        result = []
        for h in history:
            h_copy = {k: v for k, v in h.items()}
            h_copy["_id"] = str(h_copy["_id"])
            if isinstance(h_copy.get("changed_at"), datetime):
                h_copy["changed_at"] = h_copy["changed_at"].isoformat() + "Z"
            result.append(h_copy)
        return ({"count": len(result), "history": result}, 200)

    def device_health(self, device_id, user_id):
        """Device health check (legacy flat path)."""
        try:
            oid = ObjectId(device_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one({"_id": oid, "user_id": user_id})
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        device["_id"] = str(device["_id"])
        last = db.sensor_readings.find_one(
            # KANONİK cihaz kimliği `str(_id)` (iot/routes.py:185). Eski
            # `device.get("device_id")` araması yazıcıyla eşleşmiyordu →
            # kayıt var, `last_reading` None (9.25 / P0-14).
            {"metadata.device_id": device["_id"]},
            sort=[("timestamp", -1)],
        )
        battery_level = device.get("battery_level", 100)
        health_status = "healthy"
        dev_status = device.get("status")
        if dev_status == "inactive":
            health_status = "inactive"
        elif dev_status == "offline":
            health_status = "offline"
        elif dev_status == "maintenance":
            health_status = "maintenance"
        if isinstance(battery_level, (int, float)) and battery_level < 20:
            health_status = "critical" if health_status == "healthy" else health_status
        return (
            {
                "device_id": device["_id"],
                "device_name": device.get("device_name"),
                "status": dev_status or "unknown",
                "health": health_status,
                "battery_level": battery_level,
                "last_reading": (
                    last["timestamp"].isoformat() + "Z"
                    if last and last.get("timestamp")
                    else None
                ),
            },
            200,
        )

    def create_farm_device(self, farm_id, data, user_id):
        """Create a device assigned to a specific farm."""
        try:
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Tarla bulunamadı"}, 404)
        farm = db.farms.find_one({"_id": farm_oid, "user_id": user_id})
        if not farm:
            return ({"error": "Tarla bulunamadı"}, 404)
        data = data or {}
        name = data.get("name") or data.get("device_name")
        device_type = data.get("device_type")
        device_id = data.get("device_id")
        if not name or not device_type:
            return ({"error": "name ve device_type zorunludur"}, 400)
        if device_id is None:
            device_id = str(ObjectId())
        existing = db.devices.find_one({"device_id": device_id})
        if existing:
            return ({"error": "device_id zaten kayıtlı"}, 409)
        oid = ObjectId()
        db.devices.insert_one(
            {
                "_id": oid,
                "device_id": device_id,
                "user_id": user_id,
                "farm_id": str(farm_oid),
                "device_name": name,
                "device_type": device_type,
                "status": "offline",
                "last_seen": None,
                "created_at": datetime.now(UTC).replace(tzinfo=None),
            }
        )
        return ({"message": "Cihaz oluşturuldu", "device_id": str(oid)}, 201)

    def list_farm_devices(self, farm_id, user_id):
        """List devices for a specific farm."""
        try:
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Tarla bulunamadı"}, 404)
        farm = db.farms.find_one({"_id": farm_oid, "user_id": user_id})
        if not farm:
            return ({"error": "Tarla bulunamadı"}, 404)
        farm_id_str = str(farm_oid)
        devices = list(db.devices.find({"farm_id": farm_id_str, "user_id": user_id}))
        for d in devices:
            d["_id"] = str(d["_id"])
            d.pop("device_token", None)
            d.pop("device_token_hash", None)
            last = db.sensor_readings.find_one(
                # KANONİK cihaz kimliği `str(_id)` (bkz. `device_health`).
                {"metadata.device_id": d["_id"]},
                sort=[("timestamp", -1)],
            )
            d["last_soil_moisture"] = last.get("soil_moisture") if last else None
            d["last_temperature"] = last.get("temperature") if last else None
            if isinstance(d.get("last_seen"), datetime):
                d["last_seen"] = d["last_seen"].isoformat() + "Z"
            if isinstance(d.get("created_at"), datetime):
                d["created_at"] = d["created_at"].isoformat() + "Z"
        return ({"count": len(devices), "devices": devices}, 200)

    def delete_farm_device(self, farm_id, device_id, user_id):
        """Delete a device that belongs to a specific farm."""
        try:
            dev_oid = ObjectId(device_id)
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        result = db.devices.delete_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if result.deleted_count == 0:
            return ({"error": "Cihaz bulunamadı"}, 404)
        return ({"message": "Cihaz silindi"}, 200)

    def update_farm_device_location(self, farm_id, device_id, data, user_id):
        """Update a device's geolocation."""
        try:
            dev_oid = ObjectId(device_id)
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        data = data or {}
        updates = {}
        latitude = data.get("latitude")
        longitude = data.get("longitude")
        if latitude is not None:
            try:
                lat = float(latitude)
            except (TypeError, ValueError):
                return ({"error": "Geçersiz latitude"}, 400)
            if not -90 <= lat <= 90:
                return ({"error": "latitude -90 ile 90 arasında olmalıdır"}, 400)
            updates["latitude"] = lat
        if longitude is not None:
            try:
                lon = float(longitude)
            except (TypeError, ValueError):
                return ({"error": "Geçersiz longitude"}, 400)
            if not -180 <= lon <= 180:
                return ({"error": "longitude -180 ile 180 arasında olmalıdır"}, 400)
            updates["longitude"] = lon
        if not updates:
            return ({"error": "Güncellenecek koordinat yok"}, 400)
        db.devices.update_one({"_id": dev_oid}, {"$set": updates})
        device.update(updates)
        device["_id"] = str(device["_id"])
        return (device, 200)

    def nearby_farm_devices(self, farm_id, data, user_id):
        """Find devices near a given coordinate."""
        try:
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Tarla bulunamadı"}, 404)
        farm = db.farms.find_one({"_id": farm_oid, "user_id": user_id})
        if not farm:
            return ({"error": "Tarla bulunamadı"}, 404)
        latitude = data.get("latitude")
        longitude = data.get("longitude")
        radius_km = data.get("radius_km", 5)
        try:
            lat = float(latitude)
            lon = float(longitude)
            radius = float(radius_km)
        except (TypeError, ValueError):
            return ({"error": "Geçersiz koordinatlar"}, 400)
        farm_id_str = str(farm_oid)
        devices = list(
            db.devices.find(
                {
                    "farm_id": farm_id_str,
                    "user_id": user_id,
                    "latitude": {"$ne": None},
                    "longitude": {"$ne": None},
                }
            )
        )
        nearby = []
        for d in devices:
            try:
                dist = _haversine_distance(
                    lat, lon, float(d["latitude"]), float(d["longitude"])
                )
                if dist <= radius:
                    d_copy = {k: v for k, v in d.items()}
                    d_copy["_id"] = str(d_copy["_id"])
                    d_copy["distance_km"] = round(dist, 3)
                    nearby.append(d_copy)
            except (TypeError, KeyError, ValueError):
                continue
        return ({"count": len(nearby), "devices": nearby}, 200)

    def get_farm_device(self, farm_id, device_id, user_id):
        """Get a device that belongs to a specific farm."""
        try:
            dev_oid = ObjectId(device_id)
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        device["_id"] = str(device["_id"])
        for key in ("last_seen", "created_at"):
            if isinstance(device.get(key), datetime):
                device[key] = device[key].isoformat() + "Z"
        return (device, 200)

    def update_farm_device(self, farm_id, device_id, data, user_id):
        """Update a device that belongs to a specific farm."""
        try:
            dev_oid = ObjectId(device_id)
            farm_oid = ObjectId(farm_id)
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        data = data or {}
        updates = {}
        if "name" in data:
            updates["device_name"] = str(data["name"]).strip()
        if "device_name" in data:
            updates["device_name"] = str(data["device_name"]).strip()
        if "device_type" in data:
            updates["device_type"] = str(data["device_type"])
        if "status" in data:
            updates["status"] = str(data["status"])
        if updates:
            db.devices.update_one({"_id": dev_oid}, {"$set": updates})
            device.update(updates)
        device["_id"] = str(device["_id"])
        for key in ("last_seen", "created_at"):
            if isinstance(device.get(key), datetime):
                device[key] = device[key].isoformat() + "Z"
        return (device, 200)

    def farm_device_health(self, farm_id, device_id, user_id):
        """Farm-scoped cihaz sağlık durumu."""
        try:
            dev_oid, farm_oid = (ObjectId(device_id), ObjectId(farm_id))
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        last = db.sensor_readings.find_one(
            # KANONİK cihaz kimliği `str(_id)` (bkz. `device_health`).
            {"metadata.device_id": str(dev_oid)},
            sort=[("timestamp", -1)],
        )
        battery = device.get("battery_level", 100)
        dev_status = device.get("status")
        health_status = {
            "inactive": "inactive",
            "offline": "offline",
            "maintenance": "maintenance",
        }.get(dev_status, "healthy")
        if (
            isinstance(battery, (int, float))
            and battery < 20
            and (health_status == "healthy")
        ):
            health_status = "critical"
        return (
            {
                "device_id": str(dev_oid),
                "device_name": device.get("device_name"),
                "status": dev_status or "unknown",
                "health": health_status,
                "battery_level": battery,
                "last_reading": (
                    last["timestamp"].isoformat() + "Z"
                    if last and last.get("timestamp")
                    else None
                ),
            },
            200,
        )

    def add_farm_device_reading(self, farm_id, device_id, data, user_id):
        """Farm-scoped cihaz için sensör okuması kaydet."""
        try:
            dev_oid, farm_oid = (ObjectId(device_id), ObjectId(farm_id))
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        data = data or {}
        if data.get("value") is None:
            return ({"error": "value zorunludur"}, 400)
        now = datetime.now(UTC).replace(tzinfo=None)
        # TEK ŞEMA (iot/routes.py:206): geniş satır + metadata. Bu yol eskiden
        # `{value, sensor_type}` yazıyordu; `device_stats` ise düz alan
        # (`soil_moisture`/`temperature`/…) arıyordu → kayıt var, istatistik
        # null. Üçüncü şema bir daha üretilmesin (9.25 / P0-14).
        sensor_type = data.get("sensor_type") or "generic"
        allowed = ("temperature", "humidity", "soil_moisture", "light")
        if sensor_type not in allowed:
            return (
                {
                    "error": (
                        "sensor_type geçersiz. " f"Desteklenenler: {', '.join(allowed)}"
                    )
                },
                400,
            )
        value = data["value"]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return ({"error": "value sayısal olmalı"}, 400)
        db.sensor_readings.insert_one(
            {
                "metadata": {
                    # KANONİK cihaz kimliği = `str(_id)` (iot/routes.py:185
                    # `canonical_id`). `device_id` alanı ayrı bir üretici
                    # değeriyse ("ESP-xxx") okuyan taraflar
                    # (`device_stats`:179, `farms`:277) hiçbir kaydı
                    # bulamıyordu — P0-14'ün ikinci yüzü.
                    "device_id": str(dev_oid),
                    "user_id": user_id,
                },
                "timestamp": now,
                **{
                    key: (value if key == sensor_type else None)
                    for key in ("temperature", "humidity", "soil_moisture", "light")
                },
            }
        )
        db.devices.update_one({"_id": dev_oid}, {"$set": {"last_seen": now}})
        return ({"message": "Okuma kaydedildi"}, 201)

    def update_farm_device_status(self, farm_id, device_id, data, user_id):
        """Cihaz durumunu doğrulamalı olarak güncelle + geçmişe yaz."""
        try:
            dev_oid, farm_oid = (ObjectId(device_id), ObjectId(farm_id))
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        status, err = _validate_status(data)
        if err:
            return err
        now = datetime.now(UTC).replace(tzinfo=None)
        db.devices.update_one({"_id": dev_oid}, {"$set": {"status": status}})
        db.device_status_history.insert_one(
            {
                "device_id": str(dev_oid),
                "old_status": device.get("status"),
                "new_status": status,
                "changed_at": now,
            }
        )
        return ({"message": "Durum güncellendi", "status": status}, 200)

    def get_farm_device_status_history(self, farm_id, device_id, user_id):
        """Cihazın durum değişim geçmişi."""
        try:
            dev_oid, farm_oid = (ObjectId(device_id), ObjectId(farm_id))
        except (InvalidId, TypeError):
            return ({"error": "Cihaz bulunamadı"}, 404)
        device = db.devices.find_one(
            {"_id": dev_oid, "farm_id": str(farm_oid), "user_id": user_id}
        )
        if not device:
            return ({"error": "Cihaz bulunamadı"}, 404)
        history = list(
            db.device_status_history.find(
                {"device_id": str(dev_oid)}, sort=[("changed_at", -1)]
            )
        )
        result = []
        for h in history:
            h_copy = {k: v for k, v in h.items()}
            h_copy["_id"] = str(h_copy["_id"])
            if isinstance(h_copy.get("changed_at"), datetime):
                h_copy["changed_at"] = h_copy["changed_at"].isoformat() + "Z"
            result.append(h_copy)
        return ({"count": len(result), "history": result}, 200)
