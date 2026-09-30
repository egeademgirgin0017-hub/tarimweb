"""Uyarı eşikleri (/api/users/thresholds) uçlarının testleri.

Regresyon: frontend (ayarlar.html) ve mobil uygulama bu yolu çağırıyordu ama
endpoint hiç tanımlı değildi; istek `/api/users/<user_id>` route'una düşüp
`thresholds` geçersiz ObjectId sayıldığı için 400 dönüyordu.
"""

from app.services.notifications import ALERT_TYPES
from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_user


def setup_user(client):
    register_user(client)
    return login_and_token(client)


def test_thresholds_requires_auth(client):
    resp = client.get("/api/users/thresholds")
    assert resp.status_code == 401


def test_thresholds_returns_defaults(client):
    token = setup_user(client)
    resp = client.get("/api/users/thresholds", headers=auth_headers(token))
    assert resp.status_code == 200

    thresholds = resp.get_json()["thresholds"]
    # Varsayılanlar tek kaynaktan (ALERT_TYPES[...]["threshold"]) gelir
    assert thresholds == {
        key: template["threshold"] for key, template in ALERT_TYPES.items()
    }


def test_thresholds_put_persists_and_reads_back(client):
    token = setup_user(client)
    headers = auth_headers(token)

    resp = client.put(
        "/api/users/thresholds",
        json={"soil_low": 30, "high_temp": 45, "low_light": 80},
        headers=headers,
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["thresholds"] == {"soil_low": 30, "high_temp": 45, "low_light": 80}
    assert set(body["updated"]) == {"soil_low", "high_temp", "low_light"}

    # Kalıcılık: tekrar okunduğunda aynı olmalı
    resp = client.get("/api/users/thresholds", headers=headers)
    assert resp.get_json()["thresholds"]["soil_low"] == 30
    assert resp.get_json()["thresholds"]["high_temp"] == 45


def test_thresholds_partial_merge(client):
    """İki ayrı güncelleme birbirini silmemeli (merge davranışı)."""
    token = setup_user(client)
    headers = auth_headers(token)

    client.put("/api/users/thresholds", json={"soil_low": 20}, headers=headers)
    client.put("/api/users/thresholds", json={"high_temp": 50}, headers=headers)

    resp = client.get("/api/users/thresholds", headers=headers)
    thresholds = resp.get_json()["thresholds"]
    assert thresholds["soil_low"] == 20
    assert thresholds["high_temp"] == 50


def test_thresholds_out_of_range_rejected(client):
    token = setup_user(client)
    headers = auth_headers(token)

    for payload in (
        {"soil_low": 999},
        {"soil_low": 0},
        {"high_temp": 5},
        {"low_light": -1},
    ):
        resp = client.put("/api/users/thresholds", json=payload, headers=headers)
        assert resp.status_code == 400, payload


def test_thresholds_non_numeric_rejected(client):
    token = setup_user(client)
    headers = auth_headers(token)

    for payload in ({"soil_low": True}, {"soil_low": "30"}, {"high_temp": None}):
        resp = client.put("/api/users/thresholds", json=payload, headers=headers)
        assert resp.status_code == 400, payload


def test_thresholds_unknown_keys_rejected(client):
    token = setup_user(client)
    resp = client.put(
        "/api/users/thresholds",
        json={"bilinmeyen_esik": 10},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400


"""app/schemas/__init__.py olu katmaninin sinirlari (9.44 temizligi).

Bu modul 13 isim tanimliyordu; yalnizca 3'u kullaniliyordu
(ApiResponse, coerce_float, require_fields). Geri kalan 10 dataclass
(Farm/Field/Crop/Device/SensorReading/WeatherData/IrrigationSchedule/
Notification/UserPreferences Schema + PaginationMeta) HICBIR yerde
import edilmiyordu.

Bu test, temizlik sonrasi yanlis kisim silinirse veya canli isimler
kaybolursa kirmiziya doner. Silme kararinin gerekcesi:
- gercek validasyon zaten app/schemas/validation.py'de elle yazili
- bu katman hicbir uc tarafindan kullanilmaz, dolayisiyla "belki ileride
  lazim olur" tek gerekcesi yazilmamis bir koddu
"""


def test_live_helpers_still_exported():
    """Bunlar uc tarafindan GERCEKTEN import ediliyor; silinmemeli."""
    from app.schemas import ApiResponse
    from app.schemas import coerce_float
    from app.schemas import require_fields

    assert ApiResponse is not None
    assert coerce_float is not None
    assert require_fields is not None


def test_api_response_fields_unchanged():
    """ApiResponse sozlesmesi korunmali (api/routes.py, iot, ml bunu donuyor)."""
    from app.schemas import ApiResponse

    r = ApiResponse()
    assert r.success is True
    assert r.message == ""
    assert r.data is None
    assert r.error is None
    assert r.meta is None

    custom = ApiResponse(success=False, message="hata", error="detay")
    assert custom.success is False
    assert custom.message == "hata"
    assert custom.error == "detay"


def test_dead_dataclasses_are_not_importable():
    """Olu semalar kaldirildi; biri geri gelirse bu test kirilir."""
    import app.schemas as schemas

    dead = [
        "PaginationMeta",
        "FarmSchema",
        "FieldSchema",
        "CropSchema",
        "DeviceSchema",
        "SensorReadingSchema",
        "WeatherDataSchema",
        "IrrigationScheduleSchema",
        "NotificationSchema",
        "UserPreferencesSchema",
    ]
    still_there = [name for name in dead if hasattr(schemas, name)]
    assert still_there == [], f"olu semalar hala mevcut: {still_there}"


def test_no_repo_module_imports_dead_schemas():
    """Guvenlik agi: hicbir modul bu isimleri import etmemeli.

    (Yoksa `test_dead_dataclasses_are_not_importable` yanlis pozitif
    olurdu: sadece tanim yerine gercekten kullanilmis olurdu.)
    """
    import ast
    import subprocess
    from pathlib import Path

    dead = {
        "PaginationMeta",
        "FarmSchema",
        "FieldSchema",
        "CropSchema",
        "DeviceSchema",
        "SensorReadingSchema",
        "WeatherDataSchema",
        "IrrigationScheduleSchema",
        "NotificationSchema",
        "UserPreferencesSchema",
    }
    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(
        ["git", "ls-files", "app/*.py", "tests/*.py", "ai/*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    hits = []
    for rel in files:
        # validation.py KENDI FarmSchema/FieldSchema/CropSchema'ini
        # Marshmallow olarak tanimliyor (50/69/92. satirlar). Bizim
        # sildigimiz dataclass ile AYNI ISIM, FARKLI KATMAN: isim
        # cakismasi var, kullanim degil. Bu yuzden haric tutulur.
        if rel.endswith("app/schemas/__init__.py") or rel.endswith(
            "app/schemas/validation.py"
        ):
            continue
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover
            continue
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.Import):
                names = [a.name.split(".")[-1] for a in node.names]
            elif isinstance(node, ast.Name):
                names = [node.id]
            for n in names:
                if n in dead:
                    hits.append(f"{rel}:{node.lineno} {n}")
    assert hits == [], f"olu semalar import ediliyor: {hits}"


"""Canli HTTP taramasinda bulunan iki gercek hatanin regresyon testleri.

1) /api/analytics/dashboard `request.user` okuyordu; boyle bir Flask
   niteligi yok (token_required yalnizca `g.current_user` yazar) ve uc
   HICBIR zaman calismamis, 500 donuyordu. Token'siz de 500 veriyordu,
   yani "yetki hatasi" gibi gorunuyordu.

2) /api/backup mongodump yoksa 500 donuyordu; bu kullanici hatasi degil,
   sunucu yapilandirma eksigidir -> 503.
"""


def test_analytics_dashboard_returns_data_not_500(client):
    """Bu uc 500 donuyordu. Simdi gercek ozet govdesi donmeli."""
    from tests.conftest import auth_headers
    from tests.conftest import login_and_token
    from tests.conftest import register_user

    register_user(client)
    token = login_and_token(client)
    resp = client.get("/api/analytics/dashboard", headers=auth_headers(token))
    assert resp.status_code == 200, resp.get_data(as_text=True)
    # Govde bos olmamali: ozet en az anahtarlari icermeli
    body = resp.get_json()
    assert isinstance(body, dict) and body


def test_analytics_dashboard_needs_auth(client):
    """Token'siz 500 degil 401 donmeli."""
    resp = client.get("/api/analytics/dashboard")
    assert resp.status_code == 401


def test_no_endpoint_reads_request_user(client):
    """Guvenlik agi: `request.user` diye bir Flask niteligi YOK.

    token_required yalnizca g.current_user yazar; app/core/security.py ise
    request.user_id yazar. Ikisi karistirilirsa AttributeError -> 500 olur
    ve hat "yetki hatasi" gibi gorunur. Ayri bir auth deseni olan modul
    varsa (request.user_id kullanan) burada belirtilmelidir.
    """
    import ast
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(
        ["git", "ls-files", "app/*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    # app/core/security.py request.user'i KENDISI YAZAN katmandir (ayri auth
    # deseni: request.user_id + request.user). O da uyumludur; bu tarama
    # yalnizca OKUMAK yerine kullanan yerleri yakalamalidir.
    ALLOWED_WRITERS = {"app/core/security.py", "app/admin/web.py"}
    offenders = []
    for rel in files:
        if rel.replace("\\", "/") in ALLOWED_WRITERS:
            continue
        src = (root / rel).read_text(encoding="utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError:  # pragma: no cover
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            if node.attr not in {"user", "current_user_id"}:
                continue
            if not (isinstance(node.value, ast.Name) and node.value.id == "request"):
                continue
            offenders.append(f"{rel}:{node.lineno} request.{node.attr}")
    assert offenders == [], f"request.user yok: {offenders}"


def test_backup_missing_mongodump_is_503_not_500(client, monkeypatch):
    """mongodump kurulu degilken 500 degil 503 (yapilandirma eksigi).

    Ayrintili surum ve admin fixture'i tests/test_api_backup.py icinde
    (TestCreateBackup::test_missing_mongodump_returns_503); buradaki kopya
    o dosyadan daha zayifti (403'e dusup 503 yolunu hic olusturmuyordu).
    """
    import subprocess

    from tests.conftest import auth_headers
    from tests.conftest import login_and_token
    from tests.conftest import register_user

    register_user(client)
    token = login_and_token(client)

    def _boom(*_a, **_kw):
        raise FileNotFoundError("mongodump")

    monkeypatch.setattr(subprocess, "run", _boom)

    resp = client.post("/api/backup", headers=auth_headers(token))
    # Normal kullanici admin olmadigi icil 403 doner. Buradaki amaç 500
    # OLMADIGINI gormek: 503'a dusmemiz mongodump kontrolune ulasmamizi
    # gosterir, 403 ise erisim katmani tarafindan kesildigini.
    assert resp.status_code in (403, 503), resp.get_data(as_text=True)
    assert resp.status_code != 500


def test_ai_dashboard_uses_real_audit_logger():
    """AI sulama komutu DENETIM KAYDI yazmaliydi ama yazmiyordu.

    9.46: `from app.services.audit import log as audit_log` -> modulde
    `log` adi bir sey YOK, ImportError her zaman firlatiyordu ve
    `except: pass` sessizce yutuyordu. AI komutlarinin hicbir denetim
    kaydi tutulmuyordu; ucun docstring'i ise "audit" vaat ediyordu.
    """
    from app.services.audit import AuditLogger

    assert hasattr(AuditLogger, "log"), "AuditLogger.log kaybolmus"

    from pathlib import Path

    import ai.api.dashboard as dash

    src = Path(dash.__file__).read_text(encoding="utf-8")
    assert "import log as audit_log" not in src, "yanlis import geri geldi"
    assert "AuditLogger.log(" in src, "denetim kaydi cagrisi kaldirildi"


def test_audit_module_has_no_dead_helpers():
    """app/services/audit.py'de kullanilmayan yardimcilar silinmisti.

    Silinenler: log_login, log_logout, log_create, log_update, log_delete,
    log_api_call. Hepsi yalnizca kendi taniminda geciyordu; login akisi
    dogrudan AuditLogger.log(..., ip_address=...) cagriyor.
    """
    import app.services.audit as audit_mod

    dead = [
        "log_login",
        "log_logout",
        "log_create",
        "log_update",
        "log_delete",
        "log_api_call",
    ]
    still = [n for n in dead if hasattr(audit_mod, n)]
    assert still == [], f"olu yardimcilar hala mevcut: {still}"


def test_no_module_imports_nonexistent_audit_log():
    """Guvenlik agi: `from app.services.audit import log` bir daha yazilmasin.

    Bu satir sessizce calismayan bir ImportError + `except: pass`
    uretiyordu; oylesi import'lar gorunmez sekilde ozelligi olu
    birakir. Statik tarama ile yakalanir.
    """
    import ast
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    files = subprocess.run(
        ["git", "ls-files", "app/*.py", "ai/*.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    offenders = []
    for rel in files:
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.module != "app.services.audit":
                continue
            for alias in node.names:
                if alias.name == "log":
                    offenders.append(f"{rel}:{node.lineno}")
    assert offenders == [], f"olmayan 'log' import ediliyor: {offenders}"
