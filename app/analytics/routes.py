from flask import Blueprint, request, jsonify, g
from app.core.auth import token_required
from app.services.analytics import AnalyticsService
from app.services.audit import AuditLogger
from app import limiter

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")


@analytics_bp.route("/user/activity", methods=["GET"])
@token_required
@limiter.limit("30 per hour")
def get_user_activity():
    """Kullanıcı aktivite özeti"""
    user_id = str(g.current_user["_id"])
    days = request.args.get("days", 30, type=int)
    
    # Maksimum 90 gün
    days = min(days, 90)
    
    activity = AnalyticsService.get_user_activity(user_id, days)
    
    AuditLogger.log(
        action="analytics_view",
        user_id=user_id,
        resource_type="analytics",
        details={"type": "user_activity", "days": days}
    )
    
    return jsonify(activity)


@analytics_bp.route("/farm/<farm_id>", methods=["GET"])
@token_required
@limiter.limit("60 per hour")
def get_farm_analytics(farm_id):
    """Çiftlik analitikleri"""
    user_id = str(g.current_user["_id"])
    metric = request.args.get("metric", "all")
    
    # Geçerli metric'ler
    valid_metrics = ["all", "sensors", "irrigation", "yield"]
    if metric not in valid_metrics:
        return jsonify({"error": f"Invalid metric. Choose from: {valid_metrics}"}), 400
    
    # Çiftlik erişim kontrolü
    from app.database import db
    farm = db.farms.find_one({
        "_id": __import__("bson").ObjectId(farm_id),
        "owner_id": g.current_user["_id"]
    })
    
    if not farm:
        return jsonify({"error": "Farm not found or access denied"}), 404
    
    analytics = AnalyticsService.get_farm_analytics(farm_id, metric)
    
    AuditLogger.log(
        action="analytics_view",
        user_id=user_id,
        resource_type="farm",
        resource_id=farm_id,
        details={"metric": metric}
    )
    
    return jsonify(analytics)


@analytics_bp.route("/farm/<farm_id>/timeseries", methods=["GET"])
@token_required
@limiter.limit("30 per hour")
def get_time_series(farm_id):
    """Time-series veri"""
    from datetime import datetime, timedelta
    
    user_id = str(g.current_user["_id"])
    
    # Parametreler
    field = request.args.get("field", "value")
    interval = request.args.get("interval", "day")
    days = request.args.get("days", 30, type=int)
    
    # Geçerli interval'ler
    valid_intervals = ["hour", "day", "week", "month"]
    if interval not in valid_intervals:
        return jsonify({"error": f"Invalid interval. Choose from: {valid_intervals}"}), 400
    
    # Tarih aralığı
    end_date = datetime.now()
    start_date = end_date - timedelta(days=min(days, 365))
    
    # Veritabanı sorgusu
    data = AnalyticsService.get_time_series_data(
        collection="sensor_data",
        field=field,
        start_date=start_date,
        end_date=end_date,
        interval=interval,
        filters={"farm_id": __import__("bson").ObjectId(farm_id)}
    )
    
    return jsonify({
        "field": field,
        "interval": interval,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "data_points": len(data),
        "data": data
    })


@analytics_bp.route("/report", methods=["POST"])
@token_required
@limiter.limit("5 per hour")
def generate_report():
    """Özel rapor oluştur"""
    user_id = str(g.current_user["_id"])
    data = request.get_json(silent=True) or {}
    
    report_type = data.get("type", "summary")
    
    # Geçerli rapor tipleri
    valid_types = ["summary", "detailed", "export"]
    if report_type not in valid_types:
        return jsonify({"error": f"Invalid report type. Choose from: {valid_types}"}), 400
    
    report = AnalyticsService.generate_report(user_id, report_type)
    
    AuditLogger.log(
        action="report_generated",
        user_id=user_id,
        resource_type="report",
        details={"report_type": report_type}
    )
    
    return jsonify(report)


@analytics_bp.route("/dashboard", methods=["GET"])
@token_required
@limiter.limit("60 per hour")
def get_dashboard():
    """Dashboard özeti"""
    user_id = str(g.current_user["_id"])
    from app.database import db
    
    # Kullanıcının çiftlikleri
    farms = list(db.farms.find({"owner_id": g.current_user["_id"]}))
    
    dashboard = {
        "user_id": user_id,
        "farm_count": len(farms),
        "farms": []
    }
    
    for farm in farms:
        farm_summary = {
            "farm_id": str(farm["_id"]),
            "farm_name": farm.get("name", "Unknown"),
            "field_count": db.fields.count_documents({"farm_id": farm["_id"]}),
            "device_count": db.devices.count_documents({"farm_id": farm["_id"]}),
            "active_alerts": db.alerts.count_documents({
                "farm_id": farm["_id"],
                "status": "active"
            })
        }
        dashboard["farms"].append(farm_summary)
    
    return jsonify(dashboard)
