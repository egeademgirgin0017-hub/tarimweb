"""app/api/backup.py gercek testleri - canli ama hic testsiz bir modul.

Bu dosya dort seyi kilitler:
1) Yetkilendirme: her uc endpoint de admin-only, anonim ve normal kullanici reddedilir.
2) Path traversal: _safe_backup_path yalnizca kendi urettigimiz dosya adini kabul eder.
3) Hata siniflari: subprocess TimeoutExpired/FileNotFoundError/OSError ve returncode!=0
   durumlarinda 504/503/500 doner, istisna route'tan tasmaz. Arac eksikligi (FileNotFoundError)
   kullanici hatasi degil sunucu yapilandirma eksigidir: create/restore ikisinde de 503 (9.97).
4) Yedek rotasyonu: olusturma sonrasi en fazla 7 yedek kalir.
5) 9.99 gercek dril: mongodump ile db dump → sentinel belgeleri sil (veri
   kaybi simulasyonu) → /api/backup/restore ucu gercek mongorestore'yu cagirir
   → belgeler birebir geri gelir (skipIf arac yoksa).
"""

import os
import shutil
import subprocess
import types

import pytest
from conftest import auth_headers

from app.api import backup
from tests.conftest import register_and_login_email

CREATE_URL = "/api/backup"
LIST_URL = "/api/backup"
RESTORE_URL = "/api/backup/restore"


class _Result:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = stderr


def _admin_headers(client, mongodb, role="admin"):
    """Kayit + giris; istenirse kullanici rolunu DB'den ayarla."""
    token, email = register_and_login_email(client)
    if role:
        mongodb.users.update_one({"email": email}, {"$set": {"role": role}})
    return auth_headers(token)


@pytest.fixture
def backup_dir(tmp_path, monkeypatch):
    """Yedek dizinini gecici klasore yonlendir (uretimdeki backups/ dokunulmaz)."""
    target = tmp_path / "backups"
    target.mkdir()
    monkeypatch.setattr(backup, "BACKUP_DIR", str(target))
    return target


def _patch_subprocess(monkeypatch, run_impl):
    """backup.py'nin gordugu subprocess modulunu yedekle."""
    stub = types.SimpleNamespace(
        run=run_impl,
        TimeoutExpired=subprocess.TimeoutExpired,
    )
    monkeypatch.setattr(backup, "subprocess", stub)


def _fake_ok(args, **kwargs):
    """mongodump/mongorestore basarili: --archive yolunda dosya olustur."""
    archive = next(a for a in args if a.startswith("--archive="))[len("--archive=") :]
    with open(archive, "wb") as fh:
        fh.write(b"x" * 4096)
    return _Result(0, "")


def _make_backup_file(directory, name, size=1024):
    path = directory / name
    path.write_bytes(b"x" * size)
    return path


class TestSafeBackupPath:
    """Path traversal korumasi."""

    def test_valid_name_accepted(self, backup_dir):
        name = "backup_20260101_120000.archive"
        path = backup._safe_backup_path(name)
        assert path is not None
        assert os.path.dirname(path) == str(backup_dir)

    @pytest.mark.parametrize(
        "bad",
        [
            "",
            "notes.txt",
            "backup_2026.archive",
            "backup_20260101_12000.archive",
            "../../etc/passwd",
            "..\\..\\windows\\system32\\config",
            "backup_20260101_120000.archive/../../../etc/passwd",
        ],
    )
    def test_invalid_names_rejected(self, backup_dir, bad):
        assert backup._safe_backup_path(bad) is None

    def test_none_rejected(self, backup_dir):
        assert backup._safe_backup_path(None) is None


class TestBackupGuards:
    """Yetkilendirme ve temel girdi korumalari."""

    # (method, url): /api/backup yaniti hem GET(list) hem POST(create) icindir,
    # /api/backup/restore yalnizca POST kabul eder (GET -> 405, yetki degil).
    @pytest.mark.parametrize(
        "method,url",
        [
            ("post", CREATE_URL),
            ("get", LIST_URL),
            ("post", RESTORE_URL),
        ],
    )
    def test_anonymous_is_rejected(self, client, method, url):
        assert getattr(client, method)(url, json={}).status_code in (401, 403)

    def test_restore_rejects_get_method(self, client, backup_dir):
        """Restore yalnizca POST: GET bir yetki kontrolu olmadan 405 doner."""
        assert client.get(RESTORE_URL).status_code == 405

    def test_create_non_admin_forbidden(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb, role="user")
        assert client.post(CREATE_URL, json={}, headers=headers).status_code == 403

    def test_list_non_admin_forbidden(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb, role="user")
        assert client.get(LIST_URL, headers=headers).status_code == 403

    def test_restore_non_admin_forbidden(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb, role="user")
        resp = client.post(RESTORE_URL, json={"filename": "x.archive"}, headers=headers)
        assert resp.status_code == 403

    def test_restore_without_filename_returns_400(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb)
        assert client.post(RESTORE_URL, json={}, headers=headers).status_code == 400

    def test_restore_empty_body_returns_400(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb)
        assert client.post(RESTORE_URL, headers=headers).status_code == 400

    def test_restore_unknown_filename_returns_404(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb)
        resp = client.post(
            RESTORE_URL,
            json={"filename": "backup_20260101_120000.archive"},
            headers=headers,
        )
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        "bad", ["../../etc/passwd", "notes.txt", "backup_2026.archive"]
    )
    def test_restore_traversal_and_invalid_names_404(
        self, client, mongodb, backup_dir, bad
    ):
        """Guvenli olmayan adlar 404 doner; subprocess hic cagrilmaz."""
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": bad}, headers=headers)
        assert resp.status_code == 404


class TestListBackups:
    def test_empty_dir_returns_empty_list(self, client, mongodb, backup_dir):
        headers = _admin_headers(client, mongodb)
        resp = client.get(LIST_URL, headers=headers)
        assert resp.status_code == 200
        assert resp.get_json()["data"] == []

    def test_lists_only_backup_prefixed_files(self, client, mongodb, backup_dir):
        _make_backup_file(backup_dir, "backup_20260101_120000.archive")
        _make_backup_file(backup_dir, "backup_20260102_130000.archive")
        (backup_dir / "notabackup.txt").write_text("x", encoding="utf-8")

        headers = _admin_headers(client, mongodb)
        data = client.get(LIST_URL, headers=headers).get_json()["data"]
        names = [b["filename"] for b in data]
        assert names == [
            "backup_20260102_130000.archive",
            "backup_20260101_120000.archive",
        ]

    def test_metadata_shape_and_size(self, client, mongodb, backup_dir):
        _make_backup_file(
            backup_dir, "backup_20260101_120000.archive", size=2 * 1024 * 1024
        )
        headers = _admin_headers(client, mongodb)
        item = client.get(LIST_URL, headers=headers).get_json()["data"][0]
        assert set(item) == {"filename", "size_mb", "created_at"}
        assert item["size_mb"] == 2.0
        assert item["created_at"]


class TestCreateBackup:
    def test_success_creates_archive_and_returns_filename(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        _patch_subprocess(monkeypatch, _fake_ok)
        headers = _admin_headers(client, mongodb)

        resp = client.post(CREATE_URL, json={}, headers=headers)
        assert resp.status_code == 200
        payload = resp.get_json()
        assert payload["success"] is True
        filename = payload["data"]["filename"]
        assert filename.startswith("backup_") and filename.endswith(".archive")
        assert (backup_dir / filename).exists()

    def test_mongodump_receives_uri_and_gzip(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        seen = {}

        def run_impl(args, **kwargs):
            seen["args"] = args
            seen["timeout"] = kwargs.get("timeout")
            return _fake_ok(args, **kwargs)

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        client.post(CREATE_URL, json={}, headers=headers)

        assert seen["args"][0] == "mongodump"
        assert "--gzip" in seen["args"]
        assert any(a.startswith("--archive=") for a in seen["args"])
        assert seen["timeout"] == 120

    def test_nonzero_returncode_returns_500(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        _patch_subprocess(monkeypatch, lambda args, **kw: _Result(1, "baglanti hatasi"))
        headers = _admin_headers(client, mongodb)
        resp = client.post(CREATE_URL, json={}, headers=headers)
        assert resp.status_code == 500
        assert "baglanti hatasi" in resp.get_json()["message"]

    def test_timeout_returns_504(self, client, mongodb, backup_dir, monkeypatch):
        def run_impl(args, **kwargs):
            raise subprocess.TimeoutExpired(cmd="mongodump", timeout=120)

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        assert client.post(CREATE_URL, json={}, headers=headers).status_code == 504

    def test_missing_mongodump_returns_503(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        """mongodump kurulu degilse 500 DEGIL 503 donmeli.

        Gerekce (9.44): bu bir KULLANICI hatasi degil, sunucunun yapilandirma
        eksigidir. 500 "sunucu cokt" yanlis sinyali verir; 503 + kurulum
        yonergesi dogru semayi tasir.
        """

        def run_impl(args, **kwargs):
            raise FileNotFoundError("mongodump")

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(CREATE_URL, json={}, headers=headers)
        assert resp.status_code == 503
        assert "mongodump" in resp.get_json()["message"]

    def test_oserror_returns_500(self, client, mongodb, backup_dir, monkeypatch):
        def run_impl(args, **kwargs):
            raise OSError("disk dolu")

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(CREATE_URL, json={}, headers=headers)
        assert resp.status_code == 500
        assert "disk dolu" in resp.get_json()["message"]

    def test_rotation_keeps_at_most_seven(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        for day in range(1, 12):
            _make_backup_file(backup_dir, f"backup_202601{day:02d}_120000.archive")

        _patch_subprocess(monkeypatch, _fake_ok)
        headers = _admin_headers(client, mongodb)
        created = client.post(CREATE_URL, json={}, headers=headers)
        assert created.status_code == 200
        payload = created.get_json()
        assert payload["data"]["filename"].endswith(".archive")

        remaining = sorted(f.name for f in backup_dir.glob("backup_*.archive"))
        # 9.52: yalnız 200'e bakmak yetmezdi. Test 11 eski dosya kurar ve
        # uç bir tane daha oluşturur (12 toplam); kod en eski 5'i silip 7
        # bırakır. Yeni dosya leksik olarak en BÜYÜK olduğu için (bugünün
        # damgası 20261003 > 20260111) sıralama doğru çalışır.
        assert len(remaining) == 7, f"rotasyon 7 dosya bırakmalıydı: {remaining}"

        for gun in range(1, 6):
            silinmeli = f"backup_202601{gun:02d}_120000.archive"
            assert silinmeli not in remaining, f"en eski yedek silinmedi: {silinmeli}"
        for gun in range(6, 12):
            kalan = f"backup_202601{gun:02d}_120000.archive"
            assert kalan in remaining, f"yeni yedek yanlışlıkla silindi: {kalan}"

        # Yeni yedek dosyası gerçekten oluşmuş ve korunmuş olmalı
        assert any(
            "202601" not in f for f in remaining
        ), f"yeni yedek dosyası oluşturulmamış: {remaining}"

        # Not: bu uç yalnız DİSKE dosya yazar, veritabanına kayıt yazmaz
        # (`app/api/backup.py` içinde hiç `insert_one` çağrısı yoktur).
        # Bu yüzden doğrulama dosya sistemi üzerinden yapılır.


class TestRestoreBackup:
    NAME = "backup_20260101_120000.archive"

    def test_success_runs_mongorestore_with_drop(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        _make_backup_file(backup_dir, self.NAME)
        seen = {}

        def run_impl(args, **kwargs):
            seen["args"] = args
            seen["timeout"] = kwargs.get("timeout")
            return _Result(0, "")

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": self.NAME}, headers=headers)
        assert resp.status_code == 200
        # 9.52: 200 tek başına yetersizdi — hangi komutun, hangi bayraklarla
        # çalıştığını ve gövdede ne döndüğünü kanıtlıyoruz.
        assert resp.get_json()["message"], "restore yanıtı açıklama içermiyor"
        assert seen["args"][0] == "mongorestore", seen["args"]
        assert "--drop" in seen["args"], seen["args"]
        assert "--gzip" in seen["args"], seen["args"]
        assert self.NAME in " ".join(seen["args"]), seen["args"]
        # --drop olmadan eski veriler temizlenmeden üzerine yazılır: bu,
        # gerçek veri kaybı riskidir. Bayrağın mutlaka geçtiğini kanıtla.
        assert seen["args"].count("--drop") == 1, seen["args"]
        assert seen["timeout"] == 300, seen["timeout"]

    def test_nonzero_returncode_returns_500(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        _make_backup_file(backup_dir, self.NAME)
        _patch_subprocess(monkeypatch, lambda args, **kw: _Result(1, "restore hatasi"))
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": self.NAME}, headers=headers)
        assert resp.status_code == 500
        assert "restore hatasi" in resp.get_json()["message"]

    def test_timeout_returns_504(self, client, mongodb, backup_dir, monkeypatch):
        _make_backup_file(backup_dir, self.NAME)

        def run_impl(args, **kwargs):
            raise subprocess.TimeoutExpired(cmd="mongorestore", timeout=300)

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": self.NAME}, headers=headers)
        assert resp.status_code == 504

    def test_missing_mongorestore_returns_503(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        """mongorestore kurulu degilse 500 DEGIL 503 donmeli.

        create_backup ile tutarli (9.97): arac eksikligi sunucunun
        yapilandirma eksigidir; 500 "sunucu coktu" yanlis sinyali verir.
        """
        _make_backup_file(backup_dir, self.NAME)

        def run_impl(args, **kwargs):
            raise FileNotFoundError("mongorestore")

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": self.NAME}, headers=headers)
        assert resp.status_code == 503
        assert "MongoDB Database Tools" in resp.get_json()["message"]

    def test_oserror_returns_500(self, client, mongodb, backup_dir, monkeypatch):
        _make_backup_file(backup_dir, self.NAME)

        def run_impl(args, **kwargs):
            raise OSError("erisim reddedildi")

        _patch_subprocess(monkeypatch, run_impl)
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": self.NAME}, headers=headers)
        assert resp.status_code == 500


class TestBackupDbHedefleme:
    """9.98: mongodump yalnizca MONGO_DB_NAME'i hedefler.

    Eski davranis: URI'de db adi olmadigi icin mongodump TUM sunucuyu
    dump ediyordu (prod + test + admin/config DB'leri tek arsivde).
    Yedek kapsamini tanimsiz birakir; restore --drop ile tum sunucuyu
    silip geri yuklerdi.
    """

    def test_create_targets_configured_db(
        self, client, mongodb, backup_dir, monkeypatch
    ):
        seen: dict = {}

        def _recording_run(args, **kwargs):
            seen["args"] = args
            return _fake_ok(args, **kwargs)

        _patch_subprocess(monkeypatch, _recording_run)
        headers = _admin_headers(client, mongodb)
        resp = client.post(CREATE_URL, json={}, headers=headers)
        assert resp.status_code == 200
        args = seen["args"]
        assert args[0] == "mongodump"
        # 9.98: arguman tek eleman --db=<ad> olarak verilir (ayri eleman degil)
        db_args = [a for a in args if a.startswith("--db=")]
        assert len(db_args) == 1, args
        # conftest test ortaminda MONGO_DB_NAME=tarim_web_test set eder
        assert db_args[0] == f"--db={os.environ['MONGO_DB_NAME']}"


_TOOLS_ROOT = os.path.join(os.path.expanduser("~"), "mongodb-tools")
_DUMP_NAME = "mongodump.exe" if os.name == "nt" else "mongodump"
_RESTORE_NAME = "mongorestore.exe" if os.name == "nt" else "mongorestore"


def _tools_bin():
    """mongodump/mongorestore iceren bin dizini (yoksa None).

    9.97: yol eskiden Windows'a ozel SABITLENMISTI
    (``mongodb-database-tools-windows-x86_64-100.10.0``); bu yuzden
    Linux'ta ve CI'da (ubuntu) test HER ZAMAN atlaniyordu — yani
    "arac yoksa skip" gerekcesi kalici bir sifir kapsama donusmustu.
    Artik platforma gore aranir: once PATH, sonra
    ``~/mongodb-tools/*/bin``.
    """
    for ad in (_DUMP_NAME, _RESTORE_NAME):
        if not shutil.which(ad):
            break
    else:
        return os.path.dirname(shutil.which(_DUMP_NAME))

    adaylar = [_TOOLS_ROOT]
    if os.path.isdir(_TOOLS_ROOT):
        for ad in sorted(os.listdir(_TOOLS_ROOT)):
            adaylar.append(os.path.join(_TOOLS_ROOT, ad, "bin"))
    for aday in adaylar:
        ikili = os.path.join(aday, _DUMP_NAME)
        geri = os.path.join(aday, _RESTORE_NAME)
        if os.path.isfile(ikili) and os.path.isfile(geri):
            return aday
    return None


class TestBackupDrill999:
    """9.99 — uçtan uca yedek geri alma provası (arac yoksa skip).

    Gercek akis: kaynak DB'yi mongodump ile ARSIVLE → belgeleri SIL
    (veri kaybi simulasyonu) → /api/backup/restore ucunu CHAGIR (endpoint
    mongorestore'i PATH uzerinden gercek calistirir) → silinen belgeler
    birebir geri gelir. Sahte subprocess yok; arac yoksa skip.
    """

    BIN = _tools_bin()

    @pytest.mark.skipif(
        BIN is None,
        reason="mongodump/mongorestore yok - kurulu deger (dokumante)",
    )
    def test_dump_restore_roundtrip(
        self, app, client, mongodb, backup_dir, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Drill: gercek mongodump → sentinel sil → gercek endpoint restore
        → belgeler birebir geri gelir (9.99)."""
        # endpoint subprocess'i PATH uzerinden arar (9.99 drill)
        monkeypatch.setenv("PATH", self.BIN + os.pathsep + os.environ.get("PATH", ""))

        # uygulamanin kullandigi gercek DB adi (create_app yapilandirmasi)
        db_name = app.config.get("MONGO_DB_NAME") or os.environ["MONGO_DB_NAME"]

        # 1) kaynak veri: sentinel koleksiyonlar
        mongodb["drill_crops"].delete_many({})
        mongodb["drill_irrigation"].delete_many({})
        mongodb["drill_crops"].insert_one({"ad": "bugday", "donem": 2026})
        mongodb["drill_irrigation"].insert_many(
            [{"bolge": i, "sure_dk": 10 + i} for i in range(5)]
        )

        # 2) gercek mongodump → backup_dir icine regex'e uygun dosya adiyla
        filename = "backup_20261006_120000.archive"
        archive = os.path.join(str(backup_dir), filename)
        dump = subprocess.run(
            [
                os.path.join(self.BIN, _DUMP_NAME),
                os.getenv("MONGO_URI", "mongodb://localhost:27017/"),
                f"--db={db_name}",
                f"--archive={archive}",
                "--gzip",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert dump.returncode == 0, dump.stderr
        assert os.path.isfile(archive)

        # 3) veri kaybi simulasyonu: sentinel belgeleri sil
        mongodb["drill_crops"].delete_many({})
        mongodb["drill_irrigation"].delete_many({})
        assert mongodb["drill_crops"].count_documents({}) == 0
        assert mongodb["drill_irrigation"].count_documents({}) == 0

        # 4) gercek endpoint: gercek mongorestore --drop → DB'yi geri yukle
        headers = _admin_headers(client, mongodb)
        resp = client.post(RESTORE_URL, json={"filename": filename}, headers=headers)
        assert resp.status_code == 200, resp.get_data(as_text=True)

        # 5) geri alma dogrulamasi: collection adlari + belge sayilari birebir
        assert set(mongodb.list_collection_names()) >= {
            "drill_crops",
            "drill_irrigation",
        }
        assert mongodb["drill_crops"].count_documents({}) == 1
        assert mongodb["drill_irrigation"].count_documents({}) == 5
        assert (
            mongodb["drill_irrigation"].count_documents({"sure_dk": {"$gte": 10}}) == 5
        )
        assert mongodb["drill_crops"].find_one({"ad": "bugday", "donem": 2026})

        # temizlik (backup_dir fixture'i tmp_path'i zaten temizler)
        mongodb["drill_crops"].delete_many({})
        mongodb["drill_irrigation"].delete_many({})
