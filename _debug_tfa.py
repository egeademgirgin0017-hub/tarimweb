import os
os.environ["MONGO_DB_NAME"] = "tarim_web_test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-32-bytes!"
os.environ["REDIS_URL"] = "memory://"
os.environ["RATELIMIT_STORAGE_URI"] = "memory://"
os.environ["PYTEST_RUNNING"] = "1"
os.environ["TESTING"] = "true"

import uuid
import pyotp

from app import create_app
from app.database import db

app = create_app()
client = app.test_client()

suffix = uuid.uuid4().hex[:8]
email = f"dbg{suffix}@test.local"
print("register:", client.post("/api/users/register", json={"name": "D", "email": email, "password": "12345678", "city": "Konya"}).status_code)
tok = client.post("/api/authentication/login", json={"email": email, "password": "12345678"}).get_json()["token"]
H = {"Authorization": f"Bearer {tok}"}

r = client.post("/api/authentication/2fa/setup", headers=H).get_json()
secret = r["secret"]
code = pyotp.TOTP(secret).now()
print("code:", code)
en = client.post("/api/authentication/2fa/enable", json={"code": code}, headers=H)
print("enable:", en.status_code, en.get_json())

# kullanici dokumanini kontrol et
u = db.users.find_one({"email": email})
print("twofa_enabled:", u.get("twofa_enabled"), "| secret match:", u.get("twofa_secret") == secret)

code2 = pyotp.TOTP(secret).now()
print("code2:", code2)
direct = pyotp.TOTP(u.get("twofa_secret")).verify(code2, valid_window=1)
print("direct verify:", direct)

lr = client.post("/api/authentication/login", json={"email": email, "password": "12345678", "totp_code": code2})
print("login:", lr.status_code, lr.get_json())
