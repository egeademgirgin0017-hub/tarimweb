"""Gecici probe: /auth/* uclari gercekten yok mu? (scratch DB kullanir)"""

import os

os.environ["MONGO_DB_NAME"] = "tarim_probe_scratch"
os.environ["TESTING"] = "true"

from app import create_app  # noqa: E402
from app.database import db_instance  # noqa: E402

app = create_app()
client = app.test_client()

r1 = client.post(
    "/auth/register",
    json={"email": "p@x.com", "password": "password123", "username": "p"},
)
print("POST /auth/register ->", r1.status_code)
r2 = client.post("/auth/login", json={"email": "p@x.com", "password": "password123"})
print("POST /auth/login ->", r2.status_code)

r3 = client.post(
    "/api/users/register",
    json={
        "name": "Probe",
        "email": "probe@x.com",
        "password": "12345678",
        "city": "Konya",
    },
)
print("POST /api/users/register ->", r3.status_code)
r4 = client.post(
    "/api/authentication/login", json={"email": "probe@x.com", "password": "12345678"}
)
print(
    "POST /api/authentication/login ->",
    r4.status_code,
    "token?",
    bool((r4.get_json(silent=True) or {}).get("token")),
)

db_instance.client.drop_database("tarim_probe_scratch")
print("DROPPED scratch db")
