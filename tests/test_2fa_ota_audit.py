"""2FA + OTA + Audit endpoint testleri."""

import os
import tempfile
import uuid
from datetime import datetime

import pyotp

from conftest import auth_headers, login_and_token, register_user


def test_2fa_full_flow(client):
    """2FA: setup -> enable -> login totp/recovery -> disable."""
    suffix = uuid.uuid4().hex[:8]
    email = f"2fa{suffix}@test.local"
    register_user(client, email)
    token = login_and_token(client, email)
    headers = auth_headers(token)

    # 1) setup
    r = client.post("/api/authentication/2fa/setup", headers=headers)
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert "otpauth_uri" in body and "TOPRAK" in body["otpauth_uri"]
    secret = body["secret"]

    # 2) enable
    r = client.post("/api/authentication/2fa/enable", json={"code": pyotp.TOTP(secret).now()}, headers=headers)
    assert r.status_code == 200, r.get_json()
    assert len(r.get_json()["recovery_codes"]) == 8
    recovery = r.get_json()["recovery_codes"][0]

    # 3) login kod olmadan -> 401 requires_2fa
    r = client.post("/api/authentication/login", json={"email": email, "password": "12345678"})
    assert r.status_code == 401
    assert r.get_json()["requires_2fa"] is True

    # 3b) login hatali kod -> 401
    r = client.post(
        "/api/authentication/login",
        json={"email": email, "password": "12345678", "totp_code": "000000"},
    )
    assert r.status_code == 401

    # 4) login TOTP ile
    r = client.post(
        "/api/authentication/login",
        json={"email": email, "password": "12345678", "totp_code": pyotp.TOTP(secret).now()},
    )
    assert r.status_code == 200, r.get_json()

    # 5) login recovery kodu ile (hatali totp + gecerli recovery)
    r = client.post(
        "/api/authentication/login",
        json={"email": email, "password": "12345678", "totp_code": "000000", "recovery_code": recovery},
    )
    assert r.status_code == 200, r.get_json()

    # 6) disable
    headers2 = auth_headers(r.get_json()["token"])
    r = client.post("/api/authentication/2fa/disable", json={"code": pyotp.TOTP(secret).now()}, headers=headers2)
    assert r.status_code == 200, r.get_json()

    # 7) 2FA kapali — normal giris
    r = client.post("/api/authentication/login", json={"email": email, "password": "12345678"})
    assert r.status_code == 200


def test_ota_check_download_report(client):
    """OTA: check -> download -> report akisi."""
    from app.database import db
    from app.iot.ota import OTAManager

    did = f"OTA-{uuid.uuid4().hex[:8]}"
    db.devices.insert_one(
        {"device_id": did, "authorized": True, "firmware_version": "1.0.0", "device_type": "esp32-s3"}
    )

    tmp = os.path.join(tempfile.gettempdir(), f"{did}.bin")
    with open(tmp, "wb") as f:
        f.write(b"FAKE-BINARY-CONTENT")
    OTAManager.upload_firmware(version="2.0.0", binary_path=tmp, changelog="test fw")

    # 1) check
    r = client.post("/api/iot/ota/check", json={"device_id": did})
    assert r.status_code == 200, r.get_json()
    data = r.get_json()["data"]
    assert data["available"] is True
    assert data["version"] == "2.0.0"

    # 2) download
    r = client.get(data["download_url"])
    assert r.status_code == 200
    assert b"FAKE-BINARY-CONTENT" in r.data

    # 3) report success
    r = client.post(
        "/api/iot/ota/report", json={"device_id": did, "firmware_version": "2.0.0", "success": True}
    )
    assert r.status_code == 200
    dev = db.devices.find_one({"device_id": did})
    assert dev["firmware_version"] == "2.0.0"

    # 4) update history
    assert len(OTAManager.get_update_history(did)) >= 1


def test_admin_audit_endpoint(client, app):
    """Admin audit log listeleme."""
    from app.database import db

    suffix = uuid.uuid4().hex[:8]
    email = f"adm{suffix}@test.local"
    register_user(client, email)
    token = login_and_token(client, email)

    # admin yap
    db.users.update_one({"email": email}, {"$set": {"role": "admin", "is_admin": True}})
    headers = auth_headers(token)

    db.audit_logs.insert_one(
        {"action": "audit_test_action", "user_id": "u1", "resource_type": "device", "timestamp": datetime.utcnow()}
    )

    r = client.get("/api/admin/audit?limit=10&action=audit_test_action", headers=headers)
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["total"] >= 1
    assert all(log["action"] == "audit_test_action" for log in body["logs"])


def test_admin_audit_requires_admin(client):
    """Admin olmayan kullanici 403 alir."""
    suffix = uuid.uuid4().hex[:8]
    email = f"notadm{suffix}@test.local"
    register_user(client, email)
    token = login_and_token(client, email)

    r = client.get("/api/admin/audit", headers=auth_headers(token))
    assert r.status_code == 403
