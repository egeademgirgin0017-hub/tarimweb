"""
Monitoring ve İzleme Servisi
=============================
Sistem izleme ve metrikler.
"""

from flask import Blueprint, jsonify, request
from app.core.security import user_auth_required
from app.database import db
from datetime import datetime, timedelta

monitoring_bp = Blueprint("monitoring", __name__, url_prefix="/api/monitoring")


@monitoring_bp.route("/system", methods=["GET"])
@user_auth_required
def get_system_status():
    """Sistem durumu."""
    try:
        # Veritabanı durumu
        try:
            db.command("ping")
            db_status = "healthy"
        except Exception:
            db_status = "unhealthy"
        
        # Redis durumu
        try:
            from app.services.cache import cache
            cache.ping()
            redis_status = "healthy"
        except Exception:
            redis_status = "unhealthy"
        
        status = {
            "status": "healthy" if db_status == "healthy" else "degraded",
            "database": db_status,
            "redis": redis_status,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        return jsonify(status), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@monitoring_bp.route("/metrics", methods=["GET"])
@user_auth_required
def get_metrics():
    """Sistem metrikleri."""
    try:
        # Kullanıcı istatistikleri
        user_id = request.user_id
        
        metrics = {
            "user_id": user_id,
            "farms_count": db.farms.count_documents({"user_id": user_id}),
            "devices_count": db.devices.count_documents({"user_id": user_id}),
            "sensor_readings_24h": db.sensor_readings.count_documents({
                "user_id": user_id,
                "timestamp": {"$gte": datetime.utcnow() - timedelta(hours=24)}
            }),
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        return jsonify(metrics), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@monitoring_bp.route("/alerts", methods=["GET"])
@user_auth_required
def get_alerts():
        """Sistem uyarıları."""
        try:
            alerts = list(db.alerts.find({
                "user_id": request.user_id,
                "resolved": False
            }).sort("timestamp", -1).limit(20))
            
            for alert in alerts:
                alert["_id"] = str(alert["_id"])
                if "timestamp" in alert:
                    alert["timestamp"] = alert["timestamp"].isoformat()
            
            return jsonify({"alerts": alerts, "count": len(alerts)}), 200
        except Exception as e:
            return jsonify({"error": str(e)}), 500


@monitoring_bp.route("/alerts/<alert_id>/resolve", methods=["POST"])
@user_auth_required
def resolve_alert(alert_id):
    """Uyarıyı çözüldü olarak işaretle."""
    from bson import ObjectId
    
    try:
        db.alerts.update_one(
            {"_id": ObjectId(alert_id), "user_id": request.user_id},
            {"$set": {"resolved": True, "resolved_at": datetime.utcnow()}}
        )
        
        return jsonify({"message": "Uyarı çözüldü"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
