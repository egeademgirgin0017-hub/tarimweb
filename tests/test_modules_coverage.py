"""Düşük kapsamlı modüller için testler.

Admin, Excel export, PDF raporlar, CSV/JSON export, push notification ve
e-posta şablonu modüllerinin kapsamını artırır.
"""

from datetime import datetime
from io import BytesIO

from bson import ObjectId

from tests.conftest import (
    auth_headers,
    login_and_token,
    register_user,
    uuid_suffix,
)


def _make_user(client, email=None, role="user"):
    """Kullanıcı kaydı + token + dönen kullanıcı dokümanı."""
    email = email or f"u{uuid_suffix()}@ciftci.com"
    resp = register_user(client, email=email)
    assert resp.status_code in (200, 201), resp.get_json()
    token = login_and_token(client, email=email)
    from app.database import db

    user = db.users.find_one({"email": email})
    if role != "user":
        db.users.update_one({"_id": user["_id"]}, {"$set": {"role": role}})
        user = db.users.find_one({"email": email})
    return token, user


def _make_farm(client, token):
    resp = client.post(
        "/api/farms",
        json={
            "name": f"Tarla {uuid_suffix()}",
            "city": "Konya",
            "district": "Çumra",
            "latitude": 37.57,
            "longitude": 32.78,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code in (200, 201), resp.get_json()
    return resp.get_json()


# ---------------------------------------------------------------------------
# Admin modülü
# ---------------------------------------------------------------------------


def test_admin_users_requires_admin(client):
    token, _ = _make_user(client)
    resp = client.get("/api/admin/users", headers=auth_headers(token))
    assert resp.status_code == 403


def test_admin_users_unauthorized(client):
    resp = client.get("/api/admin/users")
    assert resp.status_code == 401


def test_admin_list_users(client):
    token, admin = _make_user(client, role="admin")
    _make_user(client, email=f"dig{uuid_suffix()}@ciftci.com")
    resp = client.get("/api/admin/users", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["total"] >= 2
    assert body["count"] == len(body["users"])
    assert any(u["role"] == "admin" for u in body["users"])


def test_admin_list_users_pagination(client):
    token, _ = _make_user(client, role="admin")
    resp = client.get("/api/admin/users?page=1&per_page=1", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["page"] == 1
    assert len(body["users"]) <= 1


def test_admin_update_role(client):
    token, admin = _make_user(client, role="admin")
    _, other = _make_user(client, email=f"r{uuid_suffix()}@ciftci.com")
    resp = client.patch(
        f"/api/admin/users/{other['_id']}/role",
        json={"role": "viewer"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert resp.get_json()["role"] == "viewer"


def test_admin_update_role_invalid(client):
    token, admin = _make_user(client, role="admin")
    _, other = _make_user(client, email=f"r{uuid_suffix()}@ciftci.com")
    resp = client.patch(
        f"/api/admin/users/{other['_id']}/role",
        json={"role": "superadmin"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400


def test_admin_update_role_unknown_user(client):
    token, _ = _make_user(client, role="admin")
    resp = client.patch(
        f"/api/admin/users/{ObjectId()}/role",
        json={"role": "user"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Excel export modülü
# ---------------------------------------------------------------------------

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx_data_rows(resp):
    """XLSX gövdesindeki toplam VERİ satırı sayısı (başlıklar hariç).

    9.26 / P0-15: eski `_assert_xlsx` yalnız PK magic byte'a bakıyordu;
    boş bir çalışma kitabı da ZIP olduğu için "5 sayfa, hepsi boş" tablosu
    bu testlerden geçiyordu. Artık satır sayısı ölçülüyor.
    """
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(resp.data))
    return sum(max(0, wb[name].max_row - 1) for name in wb.sheetnames)


def _assert_xlsx(resp, expect_rows=None):
    assert resp.status_code == 200
    assert resp.mimetype == XLSX_MIME
    # XLSX bir zip paketidir; PK magic bytes ile başlar
    assert resp.data[:2] == b"PK"
    # ...ama bu YETMEZ: içerik de doğrulanır (P0-15).
    rows = _xlsx_data_rows(resp)
    assert rows > 0, "XLSX boş: yalnız başlık satırları var (X-Data-Rows=0)"
    if expect_rows is not None:
        assert rows == expect_rows, f"{rows} veri satırı, beklenen {expect_rows}"
    # Sunucunun bildirdiği satır sayısı gövdeyle tutarlı olmalı.
    assert int(resp.headers["X-Data-Rows"]) == rows


def test_excel_sensors(client, mongodb):
    token, user = _make_user(client)
    mongodb.sensor_readings.insert_one(
        {
            "timestamp": datetime.utcnow(),
            "metadata": {"device_id": "ESP-1", "user_id": str(user["_id"])},
            "temperature": 21.5,
            "humidity": 55.0,
            "soil_moisture": 41.0,
            "light": 300.0,
        }
    )
    resp = client.get("/api/excel/sensors?days=7", headers=auth_headers(token))
    _assert_xlsx(resp, expect_rows=1)


def test_excel_farms_with_data(client):
    token, _ = _make_user(client)
    _make_farm(client, token)
    resp = client.get("/api/excel/farms", headers=auth_headers(token))
    _assert_xlsx(resp, expect_rows=1)


def test_excel_devices(client):
    token, _ = _make_user(client)
    resp = client.post(
        "/api/devices/register",
        json={
            "device_name": "ExcelCihaz",
            "location": "Konya",
        },
        headers=auth_headers(token),
    )
    assert resp.status_code in (200, 201)
    resp = client.get("/api/excel/devices", headers=auth_headers(token))
    _assert_xlsx(resp, expect_rows=1)


def test_excel_irrigation(client):
    token, _ = _make_user(client)
    resp = client.post(
        "/api/irrigation",
        json={"name": "ExcelVana", "status": "kapalı"},
        headers=auth_headers(token),
    )
    assert resp.status_code in (200, 201), resp.get_json()
    resp = client.get("/api/excel/irrigation", headers=auth_headers(token))
    _assert_xlsx(resp, expect_rows=1)


def test_excel_all_multi_sheet(client):
    token, _ = _make_user(client)
    _make_farm(client, token)

    resp = client.get("/api/excel/all?days=7", headers=auth_headers(token))
    _assert_xlsx(resp, expect_rows=1)
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(resp.data))
    # Sensor, ciftlik, cihaz, ekim, sulama sayfaları olmalı
    assert len(wb.sheetnames) >= 5


def test_excel_bos_kullanici_sifir_veri_satiri_bildirir(client):
    """Kayıt yoksa `X-Data-Rows: 0` gelmeli — arayüz boş dosya indirmesin.

    P0-11'in kilit kriteri: 200 + boş gövde "başarı" gibi görünüyordu.
    """
    token, _ = _make_user(client)
    for path in (
        "/api/excel/sensors",
        "/api/excel/farms",
        "/api/excel/devices",
        "/api/excel/irrigation",
        "/api/excel/all",
    ):
        resp = client.get(path, headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.headers["X-Data-Rows"] == "0", path
        assert _xlsx_data_rows(resp) == 0, path


def test_excel_requires_auth(client):
    for path in ("/api/excel/sensors", "/api/excel/all"):
        resp = client.get(path)
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# CSV/JSON export modülü
# ---------------------------------------------------------------------------


def test_export_json_sensors(client):
    token, user = _make_user(client)
    from datetime import UTC, datetime

    from app.database import db

    db.sensor_readings.insert_one(
        {
            "metadata": {"user_id": str(user["_id"]), "device_id": "dev1"},
            "soil_moisture": 42,
            "temperature": 21.5,
            "humidity": 55,
            "timestamp": datetime.now(UTC).replace(tzinfo=None),
        }
    )
    resp = client.get(
        "/api/export/data?format=json&type=sensors", headers=auth_headers(token)
    )
    assert resp.status_code == 200
    body = resp.get_json()
    # JSON export düz liste döndürür
    assert isinstance(body, list)
    assert len(body) == 1
    assert body[0]["soil_moisture"] == 42


def test_export_csv_farms(client):
    token, _ = _make_user(client)
    _make_farm(client, token)
    resp = client.get(
        "/api/export/data?format=csv&type=farms", headers=auth_headers(token)
    )
    assert resp.status_code == 200
    text = resp.data.decode("utf-8")
    assert len(text.splitlines()) >= 2  # başlık + en az bir satır


def test_export_invalid_format(client):
    token, _ = _make_user(client)
    resp = client.get("/api/export/data?format=xml", headers=auth_headers(token))
    assert resp.status_code == 400


def test_export_requires_auth(client):
    resp = client.get("/api/export/data")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Push notification modülü
# ---------------------------------------------------------------------------


def test_push_subscribe_and_unsubscribe(client):
    token, _ = _make_user(client)
    sub = {
        "endpoint": "https://fcm.googleapis.com/abc",
        "keys": {"p256dh": "k", "auth": "a"},
    }
    resp = client.post(
        "/api/push/subscribe", json={"subscription": sub}, headers=auth_headers(token)
    )
    assert resp.status_code == 201

    from app.database import db

    assert db.push_subscriptions.count_documents({"endpoint": sub["endpoint"]}) == 1

    resp = client.post(
        "/api/push/unsubscribe",
        json={"endpoint": sub["endpoint"]},
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    assert db.push_subscriptions.count_documents({"endpoint": sub["endpoint"]}) == 0


def test_push_subscribe_requires_subscription(client):
    token, _ = _make_user(client)
    resp = client.post("/api/push/subscribe", json={}, headers=auth_headers(token))
    assert resp.status_code == 400


def test_push_unsubscribe_requires_endpoint(client):
    token, _ = _make_user(client)
    resp = client.post("/api/push/unsubscribe", json={}, headers=auth_headers(token))
    assert resp.status_code == 400


def test_push_vapid_key_endpoint(client):
    token, _ = _make_user(client)
    resp = client.get("/api/push/vapid-public-key", headers=auth_headers(token))
    assert resp.status_code == 200
    assert "publicKey" in resp.get_json()


# ---------------------------------------------------------------------------
# E-posta şablon modülü (SMTP mock'lanır)
# ---------------------------------------------------------------------------


class _FakeSMTP:
    """smtplib.SMTP yerine geçen sahte sunucu."""

    sent = []

    def __init__(self, host, port, *args, **kwargs):
        _FakeSMTP.sent.append({"host": host, "port": port})

    def starttls(self):
        pass

    def login(self, user, pwd):
        pass

    def send_message(self, msg):
        _FakeSMTP.sent[-1]["subject"] = msg["Subject"]

    def quit(self):
        pass


def test_email_welcome_send(client, monkeypatch):
    from app import email_templates as et

    monkeypatch.setattr(et.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(et, "SMTP_USERNAME", "test_user")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "test_pass")
    _FakeSMTP.sent.clear()

    token, _ = _make_user(client)
    resp = client.post("/api/email/welcome", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["sent"] is True
    # Kayitta dogrulama + welcome e-postasi (2), welcome cagrisi ile (3)
    assert len(_FakeSMTP.sent) >= 2
    assert any("TOPRAK" in m["subject"] for m in _FakeSMTP.sent)


def test_email_weekly_summary_send(client, monkeypatch):
    from app import email_templates as et

    monkeypatch.setattr(et.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(et, "SMTP_USERNAME", "test_user")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "test_pass")
    _FakeSMTP.sent.clear()

    token, _ = _make_user(client)
    resp = client.post("/api/email/weekly-summary", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["sent"] is True


def test_email_test_endpoint(client, monkeypatch):
    from app import email_templates as et

    monkeypatch.setattr(et.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(et, "SMTP_USERNAME", "test_user")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "test_pass")
    _FakeSMTP.sent.clear()

    token, _ = _make_user(client)
    resp = client.post("/api/email/test", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.get_json()["sent"] is True


def test_email_templates_have_html_structure():
    """Şablonlar TOPRAK marka içermeli ve tüm fonksiyonlar tanımlı olmalı."""
    from app import email_templates as et

    assert "TOPRAK" in et.EMAIL_FOOTER
    for fn in (
        "send_welcome_email",
        "send_password_reset_email",
        "send_weekly_summary_email",
        "send_alert_email",
        "send_irrigation_notification",
    ):
        assert callable(getattr(et, fn)), f"{fn} tanımsız"


def test_email_fails_gracefully_without_smtp_config(monkeypatch):
    """SMTP yapılandırması yoksa sessizce False dönmeli."""
    from app import email_templates as et

    monkeypatch.setattr(et, "SMTP_USERNAME", "")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "")
    assert et.send_welcome_email("a@b.com", "Test") is False


def test_email_alert_and_irrigation_templates(monkeypatch):
    from app import email_templates as et

    monkeypatch.setattr(et.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(et, "SMTP_USERNAME", "test_user")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "test_pass")
    _FakeSMTP.sent.clear()

    ok1 = et.send_alert_email("a@b.com", "soil_moisture_low", "Cihaz 1", 18, 25)
    ok2 = et.send_irrigation_notification("a@b.com", "Vana 2", "open")
    assert ok1 and ok2
    assert len(_FakeSMTP.sent) == 2


def test_email_password_reset_template(monkeypatch):
    from app import email_templates as et

    monkeypatch.setattr(et.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(et, "SMTP_USERNAME", "test_user")
    monkeypatch.setattr(et, "SMTP_PASSWORD", "test_pass")
    _FakeSMTP.sent.clear()

    assert et.send_password_reset_email("a@b.com", "123456") is True
    assert len(_FakeSMTP.sent) == 1


def test_push_test_notification(client, monkeypatch):
    """Test bildirimi broadcast'i çağırmalı (mock ile)."""
    sent = {}

    def fake_broadcast(user_id, payload):
        sent["user_id"] = user_id
        sent["payload"] = payload

    from app.services import websocket

    monkeypatch.setattr(websocket, "broadcast_notification", fake_broadcast)

    token, user = _make_user(client)
    resp = client.post(
        "/api/push/test",
        json={
            "title": "Selam",
            "message": "Deneme",
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    # 9.52: broadcast'in GERÇEKTEN çağrıldığı hiç kanıtlanmıyordu — 200 dönen
    # bir uç broadcast'i sessizce atlayabilir ve test yine yeşil olurdu.
    assert "user_id" in sent, f"broadcast hiç çağrılmadı: {sent}"
    assert str(sent["user_id"]) == str(user["_id"]), sent
    assert sent["payload"]["title"] == "Selam", sent["payload"]
    assert sent["payload"]["message"] == "Deneme", sent["payload"]
    assert sent["user_id"] == str(user["_id"])
    assert sent["payload"]["title"] == "Selam"


def test_push_requires_auth(client):
    resp = client.post("/api/push/subscribe")
    assert resp.status_code == 401
    resp = client.get("/api/push/vapid-public-key")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# PDF rapor modülü
# ---------------------------------------------------------------------------


def test_weekly_pdf_report(client):
    token, _ = _make_user(client)
    resp = client.get("/api/reports/weekly", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data[:4] == b"%PDF"


def test_monthly_pdf_report_with_data(client):
    token, _ = _make_user(client)
    _make_farm(client, token)
    resp = client.get("/api/reports/monthly", headers=auth_headers(token))
    assert resp.status_code == 200
    assert resp.data[:4] == b"%PDF"


def test_reports_require_auth(client):
    resp = client.get("/api/reports/weekly")
    assert resp.status_code == 401


def test_admin_delete_user_cascades(client):
    token, admin = _make_user(client, role="admin")
    other_token, other = _make_user(client, email=f"d{uuid_suffix()}@ciftci.com")
    _make_farm(client, other_token)

    resp = client.delete(
        f"/api/admin/users/{other['_id']}", headers=auth_headers(token)
    )
    assert resp.status_code == 200

    from app.database import db

    assert db.users.find_one({"_id": other["_id"]}) is None
    assert db.farms.count_documents({"user_id": str(other["_id"])}) == 0


def test_admin_delete_self_forbidden(client):
    token, admin = _make_user(client, role="admin")
    resp = client.delete(
        f"/api/admin/users/{admin['_id']}", headers=auth_headers(token)
    )
    assert resp.status_code == 400


def test_admin_stats(client):
    token, _ = _make_user(client, role="admin")
    resp = client.get("/api/admin/stats", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    for key in ("total_users", "total_farms", "total_devices", "total_readings"):
        assert key in body


def test_admin_stats_forbidden_for_normal_user(client):
    token, _ = _make_user(client)
    resp = client.get("/api/admin/stats", headers=auth_headers(token))
    assert resp.status_code == 403
