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
    ROOT / "app" / "authentication" / "service.py",
    ROOT / "app" / "users" / "routes.py",
    ROOT / "app" / "email_templates" / "__init__.py",
    ROOT / "app" / "monitoring" / "routes.py",
    ROOT / "app" / "utilities" / "routes.py",
    ROOT / "app" / "routes.py",
    ROOT / "app" / "database" / "__init__.py",
    ROOT / "app" / "iot" / "anomaly_detector.py",
    ROOT / "app" / "iot" / "ota.py",
    # `app/iot/routes.py` paketlendi; audit kapsamı bölünen modüllere taşındı
    # (aksi halde TARGETS silinmiş bir dosyayı gösterir ve test FileNotFound
    # hatasıyla çöker — yani denetimi hiç yapmadan kırılır).
    ROOT / "app" / "iot" / "routes" / "device.py",
    ROOT / "app" / "iot" / "routes" / "sensor.py",
    ROOT / "app" / "iot" / "routes" / "ota.py",
    ROOT / "app" / "models" / "__init__.py",
    ROOT / "app" / "push" / "routes.py",
    ROOT / "app" / "push" / "utils.py",
    ROOT / "app" / "sensors" / "routes.py",
    ROOT / "app" / "services" / "api_analytics.py",
    ROOT / "app" / "services" / "audit.py",
    ROOT / "app" / "services" / "automation.py",
    ROOT / "app" / "services" / "websocket.py",
)


def _handlers(path: Path):
    return [
        node
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ExceptHandler)
    ]


def _caught_exception_names(handler_type):
    names = set()
    if isinstance(handler_type, ast.Name):
        names.add(handler_type.id)
    elif isinstance(handler_type, ast.Attribute):
        names.add(handler_type.attr)
    elif isinstance(handler_type, (ast.Tuple, ast.List, ast.Set)):
        for item in handler_type.elts:
            names.update(_caught_exception_names(item))
    return names


def _is_broad_handler(handler):
    return handler.type is None or "Exception" in _caught_exception_names(handler.type)


def test_audited_modules_have_no_broad_exception_handlers():
    broad = []
    for path in TARGETS:
        for handler in _handlers(path):
            if _is_broad_handler(handler):
                broad.append(f"{path.relative_to(ROOT)}:{handler.lineno}")
    assert not broad, f"Broad exception handlers remain: {broad}"


def test_app_and_ai_trees_have_no_broad_exception_handlers():
    broad = []
    for tree_root in (ROOT / "app", ROOT / "ai"):
        for path in tree_root.rglob("*.py"):
            for handler in _handlers(path):
                if _is_broad_handler(handler):
                    broad.append(f"{path.relative_to(ROOT)}:{handler.lineno}")
    assert not broad, f"Broad exception handlers remain: {broad}"


def test_broad_handler_detection_covers_exception_inside_tuple():
    module = ast.parse("try:\n    pass\nexcept (ValueError, Exception):\n    pass\n")
    handler = next(
        node for node in ast.walk(module) if isinstance(node, ast.ExceptHandler)
    )

    assert _is_broad_handler(handler)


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
