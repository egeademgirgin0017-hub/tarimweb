"""Gecici debug — sonra silinecek."""

import uuid

import pyotp
from conftest import auth_headers
from conftest import login_and_token
from conftest import register_user

from app.database import db


def test_debug(client):
    suffix = uuid.uuid4().hex[:8]
    email = f"dbg{suffix}@test.local"
    register_user(client, email)
    token = login_and_token(client, email)
    H = auth_headers(token)

    r = client.post("/api/authentication/2fa/setup", headers=H).get_json()
    secret = r["secret"]
    code = pyotp.TOTP(secret).now()
    en = client.post("/api/authentication/2fa/enable", json={"code": code}, headers=H)
    print("ENABLE:", en.status_code, en.get_json())

    u = db.users.find_one({"email": email})
    print("DB secret == test secret:", u.get("twofa_secret") == secret)
    print("twofa_enabled:", u.get("twofa_enabled"))
    print("twofa_recovery:", u.get("twofa_recovery"))

    code2 = pyotp.TOTP(secret).now()
    print("code2:", code2)
    print("direct verify:", pyotp.TOTP(u["twofa_secret"]).verify(code2, valid_window=1))

    lr = client.post(
        "/api/authentication/login",
        json={"email": email, "password": "12345678", "totp_code": code2},
    )
    print("LOGIN:", lr.status_code, lr.get_json())
    assert lr.status_code == 200
