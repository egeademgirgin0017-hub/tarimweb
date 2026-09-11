"""
Analitik ve İstatistik Servisi
================================
Detaylı analitik ve istatistikler.
"""

from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from app.core.security import user_auth_required
from app.database import db

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")


@analytics_bp.route("/dashboard", methods=["GET"])
@user_auth_required
def get_dashboard_analytics():
    """Dashboard analitik verileri."""
    try:
        user_id = request.user_id

        # Temel istatistikler
        farms_count = db.farms.count_documents({"user_id": user_id})
        fields_count = db.fields.count_documents({"user_id": user_id})
        devices_count = db.devices.count_documents({"user_id": user_id})
        crops_count = db.crops.count_documents({"user_id": user_id})

        # Son 30 günlük sensör verileri
        since = datetime.utcnow() - timedelta(days=30)

        pipeline = [
            {"$match": {"user_id": user_id, "timestamp": {"$gte": since}}},
            {
                "$group": {
                    "_id": None,
                    "avg_temperature": {"$avg": "$temperature"},
                    "avg_humidity": {"$avg": "$humidity"},
                    "avg_soil_moisture": {"$avg": "$soil_moisture"},
                    "total_readings": {"$sum": 1},
                }
            },
        ]

        sensor_stats = list(db.sensor_readings.aggregate(pipeline))

        dashboard = {
            "totals": {
                "farms": farms_count,
                "fields": fields_count,
                "devices": devices_count,
                "crops": crops_count,
            },
            "sensor_stats": sensor_stats[0] if sensor_stats else {},
            "timestamp": datetime.utcnow().isoformat(),
        }

        return jsonify(dashboard), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@analytics_bp.route("/farm/<farm_id>", methods=["GET"])
@user_auth_required
def get_farm_analytics(farm_id):
    """Çiftlik analitik verileri."""
    try:
        farm = db.farms.find_one({"_id": __import__("bson").ObjectId(farm_id)})
        if not farm:
            return jsonify({"error": "Çiftlik bulunamadı"}), 404

        # Çiftlik istatistikleri
        fields_count = db.fields.count_documents({"farm_id": farm_id})
        devices_count = db.devices.count_documents({"farm_id": farm_id})
        crops_count = db.crops.count_documents({"farm_id": farm_id})

        analytics = {
            "farm_id": farm_id,
            "farm_name": farm.get("name"),
            "statistics": {
                "fields": fields_count,
                "devices": devices_count,
                "crops": crops_count,
            },
            "timestamp": datetime.utcnow().isoformat(),
        }

        return jsonify(analytics), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@analytics_bp.route("/crop-yield", methods=["GET"])
@user_auth_required
def get_crop_yield_analytics():
    """Mahsul verim analitikleri."""
    try:
        pipeline = [
            {"$match": {"user_id": request.user_id}},
            {
                "$group": {
                    "_id": "$name",
                    "total_area": {"$sum": "$area_hectares"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"total_area": -1}},
        ]

        results = list(db.crops.aggregate(pipeline))

        return jsonify({"crop_yield": results}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@analytics_bp.route("/water-usage", methods=["GET"])
@user_auth_required
def get_water_usage():
    """Kullanım analitikleri."""
    try:
        days = min(int(request.args.get("days", 30)), 365)
        since = datetime.utcnow() - timedelta(days=days)

        pipeline = [
            {"$match": {"user_id": request.user_id, "created_at": {"$gte": since}}},
            {
                "$group": {
                    "_id": None,
                    "total_duration_minutes": {"$sum": "$duration_minutes"},
                    "total_sessions": {"$sum": 1},
                }
            },
        ]

        results = list(db.irrigation_schedules.aggregate(pipeline))

        return jsonify({"water_usage": results[0] if results else {}}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
