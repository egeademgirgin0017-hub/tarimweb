"""P0-2 regression: audited modules must not use broad exception catches."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = (
    ROOT / "app" / "api" / "backup.py",
    ROOT / "app" / "api" / "gdpr.py",
    ROOT / "app" / "api" / "system.py",
    ROOT / "app" / "core" / "security.py",
    ROOT / "app" / "services" / "monitoring.py",
    ROOT / "app" / "services" / "scheduler.py",
    ROOT / "app" / "iot" / "comms_manager.py",
    ROOT / "app" / "iot" / "comms_api.py",
    ROOT / "app" / "services" / "cache.py",
    ROOT / "app" / "services" / "notifications.py",
    ROOT / "app" / "services" / "push_service.py",
    ROOT / "app" / "weather" / "api.py",
    ROOT / "app" / "analytics" / "optimization.py",
    ROOT / "app" / "ml" / "predictions.py",
    ROOT / "ai" / "api" / "dashboard.py",
    ROOT / "ai" / "data" / "collector.py",
    ROOT / "ai" / "services" / "irrigation_predictor.py",
    ROOT / "ai" / "training" / "train_models.py",
    ROOT / "app" / "admin" / "web.py",
    ROOT / "app" / "__init__.py",
    ROOT / "app" / "models" / "indexes.py",
    ROOT / "app" / "sensors" / "data.py",
    ROOT / "app" / "authentication" / "service.py",
    ROOT / "app" / "users" / "routes.py",
    ROOT / "app" / "email_templates" / "__init__.py",
)


def _handlers(path: Path):
    return [
        node
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ExceptHandler)
    ]


def test_audited_modules_have_no_broad_exception_handlers():
    broad = []
    for path in TARGETS:
        for handler in _handlers(path):
            if handler.type is None or (
                isinstance(handler.type, ast.Name) and handler.type.id == "Exception"
            ):
                broad.append(f"{path.relative_to(ROOT)}:{handler.lineno}")
    assert not broad, f"Broad exception handlers remain: {broad}"


def test_security_user_lookup_keeps_explicit_error_boundaries():
    path = ROOT / "app" / "core" / "security.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = {
        node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    for function_name in ("user_auth_required", "role_required"):
        function = functions[function_name]
        handlers = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Tuple)
        ]
        assert len(handlers) == 1
        handler = handlers[0]
        names = {
            element.id for element in handler.type.elts if isinstance(element, ast.Name)
        }
        assert names == {"InvalidId", "TypeError", "PyMongoError"}
