"""2FA + OTA + Audit endpoint testleri."""

import hashlib
import os
import tempfile
import uuid
from datetime import datetime

import pyotp
from conftest import auth_headers
from conftest import login_and_token
from conftest import register_user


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
    r = client.post(
        "/api/authentication/2fa/enable",
        json={"code": pyotp.TOTP(secret).now()},
        headers=headers,
    )
    assert r.status_code == 200, r.get_json()
    assert len(r.get_json()["recovery_codes"]) == 8
    recovery = r.get_json()["recovery_codes"][0]

    # 3) login kod olmadan -> 401 requires_2fa
    r = client.post(
        "/api/authentication/login", json={"email": email, "password": "12345678"}
    )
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
        json={
            "email": email,
            "password": "12345678",
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    assert r.status_code == 200, r.get_json()

    # 5) login recovery kodu ile (hatali totp + gecerli recovery)
    r = client.post(
        "/api/authentication/login",
        json={
            "email": email,
            "password": "12345678",
            "totp_code": "000000",
            "recovery_code": recovery,
        },
    )
    assert r.status_code == 200, r.get_json()

    # 6) disable
    headers2 = auth_headers(r.get_json()["token"])
    r = client.post(
        "/api/authentication/2fa/disable",
        json={"code": pyotp.TOTP(secret).now()},
        headers=headers2,
    )
    assert r.status_code == 200, r.get_json()

    # 7) 2FA kapali — normal giris
    r = client.post(
        "/api/authentication/login", json={"email": email, "password": "12345678"}
    )
    assert r.status_code == 200


def test_ota_check_download_report(client):
    """OTA: check -> download -> report akisi."""
    from app.core.security import hash_device_token
    from app.database import db
    from app.iot.ota import OTAManager

    did = f"OTA-{uuid.uuid4().hex[:8]}"
    device_token = f"tok-{did}"
    device_headers = {"device-token": device_token}
    db.devices.insert_one(
        {
            "device_id": did,
            "authorized": True,
            "firmware_version": "1.0.0",
            "device_type": "esp32-s3",
            "device_token_hash": hash_device_token(device_token),
        }
    )

    tmp = os.path.join(tempfile.gettempdir(), f"{did}.bin")
    with open(tmp, "wb") as f:
        f.write(b"FAKE-BINARY-CONTENT")
    OTAManager.upload_firmware(version="2.0.0", binary_path=tmp, changelog="test fw")

    # 1) check
    r = client.post(
        "/api/iot/ota/check", json={"device_id": did}, headers=device_headers
    )
    assert r.status_code == 200, r.get_json()
    data = r.get_json()["data"]
    assert data["available"] is True
    assert data["version"] == "2.0.0"

    # 2) download
    r = client.get(data["download_url"], headers=device_headers)
    assert r.status_code == 200
    assert b"FAKE-BINARY-CONTENT" in r.data

    # 3) report success
    r = client.post(
        "/api/iot/ota/report",
        json={"device_id": did, "firmware_version": "2.0.0", "success": True},
        headers=device_headers,
    )
    assert r.status_code == 200
    dev = db.devices.find_one({"device_id": did})
    assert dev["firmware_version"] == "2.0.0"

    # 4) update history
    assert len(OTAManager.get_update_history(did)) >= 1


def test_firmware_download_blocked_when_binary_tampered(client):
    """Bütünlük bozulmuş firmware DAĞITILMAMALI (9.46).

    Regresyon: `verify_firmware_checksum` yazılmıştı ama HİÇBİR YERDE
    çağrılmıyordu; `get_firmware_binary` yalnız path + kayıtlı checksum'u
    döndürüyordu. Dosya diskte olduğu sürece sunucu içeriği hiç
    doğrulamadan gövdeyi 200 ile servis ediyordu.

    Burada: yüklenen dosya BOZULUR, sonra indirme denenir → 409.
    """
    from app.core.security import hash_device_token
    from app.database import db
    from app.iot.ota import OTAManager

    did = f"OTA-TAMPER-{uuid.uuid4().hex[:8]}"
    device_token = f"tok-{did}"
    device_headers = {"device-token": device_token}
    db.devices.insert_one(
        {
            "device_id": did,
            "authorized": True,
            "firmware_version": "1.0.0",
            "device_type": "esp32-s3",
            "device_token_hash": hash_device_token(device_token),
        }
    )

    tmp = os.path.join(tempfile.gettempdir(), f"{did}.bin")
    with open(tmp, "wb") as f:
        f.write(b"ORIGINAL-CONTENT")
    OTAManager.upload_firmware(version="3.0.0", binary_path=tmp, changelog="tamper")

    # Dosyayi degistir (disk hatasi / yanlis dosya / elle mudahale taklidi)
    with open(tmp, "wb") as f:
        f.write(b"TAMPERED-CONTENT")

    r = client.post(
        "/api/iot/ota/check", json={"device_id": did}, headers=device_headers
    )
    assert r.status_code == 200, r.get_json()
    url = r.get_json()["data"]["download_url"]

    resp = client.get(url, headers=device_headers)
    assert resp.status_code == 409, resp.get_data(as_text=True)
    assert b"TAMPERED-CONTENT" not in resp.data
    assert "butunluk" in resp.get_json()["error"].lower()


def test_verify_firmware_checksum_detects_mismatch(tmp_path):
    """Fonksiyonun kendisi: eslesme / eslesmeme / dosya yok ayrimi."""
    from app.iot.ota import verify_firmware_checksum

    p = tmp_path / "fw.bin"
    p.write_bytes(b"abc")
    good = hashlib.sha256(b"abc").hexdigest()

    ok = verify_firmware_checksum(str(p), good)
    assert ok["ok"] is True
    assert ok["computed"].lower() == good.lower()

    bad = verify_firmware_checksum(str(p), "0" * 64)
    assert bad["ok"] is False
    assert bad["computed"] is not None

    missing = verify_firmware_checksum(str(tmp_path / "yok.bin"), good)
    assert missing["ok"] is False
    assert "error" in missing


def test_iot_endpoints_reject_unauthenticated(client):
    """Sertleştirme: /api/iot uçları korumasız istekleri 401 ile reddetmeli.

    Regresyon: bu uçlar önceden tamamen korumasızdı — herhangi bir anonymous
    istemci cihaz listesini görebilir ve cihazlara komut gönderebiliyordu.
    """
    assert client.get("/api/iot/devices").status_code == 401
    assert (
        client.post(
            "/api/iot/devices/D1/command", json={"command": "pump_on"}
        ).status_code
        == 401
    )
    assert client.get("/api/iot/stats").status_code == 401
    assert client.get("/api/iot/health").status_code == 401
    assert client.post("/api/iot/ota/check", json={"device_id": "X"}).status_code == 401
    assert (
        client.post(
            "/api/iot/data",
            json={"device_id": "X", "readings": [{"type": "temp", "value": 1}]},
        ).status_code
        == 401
    )


def test_iot_sensor_data_rejects_wrong_token(client):
    """Sensör verisi: token sahibiyle eşleşmeyen device_id reddedilmeli."""
    from app.core.security import hash_device_token
    from app.database import db

    did = f"DATA-{uuid.uuid4().hex[:8]}"
    other_token = f"tok-other-{did}"
    db.devices.insert_one(
        {
            "device_id": did,
            "authorized": True,
            "device_token_hash": hash_device_token(f"tok-{did}"),
        }
    )

    r = client.post(
        "/api/iot/data",
        json={"device_id": did, "readings": [{"type": "temp", "value": 22.5}]},
        headers={"device-token": other_token},
    )
    assert r.status_code == 403, r.get_json()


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
        {
            "action": "audit_test_action",
            "user_id": "u1",
            "resource_type": "device",
            "timestamp": datetime.utcnow(),
        }
    )

    r = client.get(
        "/api/admin/audit?limit=10&action=audit_test_action", headers=headers
    )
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
