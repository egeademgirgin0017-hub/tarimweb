"""Authenticated HTTP routes for user and farm-scoped devices."""

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.devices.service import DeviceService

devices_bp = Blueprint("devices", __name__, url_prefix="/api/devices")
farm_devices_bp = Blueprint("farm_devices", __name__, url_prefix="/api/farms")
_device_service = DeviceService()


def _json_result(result):
    payload, status = result
    return jsonify(payload), status


def _body():
    return request.get_json(silent=True) or {}


def _nearby_data():
    return request.get_json(silent=True) or dict(request.args)


@devices_bp.route("/register", methods=["POST"])
@user_auth_required
def register_device():
    return _json_result(_device_service.register_device(_body(), request.user_id))


@devices_bp.route("", methods=["GET"])
@user_auth_required
def list_devices():
    return _json_result(_device_service.list_devices(request.user_id))


@devices_bp.route("/<device_id>", methods=["GET"])
@user_auth_required
def get_device(device_id):
    return _json_result(_device_service.get_device(device_id, request.user_id))


@devices_bp.route("/<device_id>", methods=["PATCH"])
@user_auth_required
def update_device(device_id):
    return _json_result(
        _device_service.update_device(device_id, _body(), request.user_id)
    )


@devices_bp.route("/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_device(device_id):
    return _json_result(_device_service.delete_device(device_id, request.user_id))


@devices_bp.route("/<device_id>/stats", methods=["GET"])
@user_auth_required
def device_stats(device_id):
    return _json_result(_device_service.device_stats(device_id, request.user_id))


@devices_bp.route("/<device_id>/farm", methods=["PATCH"])
@user_auth_required
def reassign_device_farm(device_id):
    return _json_result(
        _device_service.reassign_device_farm(device_id, _body(), request.user_id)
    )


@devices_bp.route("/<device_id>/farm", methods=["DELETE"])
@user_auth_required
def unassign_device_farm(device_id):
    return _json_result(
        _device_service.unassign_device_farm(device_id, request.user_id)
    )


@devices_bp.route("/<device_id>/status", methods=["PATCH"])
@user_auth_required
def update_device_status(device_id):
    return _json_result(
        _device_service.update_device_status(device_id, _body(), request.user_id)
    )


@devices_bp.route("/<device_id>/status", methods=["GET"])
@user_auth_required
def get_device_status(device_id):
    return _json_result(_device_service.get_device_status(device_id, request.user_id))


@devices_bp.route("/<device_id>/status-history", methods=["GET"])
@user_auth_required
def get_device_status_history(device_id):
    return _json_result(
        _device_service.get_device_status_history(device_id, request.user_id)
    )


@devices_bp.route("/<device_id>/health", methods=["GET"])
@user_auth_required
def device_health(device_id):
    return _json_result(_device_service.device_health(device_id, request.user_id))


@farm_devices_bp.route("/<farm_id>/devices", methods=["POST"])
@user_auth_required
def create_farm_device(farm_id):
    return _json_result(
        _device_service.create_farm_device(farm_id, _body(), request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices", methods=["GET"])
@user_auth_required
def list_farm_devices(farm_id):
    return _json_result(_device_service.list_farm_devices(farm_id, request.user_id))


@farm_devices_bp.route("/<farm_id>/devices/<device_id>", methods=["DELETE"])
@user_auth_required
def delete_farm_device(farm_id, device_id):
    return _json_result(
        _device_service.delete_farm_device(farm_id, device_id, request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>/location", methods=["PATCH"])
@user_auth_required
def update_farm_device_location(farm_id, device_id):
    return _json_result(
        _device_service.update_farm_device_location(
            farm_id, device_id, _body(), request.user_id
        )
    )


@farm_devices_bp.route("/<farm_id>/devices/nearby", methods=["GET"])
@user_auth_required
def nearby_farm_devices(farm_id):
    return _json_result(
        _device_service.nearby_farm_devices(farm_id, _nearby_data(), request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>", methods=["GET"])
@user_auth_required
def get_farm_device(farm_id, device_id):
    return _json_result(
        _device_service.get_farm_device(farm_id, device_id, request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>", methods=["PUT"])
@user_auth_required
def update_farm_device(farm_id, device_id):
    return _json_result(
        _device_service.update_farm_device(farm_id, device_id, _body(), request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>/health", methods=["GET"])
@user_auth_required
def farm_device_health(farm_id, device_id):
    return _json_result(
        _device_service.farm_device_health(farm_id, device_id, request.user_id)
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>/reading", methods=["POST"])
@user_auth_required
def add_farm_device_reading(farm_id, device_id):
    return _json_result(
        _device_service.add_farm_device_reading(
            farm_id, device_id, _body(), request.user_id
        )
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>/status", methods=["PATCH"])
@user_auth_required
def update_farm_device_status(farm_id, device_id):
    return _json_result(
        _device_service.update_farm_device_status(
            farm_id, device_id, _body(), request.user_id
        )
    )


@farm_devices_bp.route("/<farm_id>/devices/<device_id>/status-history", methods=["GET"])
@user_auth_required
def get_farm_device_status_history(farm_id, device_id):
    return _json_result(
        _device_service.get_farm_device_status_history(
            farm_id, device_id, request.user_id
        )
    )
