"""Gecici probe: env override calisiyor mu?"""

import os

os.environ["MONGO_DB_NAME"] = "tarim_probe_scratch2"
os.environ["TESTING"] = "true"

import dotenv  # noqa: E402

print("dotenv file:", dotenv.find_dotenv(usecwd=True))
print("env before app import:", os.environ.get("MONGO_DB_NAME"))

from app.core.config import Config  # noqa: E402

print("Config.MONGO_DB_NAME =", Config.MONGO_DB_NAME)

from app import create_app  # noqa: E402
from app.database import db_instance  # noqa: E402

app = create_app()
print("app.config MONGO_DB_NAME =", app.config.get("MONGO_DB_NAME"))
print(
    "db_instance.db.name =", db_instance.db.name if db_instance.db is not None else None
)

if db_instance.db is not None and db_instance.db.name.startswith("tarim_probe"):
    db_instance.client.drop_database(db_instance.db.name)
    print("dropped", db_instance.db.name)
