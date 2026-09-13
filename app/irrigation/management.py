"""
Sulama Yönetim Sistemi
========================
Sulama programları ve kontrol.
"""

from datetime import UTC, datetime, timedelta

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request

from app.core.security import user_auth_required
from app.database import db

irrigation_management_bp = Blueprint("irrigation_management", __name__, url_prefix="/api/irrigation")


@irrigation_management_bp.route("/schedules", methods=["GET"])
@user_auth_required
def list_schedules():
    """Sulama programlarını listele."""
    try:
        user_id = request.user_id
        field_id = request.args.get("field_id")

        query = {"user_id": user_id}
        if field_id:
            query["field_id"] = field_id

        schedules = list(db.irrigation_schedules.find(query).sort("start_time", -1))

        for s in schedules:
            s["_id"] = str(s["_id"])
            if "start_time" in s:
                s["start_time"] = s["start_time"].isoformat()
            if "created_at" in s:
                s["created_at"] = s["created_at"].isoformat()

        return jsonify({"schedules": schedules, "count": len(schedules)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@irrigation_management_bp.route("/schedules", methods=["POST"])
@user_auth_required
def create_schedule():
    """Yeni sulama programı oluştur."""
    try:
        data = request.get_json()

        schedule = {
            "user_id": request.user_id,
            "field_id": data.get("field_id"),
            "start_time": (
                datetime.fromisoformat(data["start_time"])
                if data.get("start_time")
                else datetime.now(UTC).replace(tzinfo=None)
            ),
            "duration_minutes": data.get("duration_minutes", 30),
            "zones": data.get("zones", []),
            "status": "scheduled",
            "created_at": datetime.now(UTC).replace(tzinfo=None),
        }

        result = db.irrigation_schedules.insert_one(schedule)
        schedule["_id"] = str(result.inserted_id)

        return jsonify({"message": "Program oluşturuldu", "schedule": schedule}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@irrigation_management_bp.route("/schedules/<schedule_id>/start", methods=["POST"])
@user_auth_required
def start_irrigation(schedule_id):
    """Sulamayı başlat."""
    try:
        oid = ObjectId(schedule_id)

        result = db.irrigation_schedules.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": {"status": "running", "started_at": datetime.now(UTC).replace(tzinfo=None)}},
        )

        if result.matched_count == 0:
            return jsonify({"error": "Program bulunamadı"}), 404

        return jsonify({"message": "Sulama başlatıldı"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@irrigation_management_bp.route("/schedules/<schedule_id>/stop", methods=["POST"])
@user_auth_required
def stop_irrigation(schedule_id):
    """Sulamayı durdur."""
    try:
        oid = ObjectId(schedule_id)

        result = db.irrigation_schedules.update_one(
            {"_id": oid, "user_id": request.user_id},
            {"$set": {"status": "completed", "completed_at": datetime.now(UTC).replace(tzinfo=None)}},
        )

        if result.matched_count == 0:
            return jsonify({"error": "Program bulunamadı"}), 404

        return jsonify({"message": "Sulama durduruldu"}), 200
    except (InvalidId, Exception) as e:
        return jsonify({"error": str(e)}), 500


@irrigation_management_bp.route("/history", methods=["GET"])
@user_auth_required
def get_irrigation_history():
    """Sulama geçmişi."""
    try:
        user_id = request.user_id
        days = min(int(request.args.get("days", 30)), 365)
        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        history = list(
            db.irrigation_schedules.find({"user_id": user_id, "created_at": {"$gte": since}}).sort("created_at", -1)
        )

        for h in history:
            h["_id"] = str(h["_id"])
            if "start_time" in h:
                h["start_time"] = h["start_time"].isoformat()
            if "created_at" in h:
                h["created_at"] = h["created_at"].isoformat()

        return jsonify({"history": history, "count": len(history)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@irrigation_management_bp.route("/stats", methods=["GET"])
@user_auth_required
def get_irrigation_stats():
    """Sulama istatistikleri — toplam su kullanımı, süre, tasarruf."""
    try:
        user_id = request.user_id
        days = min(int(request.args.get("days", 30)), 365)
        since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

        pipeline = [
            {"$match": {"user_id": user_id, "created_at": {"$gte": since}}},
            {
                "$group": {
                    "_id": None,
                    "total_runs": {"$sum": 1},
                    "total_duration_min": {"$sum": {"$ifNull": ["$duration_min", 0]}},
                    "avg_duration_min": {"$avg": {"$ifNull": ["$duration_min", 0]}},
                    "completed": {"$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}},
                    "water_liters": {"$sum": {"$ifNull": ["$water_liters", 0]}},
                }
            },
        ]
        result = list(db.irrigation_schedules.aggregate(pipeline))
        stats = (
            result[0]
            if result
            else {
                "total_runs": 0,
                "total_duration_min": 0,
                "avg_duration_min": 0,
                "completed": 0,
                "water_liters": 0,
            }
        )
        stats.pop("_id", None)

        # Hesaplanan metrikler
        stats["efficiency"] = round(stats["completed"] / max(stats["total_runs"], 1) * 100, 1)
        stats["period_days"] = days

        return jsonify({"stats": stats}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
