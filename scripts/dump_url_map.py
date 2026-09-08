import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["MONGO_DB_NAME"] = "tarim_web_test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-32-bytes!"
os.environ["TESTING"] = "true"
os.environ["SMTP_USERNAME"] = "test@toprak.local"
os.environ["SMTP_PASSWORD"] = "dummy"
os.environ["SMTP_SERVER"] = "localhost"
os.environ["SMTP_PORT"] = "1"

import app as app_module  # noqa: E402

flask_app = app_module.create_app()
rules = sorted(str(r) for r in flask_app.url_map.iter_rules())
keys = [
    "compare",
    "/map",
    "search",
    "sensors",
    "farms",
    "fields",
    "images",
    "weather",
    "export",
    "admin",
    "reports",
    "push",
]
for rule in rules:
    if any(k in rule for k in keys):
        print(rule)
