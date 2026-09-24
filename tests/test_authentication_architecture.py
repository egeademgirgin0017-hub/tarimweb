"""Authentication katman sözleşmesi: route'lar HTTP, servis iş kuralları."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUTES_PATH = ROOT / "app" / "authentication" / "routes.py"
SERVICE_PATH = ROOT / "app" / "authentication" / "service.py"

EXPECTED_ENDPOINTS = {
    "login": ("/login", ("POST",)),
    "refresh": ("/refresh", ("POST",)),
    "logout": ("/logout", ("POST",)),
    "me": ("/me", ("GET",)),
    "forgot_password": ("/forgot", ("POST",)),
    "reset_password": ("/reset", ("POST",)),
    "verify_email": ("/verify-email/<token>", ("GET",)),
    "resend_verification": ("/resend-verification", ("POST",)),
    "twofa_status": ("/2fa/status", ("GET",)),
    "twofa_setup": ("/2fa/setup", ("POST",)),
    "twofa_enable": ("/2fa/enable", ("POST",)),
    "twofa_disable": ("/2fa/disable", ("POST",)),
}
ROUTE_TO_SERVICE = {
    "me": "current_user",
    "verify_email": "verify_email",
    "resend_verification": "resend_verification",
}
SERVICE_METHODS = set(ROUTE_TO_SERVICE.values()) | {"issue_email_verification"}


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
            contract[node.name] = (ast.literal_eval(decorator.args[0]), methods)
    return contract


def _service_methods() -> set[str]:
    service = next(
        node
        for node in _tree(SERVICE_PATH).body
        if isinstance(node, ast.ClassDef) and node.name == "AuthenticationService"
    )
    return {node.name for node in service.body if isinstance(node, ast.FunctionDef)}


class TestAuthenticationLayering:
    def test_endpoint_contract_is_preserved(self):
        assert _endpoint_contract() == EXPECTED_ENDPOINTS

    def test_every_endpoint_delegates_to_service(self):
        service_methods = _service_methods()
        assert set(ROUTE_TO_SERVICE.values()).issubset(service_methods)
        for node in _tree(ROUTES_PATH).body:
            if isinstance(node, ast.FunctionDef) and node.name in EXPECTED_ENDPOINTS:
                service_method = ROUTE_TO_SERVICE.get(node.name, node.name)
                assert any(
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and isinstance(child.func.value, ast.Name)
                    and child.func.value.id == "_service"
                    and child.func.attr == service_method
                    for child in ast.walk(node)
                ), f"{node.name} servise delegasyon yapmıyor"

    def test_route_is_thin_and_service_is_flask_free(self):
        route_source = ROUTES_PATH.read_text(encoding="utf-8")
        service_source = SERVICE_PATH.read_text(encoding="utf-8")

        assert len(route_source.splitlines()) <= 300
        assert "db." not in route_source
        assert "jwt." not in route_source
        assert "request.remote_addr" in route_source
        assert "AuthenticationService" in route_source
        assert "flask" not in service_source
        assert "from flask" not in service_source
        assert "request." not in service_source
        assert "jsonify" not in service_source
        assert SERVICE_METHODS <= _service_methods()

    def test_email_verification_facade_remains_available(self):
        source = ROUTES_PATH.read_text(encoding="utf-8")
        assert "def _issue_email_verification(user):" in source
        assert "AuthenticationService" in source
