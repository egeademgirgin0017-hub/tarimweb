from flask import Blueprint
from flask import g
from flask import jsonify
from flask import request

from app import limiter
from app.core.auth import token_required
from app.services.audit import AuditLogger
from app.services.automation import EventBus
from app.services.automation import automation_engine

automation_bp = Blueprint("automation", __name__, url_prefix="/api/automation")


@automation_bp.route("/rules", methods=["GET"])
@token_required
@limiter.limit("30 per hour")
def get_rules():
    """Otomasyon kurallarını listele"""
    rules = []
    for rule in automation_engine.rules:
        rules.append(
            {
                "name": rule.name,
                "enabled": rule.enabled,
                "last_triggered": (
                    rule.last_triggered.isoformat() if rule.last_triggered else None
                ),
            }
        )

    return jsonify({"rules": rules})


@automation_bp.route("/rules/<rule_name>/enable", methods=["POST"])
@token_required
@limiter.limit("10 per hour")
def enable_rule(rule_name):
    """Kuralı etkinleştir"""
    for rule in automation_engine.rules:
        if rule.name == rule_name:
            rule.enabled = True

            AuditLogger.log(
                action="automation_rule_enabled",
                user_id=str(g.current_user["_id"]),
                resource_type="automation_rule",
                resource_id=rule_name,
            )

            return jsonify({"message": f"Rule '{rule_name}' enabled"})

    return jsonify({"error": "Rule not found"}), 404


@automation_bp.route("/rules/<rule_name>/disable", methods=["POST"])
@token_required
@limiter.limit("10 per hour")
def disable_rule(rule_name):
    """Kuralı devre dışı bırak"""
    for rule in automation_engine.rules:
        if rule.name == rule_name:
            rule.enabled = False

            AuditLogger.log(
                action="automation_rule_disabled",
                user_id=str(g.current_user["_id"]),
                resource_type="automation_rule",
                resource_id=rule_name,
            )

            return jsonify({"message": f"Rule '{rule_name}' disabled"})

    return jsonify({"error": "Rule not found"}), 404


@automation_bp.route("/rules", methods=["POST"])
@token_required
@limiter.limit("10 per hour")
def create_rule():
    """Özel kural oluştur"""
    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body required"}), 400

    name = data.get("name")
    condition_type = data.get("condition_type")
    threshold = data.get("threshold")
    action_type = data.get("action_type")
    _action_params = data.get("action_params", {})

    if not name or not condition_type or threshold is None:
        return (
            jsonify({"error": "name, condition_type, and threshold are required"}),
            400,
        )

    # Condition ve action oluştur
    conditions = {
        "moisture_low": lambda d: d.get("moisture", 100) < threshold,
        "temperature_high": lambda d: d.get("temperature", 0) > threshold,
        "temperature_low": lambda d: d.get("temperature", 100) < threshold,
        "humidity_low": lambda d: d.get("humidity", 100) < threshold,
        "sensor_offline": lambda d: d.get("minutes_since_update", 0) > threshold,
    }

    actions = {
        "start_irrigation": lambda d: automation_engine._trigger_irrigation(
            d, f"Auto: {name}"
        ),
        "send_alert": lambda d: automation_engine._send_alert(d, f"Alert: {name}"),
        "send_notification": lambda d: automation_engine._send_notification(
            d, f"Notification: {name}"
        ),
    }

    condition = conditions.get(condition_type)
    action = actions.get(action_type)

    if not condition:
        return (
            jsonify(
                {
                    "error": f"Invalid condition_type. Choose from: {list(conditions.keys())}"
                }
            ),
            400,
        )
    if not action:
        return (
            jsonify(
                {"error": f"Invalid action_type. Choose from: {list(actions.keys())}"}
            ),
            400,
        )

    automation_engine.add_rule(name, condition, action, params=_action_params)

    AuditLogger.log(
        action="automation_rule_created",
        user_id=str(g.current_user["_id"]),
        resource_type="automation_rule",
        resource_id=name,
        details={
            "condition_type": condition_type,
            "threshold": threshold,
            "action_type": action_type,
            "action_params": _action_params,
        },
    )

    return jsonify({"message": f"Rule '{name}' created"}), 201


@automation_bp.route("/events", methods=["POST"])
@token_required
@limiter.limit("100 per hour")
def emit_event():
    """Event tetikle (IoT verileri için)"""
    data = request.get_json()

    if not data:
        return jsonify({"error": "Request body required"}), 400

    event_name = data.get("event")
    event_data = data.get("data", {})

    if not event_name:
        return jsonify({"error": "event is required"}), 400

    # Event tetikle
    EventBus.emit(event_name, event_data)

    return jsonify({"message": f"Event '{event_name}' emitted"})


@automation_bp.route("/events/history", methods=["GET"])
@token_required
@limiter.limit("30 per hour")
def get_event_history():
    """Event geçmişini getir"""
    from app.database import db

    _user_id = str(g.current_user["_id"])
    limit = request.args.get("limit", 50, type=int)

    # Kullanıcının event'leri (audit logs'dan) — _user_id kullanimi
    events = list(
        db.audit_logs.find(
            {
                "user_id": _user_id,
                "action": {"$regex": "^automation_|^alert_|^irrigation_"},
            }
        )
        .sort("timestamp", -1)
        .limit(limit)
    )

    # ObjectId'leri string'e çevir
    for event in events:
        event["_id"] = str(event["_id"])
        event["user_id"] = str(event["user_id"])

    return jsonify({"events": events})
