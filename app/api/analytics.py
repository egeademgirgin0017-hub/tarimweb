"""
Analytics API Routes - Smart insights and dashboard data.
"""

from flask import Blueprint
from flask import g
from flask import jsonify
from flask import request

from app.analytics.intelligence import AnalyticsIntelligence
from app.core.auth import token_required

analytics_api_bp = Blueprint("analytics_api", __name__, url_prefix="/api/analytics")


@analytics_api_bp.route("/dashboard", methods=["GET"])
@token_required
def dashboard_summary():
    """Get comprehensive dashboard summary."""
    # Duzeltme (9.44): burada `request.user` okunuyordu. Boyle bir Flask
    # niteligi YOK; `token_required` kullaniciyi `g.current_user` icine
    # yazar. Sonuc: AttributeError -> 500, yani bu uc HICBIR zaman calismadi.
    # Bos/normal kullanici da 500 aliyordu; hata mesaji "AttributeError"
    # oldugu icin yetki hatasi sanilabiliyordu.
    user = g.get("current_user") or {}
    summary = AnalyticsIntelligence.get_dashboard_summary(str(user.get("_id", "")))
    return jsonify(summary)


@analytics_api_bp.route("/farms/<farm_id>/yield-prediction", methods=["GET"])
@token_required
def yield_prediction(farm_id):
    """Get crop yield predictions for a farm."""
    prediction = AnalyticsIntelligence.get_yield_prediction(farm_id)
    return jsonify(prediction)


@analytics_api_bp.route("/farms/<farm_id>/resource-efficiency", methods=["GET"])
@token_required
def resource_efficiency(farm_id):
    """Get water and fertilizer efficiency metrics."""
    days = request.args.get("days", 30, type=int)
    efficiency = AnalyticsIntelligence.get_resource_efficiency(farm_id, days)
    return jsonify(efficiency)


@analytics_api_bp.route("/farms/<farm_id>/sensor-trends", methods=["GET"])
@token_required
def sensor_trends(farm_id):
    """Get sensor reading trends."""
    hours = request.args.get("hours", 24, type=int)
    trends = AnalyticsIntelligence.get_sensor_trends(farm_id, hours)
    return jsonify(trends)


@analytics_api_bp.route("/farms/<farm_id>/cost-analysis", methods=["GET"])
@token_required
def cost_analysis(farm_id):
    """Get cost analysis for a farm."""
    days = request.args.get("days", 90, type=int)
    analysis = AnalyticsIntelligence.get_cost_analysis(farm_id, days)
    return jsonify(analysis)
