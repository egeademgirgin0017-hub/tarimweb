"""
TOPRAK - Blueprint Registration Module
Tüm blueprint'leri kaydeden merkezi modül.
"""

from flask import Flask


def register_blueprints(app: Flask) -> None:
    """Tüm blueprint'leri uygular."""
    # Core blueprints
    from app.admin import admin_bp
    from app.admin.web import admin_web_bp
    from app.analytics import analytics_bp
    from app.api.alert_routes import bp as alert_routes_bp
    from app.api.items_routes import items_bp
    from app.api.analytics import analytics_api_bp
    from app.api.backup import backup_bp
    from app.api.device_routes import bp as device_routes_bp
    from app.api.docs import docs_bp
    from app.api.gdpr import gdpr_bp
    from app.api.routes import api_bp
    from app.api.sensor_routes import bp as sensor_routes_bp
    from app.api.notification_send import notification_send_bp
    from app.api.sensor_simulator import bp as sensor_simulator_bp
    from app.api.fertilizer_recommendation import bp as fertilizer_bp
    from app.api.crop_rotation import bp as crop_rotation_bp
    from app.api.harvest_predictor import bp as harvest_predictor_bp
    from app.api.smart_irrigation import smart_irrigation_bp
    from app.api.system import system_bp
    from app.api.websocket_stats import ws_stats_bp
    from app.authentication.routes import auth_bp
    from app.automation.routes import automation_bp
    from app.compare import compare_bp
    from app.crops.routes import crops_bp
    from app.devices.routes import devices_bp
    from app.devices.routes import farm_devices_bp
    from app.excel_export.routes import excel_export_bp
    from app.export import export_bp
    from app.farms.routes import farms_bp
    from app.fields import fields_bp
    from app.images import images_bp
    from app.iot.routes import device_bp
    from app.iot.routes import ota_bp
    from app.iot.routes import sensor_bp
    from app.irrigation.routes import irrigation_bp
    from app.irrigation.routes import irrigation_farm_bp
    from app.map import map_bp
    from app.map.service import map_service_bp
    from app.ml.predictions import ml_predictions_bp
    from app.ml.routes import ml_bp
    from app.monitoring.routes import health_bp
    from app.monitoring.routes import monitoring_bp
    from app.api.notification_settings import bp as notification_settings_bp
    from app.api.soil_routes import soil_bp
    from app.notifications import notifications_bp
    from app.push import push_bp
    from app.reports.routes import reports_bp
    from app.search import search_bp
    from app.sensors.routes import sensors_bp
    from app.users.routes import users_bp
    from app.utilities.routes import utilities_bp
    from app.weather import weather_bp

    # Register all blueprints
    # Kanonik izleme yolu /api/monitoring/*; prefix olmadan kayit public
    # /health, /health/detailed ve /metrics route'larini golgeliyordu.
    app.register_blueprint(monitoring_bp, url_prefix="/api/monitoring")
    app.register_blueprint(health_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(farms_bp)
    app.register_blueprint(fields_bp)
    app.register_blueprint(crops_bp)
    app.register_blueprint(devices_bp)
    app.register_blueprint(farm_devices_bp)
    app.register_blueprint(sensors_bp)
    app.register_blueprint(irrigation_bp)
    app.register_blueprint(irrigation_farm_bp)
    app.register_blueprint(notification_settings_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(weather_bp)
    app.register_blueprint(images_bp)
    app.register_blueprint(device_bp)
    app.register_blueprint(sensor_bp)
    app.register_blueprint(ota_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(notification_send_bp)
    app.register_blueprint(analytics_api_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(compare_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(admin_web_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(excel_export_bp)
    app.register_blueprint(ml_bp)
    app.register_blueprint(ml_predictions_bp)
    app.register_blueprint(map_bp)
    app.register_blueprint(map_service_bp)
    app.register_blueprint(push_bp)
    app.register_blueprint(automation_bp)
    app.register_blueprint(backup_bp)
    app.register_blueprint(docs_bp)
    app.register_blueprint(gdpr_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(alert_routes_bp)
    app.register_blueprint(soil_bp)
    app.register_blueprint(device_routes_bp)
    app.register_blueprint(sensor_routes_bp)
    app.register_blueprint(sensor_simulator_bp)
    app.register_blueprint(ws_stats_bp)
    app.register_blueprint(smart_irrigation_bp)
    app.register_blueprint(fertilizer_bp)
    app.register_blueprint(crop_rotation_bp)
    app.register_blueprint(harvest_predictor_bp)
    app.register_blueprint(utilities_bp)

    # Cihaz haberleşme uçları (`/api/iot/measurements`, `/events/critical`,
    # `/sync`, `/devices/<id>/status|sky-history`). 9.33: bu blueprint
    # **tanımlıydı ama hiçbir yerde kayıtlı değildi** → o 6 uc Flask 404
    # döndürüyordu, yani hiç çalışmamıştı. 9.20'de IoT haberleşmesi
    # kanonik okuma şemasına bağlandı (bkz. comms_api._write_canonical_reading);
    # kayıt unutulduğu için bu düzeltme üretimde hiç görünmemişti.
    from app.iot.comms_api import iot_bp as iot_comms_bp

    app.register_blueprint(iot_comms_bp)

    # Hava durumu geçmişi (`/api/weather/history`). 9.33: `weather/routes.py`
    # current/forecast'u veriyor ama **history** ucu yalnız burada ve
    # blueprint kayıtsızdı → 404.
    from app.weather.api import weather_api_bp

    app.register_blueprint(weather_api_bp)

    # Email şablonu endpoint'leri
    try:
        from app.email_templates.routes import email_bp as _email_bp

        app.register_blueprint(_email_bp)
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError) as exc:
        app.logger.warning("email_bp kayitli olamadi: %s", exc)

    # AI blueprints - centralized registration via ai.routes
    from ai.routes import ai_bp
    app.register_blueprint(ai_bp)

    # AI Dashboard blueprint (disabled - using centralized routes)
    # try:
    #     from ai.api.dashboard import dashboard_bp as ai_dashboard_bp
    #     app.register_blueprint(ai_dashboard_bp)
    # except (ImportError, AttributeError, RuntimeError, TypeError, ValueError) as exc:
    #     app.logger.error("AI Dashboard blueprint kayitli olamadi: %s", exc)

    # AI Verim Tahmini - centralized routes (disabled)
    # try:
    #     from ai.api.yield_prediction import yield_prediction_bp as ai_yield_bp
    #     app.register_blueprint(ai_yield_bp)
    # except
    #     app.logger.error("AI Verim Tahmini blueprint kayitli olamadi: %s", exc)

    # AI Bildirim Merkezi - centralized routes (disabled)
    # try:
    #     from ai.api.notifications import notifications_bp as ai_notifications_bp
    #     app.register_blueprint(ai_notifications_bp)
    # except
    #     #     app.logger.error("AI Bildirim Merkezi blueprint kayitli olamadi: %s", exc)

    # AI Chat - centralized routes (enabled via ai.routes)
    # try:
    #     from ai.api.chat import register_chat_blueprint as _register_chat
    #     _register_chat(app)
    # except
    #     #     app.logger.error("AI Chat blueprint kayitli olamadi: %s", exc)

    # ── PWA: manifest + service worker ────────────────────────
    # Not: /manifest.json ve /sw.js route'lari app/__init__.py icinde tek
    # tanim olarak servis edilir (once frontend/static, yoksa mobile/).
    # Burada ikinci bir tanim yapilmaz — endpoint adi cakisiyor.


