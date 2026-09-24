"""Cihaz katmanı sözleşmesi: HTTP route'ları ince, iş kuralları servis katmanında."""

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ROUTES_PATH = PROJECT_ROOT / "app" / "devices" / "routes.py"
SERVICE_PATH = PROJECT_ROOT / "app" / "devices" / "service.py"

EXPECTED_ENDPOINTS = {
    "register_device": ("/api/devices", "/register", ("POST",)),
    "list_devices": ("/api/devices", "", ("GET",)),
    "get_device": ("/api/devices", "/<device_id>", ("GET",)),
    "update_device": ("/api/devices", "/<device_id>", ("PATCH",)),
    "delete_device": ("/api/devices", "/<device_id>", ("DELETE",)),
    "device_stats": ("/api/devices", "/<device_id>/stats", ("GET",)),
    "reassign_device_farm": ("/api/devices", "/<device_id>/farm", ("PATCH",)),
    "unassign_device_farm": ("/api/devices", "/<device_id>/farm", ("DELETE",)),
    "update_device_status": ("/api/devices", "/<device_id>/status", ("PATCH",)),
    "get_device_status": ("/api/devices", "/<device_id>/status", ("GET",)),
    "get_device_status_history": (
        "/api/devices",
        "/<device_id>/status-history",
        ("GET",),
    ),
    "device_health": ("/api/devices", "/<device_id>/health", ("GET",)),
    "create_farm_device": ("/api/farms", "/<farm_id>/devices", ("POST",)),
    "list_farm_devices": ("/api/farms", "/<farm_id>/devices", ("GET",)),
    "delete_farm_device": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>",
        ("DELETE",),
    ),
    "update_farm_device_location": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>/location",
        ("PATCH",),
    ),
    "nearby_farm_devices": (
        "/api/farms",
        "/<farm_id>/devices/nearby",
        ("GET",),
    ),
    "get_farm_device": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>",
        ("GET",),
    ),
    "update_farm_device": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>",
        ("PUT",),
    ),
    "farm_device_health": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>/health",
        ("GET",),
    ),
    "add_farm_device_reading": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>/reading",
        ("POST",),
    ),
    "update_farm_device_status": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>/status",
        ("PATCH",),
    ),
    "get_farm_device_status_history": (
        "/api/farms",
        "/<farm_id>/devices/<device_id>/status-history",
        ("GET",),
    ),
}


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _endpoint_contract(tree: ast.Module) -> dict[str, tuple[str, str, tuple[str, ...]]]:
    contract = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if not (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "route"
            ):
                continue
            blueprint = decorator.func.value.id
            prefix = "/api/devices" if blueprint == "devices_bp" else "/api/farms"
            path = ast.literal_eval(decorator.args[0])
            methods = tuple(
                ast.literal_eval(
                    next(
                        keyword.value
                        for keyword in decorator.keywords
                        if keyword.arg == "methods"
                    )
                )
            )
            contract[node.name] = (prefix, path, methods)
    return contract


def _service_methods(tree: ast.Module) -> set[str]:
    service = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "DeviceService"
    )
    return {node.name for node in service.body if isinstance(node, ast.FunctionDef)}


class TestDeviceLayering:
    def test_endpoint_contract_is_preserved(self):
        assert _endpoint_contract(_tree(ROUTES_PATH)) == EXPECTED_ENDPOINTS

    def test_every_endpoint_delegates_to_device_service(self):
        route_tree = _tree(ROUTES_PATH)
        endpoints = set(EXPECTED_ENDPOINTS)
        service_methods = _service_methods(_tree(SERVICE_PATH))

        assert endpoints == service_methods
        for node in route_tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in endpoints:
                assert any(
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and isinstance(child.func.value, ast.Name)
                    and child.func.value.id == "_device_service"
                    and child.func.attr == node.name
                    for child in ast.walk(node)
                )

    def test_routes_stay_thin_and_http_only(self):
        source = ROUTES_PATH.read_text(encoding="utf-8")
        tree = _tree(ROUTES_PATH)

        assert len(source.splitlines()) <= 300
        assert "db." not in source
        assert "ObjectId" not in source
        assert "request.user_id" in source  # Auth bağlamı route katmanında kalır.
        assert any(
            isinstance(node, ast.ImportFrom) and node.module == "flask"
            for node in tree.body
        )

    def test_service_owns_persistence_without_flask(self):
        source = SERVICE_PATH.read_text(encoding="utf-8")

        assert "db." in source
        assert "flask" not in source
        assert "request" not in source
