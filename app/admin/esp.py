"""Admin: ESP32 simulator veri uretimi (test/demo amacli)."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db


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


DAYS_MIN = 1
DAYS_MAX = 365
INTERVAL_MINUTES_MIN = 5
INTERVAL_MINUTES_MAX = 1440

# Alanın hiç gönderilmemiş olması ile açıkça `null` gönderilmesi ayırt edilir.
# data.get(key, None) ikisini birbirine karıştırırdı.
ESP_MISSING = object()


def _coerce_int(value, default, field, minimum, maximum):
    """Girdiyi güvenli şekilde tam sayıya çevir; geçersizse 400 fırlat.

    Önceden `int(value)` çağrıları ValueError/TypeError fırlatıp 500 üretiyordu.
    Burada sınır ihlali de 400'e dönüşür: `min()`/`max()` ile sessizce
    düzeltmek, çağıranın ne gönderdiğini bildiği yanlış bir izlenim bırakıyordu
    (ör. days=-1 -> "0 kayıt oluşturuldu", 201).

    `default`, alanın hiç gönderilmemiş olması durumunda uygulanır; çağıranın
    açıkça `null` göndermesi ise hata sayılır (bkz. `ESP_MISSING`).
    """
    if value is ESP_MISSING:
        value = default
    if isinstance(value, bool) or value is None:
        return jsonify({"error": f"{field} sayısal olmalı"}), 400
    try:
        number = int(value)
    except (TypeError, ValueError):
        return jsonify({"error": f"{field} sayısal olmalı"}), 400
    if number < minimum or number > maximum:
        return (
            jsonify({"error": f"{field} {minimum}-{maximum} aralığında olmalı"}),
            400,
        )
    return number


@admin_bp.route("/esp/generate", methods=["POST"])
@user_auth_required
def esp_generate_data():
    """Sahte sensör verisi oluştur (admin only)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    profile = data.get("profile", "normal")

    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400

    days = _coerce_int(data.get("days", ESP_MISSING), 7, "days", DAYS_MIN, DAYS_MAX)
    if isinstance(days, tuple):
        return days
    interval_minutes = _coerce_int(
        data.get("interval_minutes", ESP_MISSING),
        60,
        "interval_minutes",
        INTERVAL_MINUTES_MIN,
        INTERVAL_MINUTES_MAX,
    )
    if isinstance(interval_minutes, tuple):
        return interval_minutes

    # Cihaz var mı kontrol et
    device = db.devices.find_one({"device_id": device_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadı"}), 404

    sensor_types = ["temperature", "humidity", "soil_moisture", "light", "ph", "ec"]
    readings = []
    now = datetime.now(UTC).replace(tzinfo=None)
    # Sahiplik zorunlu: user_id taşımayan kayıtlar GDPR dışa aktarma ve
    # hesap silmede görünmez/silinmez (bkz. api/gdpr.py:70,123).
    owner_id = request.user_id

    total_intervals = int((days * 24 * 60) / interval_minutes)
    for i in range(total_intervals):
        ts = now - timedelta(minutes=i * interval_minutes)
        hour = ts.hour
        reading = {
            "device_id": device_id,
            "user_id": owner_id,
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
            "timestamp": {
                "$gte": datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)
            },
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
