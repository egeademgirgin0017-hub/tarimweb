"""Irrigation katman sözleşmesi: route'lar ince, servis iş kurallarını taşır."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUTES_PATH = ROOT / "app" / "irrigation" / "routes.py"
SERVICE_PATH = ROOT / "app" / "irrigation" / "service.py"

EXPECTED_ENDPOINTS = {
    "create_valve": ("irrigation_bp", "", ("POST",)),
    "list_valves": ("irrigation_bp", "", ("GET",)),
    "get_valve": ("irrigation_bp", "/<valve_id>", ("GET",)),
    "update_valve": ("irrigation_bp", "/<valve_id>", ("PATCH",)),
    "delete_valve": ("irrigation_bp", "/<valve_id>", ("DELETE",)),
    "schedule_irrigation": ("irrigation_bp", "/<valve_id>/schedule", ("POST",)),
    "list_rules": ("irrigation_bp", "/rules", ("GET",)),
    "create_rule": ("irrigation_bp", "/rules", ("POST",)),
    "update_rule": ("irrigation_bp", "/rules/<rule_id>", ("PATCH",)),
    "delete_rule": ("irrigation_bp", "/rules/<rule_id>", ("DELETE",)),
    "create_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules",
        ("POST",),
    ),
    "list_farm_schedules": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules",
        ("GET",),
    ),
    "get_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>",
        ("GET",),
    ),
    "update_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>",
        ("PUT",),
    ),
    "delete_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>",
        ("DELETE",),
    ),
    "start_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/start",
        ("POST",),
    ),
    "stop_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/stop",
        ("POST",),
    ),
    "pause_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/pause",
        ("PATCH",),
    ),
    "resume_farm_schedule": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/resume",
        ("PATCH",),
    ),
    "schedule_execution_history": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/history",
        ("GET",),
    ),
    "schedule_status": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/status",
        ("GET",),
    ),
    "schedule_notify": (
        "irrigation_farm_bp",
        "/farms/<farm_id>/irrigation-schedules/<schedule_id>/notify",
        ("POST",),
    ),
}


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _endpoint_contract() -> dict:
    contract = {}
    for node in _tree(ROUTES_PATH).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if not (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "route"
            ):
                continue
            methods = tuple(
                ast.literal_eval(
                    next(k.value for k in decorator.keywords if k.arg == "methods")
                )
            )
            contract[node.name] = (
                decorator.func.value.id,
                ast.literal_eval(decorator.args[0]),
                methods,
            )
    return contract


def _service_methods() -> set[str]:
    service = next(
        node
        for node in _tree(SERVICE_PATH).body
        if isinstance(node, ast.ClassDef) and node.name == "IrrigationService"
    )
    return {node.name for node in service.body if isinstance(node, ast.FunctionDef)}


class TestIrrigationLayering:
    def test_endpoint_contract_is_preserved(self):
        assert _endpoint_contract() == EXPECTED_ENDPOINTS

    def test_every_endpoint_delegates_to_service(self):
        endpoints = set(EXPECTED_ENDPOINTS)
        assert endpoints == _service_methods()
        for node in _tree(ROUTES_PATH).body:
            if isinstance(node, ast.FunctionDef) and node.name in endpoints:
                assert any(
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and isinstance(child.func.value, ast.Name)
                    and child.func.value.id == "_service"
                    and child.func.attr == node.name
                    for child in ast.walk(node)
                ), f"{node.name} servise delegasyon yapmıyor"

    def test_routes_stay_thin_and_http_only(self):
        source = ROUTES_PATH.read_text(encoding="utf-8")
        assert len(source.splitlines()) <= 300
        assert "db." not in source
        assert "ObjectId" not in source
        assert "request.user_id" in source
        assert "validate_schedule_payload" in source

    def test_service_owns_persistence_without_flask(self):
        source = SERVICE_PATH.read_text(encoding="utf-8")
        assert "db." in source
        assert "flask" not in source
        assert "request" not in source
        assert "jsonify" not in source
