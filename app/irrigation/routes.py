"""Authenticated HTTP routes for irrigation resources."""

from functools import wraps

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.irrigation.service import IrrigationService
from app.irrigation.service import validate_schedule_payload

irrigation_bp = Blueprint("irrigation", __name__, url_prefix="/api/irrigation")
irrigation_farm_bp = Blueprint("irrigation_farm", __name__, url_prefix="/api")
_service = IrrigationService()


def _json_result(result):
    payload, status = result
    return (jsonify(payload), status)


def _body():
    return request.get_json(silent=True) or {}


def _payload_validation_guard(f):

    @wraps(f)
    def decorated(*args, **kwargs):
        error = validate_schedule_payload(request.get_json(silent=True) or {})
        if error:
            return (jsonify({"error": error[0]}), error[1])
        return f(*args, **kwargs)

    return decorated


@irrigation_bp.route("", methods=["POST"])
@user_auth_required
def create_valve():
    return _json_result(_service.create_valve(_body(), request.user_id))


@irrigation_bp.route("", methods=["GET"])
@user_auth_required
def list_valves():
    return _json_result(_service.list_valves(request.user_id))


@irrigation_bp.route("/<valve_id>", methods=["GET"])
@user_auth_required
def get_valve(valve_id):
    return _json_result(_service.get_valve(valve_id, request.user_id))


@irrigation_bp.route("/<valve_id>", methods=["PATCH"])
@user_auth_required
def update_valve(valve_id):
    return _json_result(_service.update_valve(valve_id, _body(), request.user_id))


@irrigation_bp.route("/<valve_id>", methods=["DELETE"])
@user_auth_required
def delete_valve(valve_id):
    return _json_result(_service.delete_valve(valve_id, request.user_id))


@irrigation_bp.route("/<valve_id>/schedule", methods=["POST"])
@user_auth_required
def schedule_irrigation(valve_id):
    return _json_result(
        _service.schedule_irrigation(valve_id, _body(), request.user_id)
    )


@irrigation_bp.route("/rules", methods=["GET"])
@user_auth_required
def list_rules():
    return _json_result(_service.list_rules(request.user_id))


@irrigation_bp.route("/rules", methods=["POST"])
@user_auth_required
def create_rule():
    return _json_result(_service.create_rule(_body(), request.user_id))


@irrigation_bp.route("/rules/<rule_id>", methods=["PATCH"])
@user_auth_required
def update_rule(rule_id):
    return _json_result(_service.update_rule(rule_id, _body(), request.user_id))


@irrigation_bp.route("/rules/<rule_id>", methods=["DELETE"])
@user_auth_required
def delete_rule(rule_id):
    return _json_result(_service.delete_rule(rule_id, request.user_id))


@irrigation_farm_bp.route("/farms/<farm_id>/irrigation-schedules", methods=["POST"])
# SIRA ONEMLI: Flask decorator'lari disaridan ice degerlendirir. Once
# asagidaki yazilirsa (@user_auth_required ustte kalir) yetki denetimi
# govde dogrulamasindan SONRA calisir ve kimliksiz+bozuk-govdeli istek
# 401 yerine 400 alir. Yanit kodu degil, daha onemlisi: yetkisiz istemci
# uygulama mantigina hic girmeden once reddedilmelidir.
@user_auth_required
@_payload_validation_guard
def create_farm_schedule(farm_id):
    return _json_result(
        _service.create_farm_schedule(farm_id, _body(), request.user_id)
    )


@irrigation_farm_bp.route("/farms/<farm_id>/irrigation-schedules", methods=["GET"])
@user_auth_required
def list_farm_schedules(farm_id):
    return _json_result(_service.list_farm_schedules(farm_id, request.user_id))


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["GET"]
)
@user_auth_required
def get_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.get_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["PUT"]
)
@user_auth_required
def update_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.update_farm_schedule(farm_id, schedule_id, _body(), request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>", methods=["DELETE"]
)
@user_auth_required
def delete_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.delete_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/start", methods=["POST"]
)
@user_auth_required
def start_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.start_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/stop", methods=["POST"]
)
@user_auth_required
def stop_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.stop_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/pause", methods=["PATCH"]
)
@user_auth_required
def pause_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.pause_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/resume", methods=["PATCH"]
)
@user_auth_required
def resume_farm_schedule(farm_id, schedule_id):
    return _json_result(
        _service.resume_farm_schedule(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/history", methods=["GET"]
)
@user_auth_required
def schedule_execution_history(farm_id, schedule_id):
    return _json_result(
        _service.schedule_execution_history(farm_id, schedule_id, request.user_id)
    )


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/status", methods=["GET"]
)
@user_auth_required
def schedule_status(farm_id, schedule_id):
    return _json_result(_service.schedule_status(farm_id, schedule_id, request.user_id))


@irrigation_farm_bp.route(
    "/farms/<farm_id>/irrigation-schedules/<schedule_id>/notify", methods=["POST"]
)
@user_auth_required
def schedule_notify(farm_id, schedule_id):
    return _json_result(
        _service.schedule_notify(farm_id, schedule_id, _body(), request.user_id)
    )
