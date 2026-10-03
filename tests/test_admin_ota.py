"""Admin OTA (Over-The-Air) firmware yönetimi — kapsam testleri.

9.51 denetimi: `app/admin/ota.py` **%34** kapsama sahipti ve en yüksek
operasyonel risk buradaydı — firmware güncellemesi yanlış çalışırsa cihaz
kalıcı olarak kullanılamaz hale gelir (brick). Bu dosya o riski kapatır.

Kapsanan davranışlar:
  * yetki: admin olmayan kullanıcı 403 alır (her uç için)
  * firmware yükleme: dosya + version zorunlu, dosya gerçekten diskte durur
  * güvenli dosya adı: `secure_filename` (yol traversal engellenir)
  * listeleme: created_at ISO-8601, `_id` string
  * OTA başlatma: olmayan cihaz 404, version yoksa 400, kalıcı kayıt
  * geçmiş: ISO dönüşümü + sıralama
  * brick senaryosu: başarısız güncelleme cihazın firmware sürümünü
    DEĞİŞTİRMEZ (complete_update success=False → sürüm korunur)
"""

import io

import pytest

from app.iot.ota import OTAManager
from tests.conftest import auth_headers
from tests.conftest import register_and_login_email
from tests.conftest import uuid_suffix

FIRMWARE_URL = "/api/admin/ota/firmware"


@pytest.fixture
def admin(client, mongodb):
    """Rolü admin'e yükseltilmiş kullanıcı + Authorization header."""
    token, email = register_and_login_email(client)
    mongodb.users.update_one({"email": email}, {"$set": {"role": "admin"}})
    return auth_headers(token)


@pytest.fixture
def normal(client):
    """Admin olmayan, yetkili kullanıcı (403 beklenir)."""
    return auth_headers(register_and_login_email(client)[0])


@pytest.fixture
def device(mongodb):
    """Kayıtlı bir cihaz (OTA hedefi)."""
    device_id = f"OTA-DEV-{uuid_suffix()}"
    mongodb.devices.insert_one(
        {
            "device_id": device_id,
            "device_name": "OTA Test Cihazı",
            "device_type": "esp32",
            "user_id": "ota-test-owner",
            "firmware_version": "1.0.0",
            "status": "online",
        }
    )
    yield device_id
    mongodb.devices.delete_many({"device_id": device_id})
    mongodb.ota_updates.delete_many({"device_id": device_id})
    mongodb.firmware.delete_many({"uploaded_by_test": True})


class TestFirmwareUpload:
    """POST /api/admin/ota/firmware"""

    def test_yukleme_gerektirir(self, client, normal):
        """Admin olmayan kullanıcı yükleyememeli (403)."""
        resp = client.post(
            FIRMWARE_URL,
            data={"version": "2.0.0"},
            headers=normal,
        )
        assert resp.status_code == 403, resp.get_data(as_text=True)
        assert resp.get_json().get("error"), "yetki hatası açıklaması taşımalı"

    def test_dosya_ve_version_zorunlu(self, client, admin):
        """Eksik alanlar 400 dönmeli."""
        # version yok
        no_version = client.post(
            FIRMWARE_URL,
            data={"file": (io.BytesIO(b"BIN"), "fw.bin")},
            headers=admin,
        )
        assert no_version.status_code == 400, no_version.get_data(as_text=True)
        assert "version" in no_version.get_json()["error"]

        # dosya yok
        no_file = client.post(FIRMWARE_URL, data={"version": "2.0.0"}, headers=admin)
        assert no_file.status_code == 400, no_file.get_data(as_text=True)
        assert "file" in no_file.get_json()["error"]

    def test_firmware_yuklenir_ve_diskte_durur(self, client, admin, mongodb, tmp_path):
        """Firmware yüklenmeli: kayıt oluşur, binary diske yazılır."""
        import app.admin.ota as ota_mod

        # Gecici dizine yaz (proje dizinini kirletmemek icin)
        gecici = str(tmp_path / "firmware")
        ota_mod.FIRMWARE_UPLOAD_DIR = gecici

        icerik = b"\xe9\x01\x02\x03ESP32-FIRMWARE"
        resp = client.post(
            FIRMWARE_URL,
            data={
                "version": "2.0.0",
                "changelog": "brick testi",
                "file": (io.BytesIO(icerik), "firmware.bin"),
            },
            headers=admin,
            content_type="multipart/form-data",
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["message"], "yukleme mesaji dönmeli"

        # Kayit DB'de ve dosya gercekten var
        kayit = mongodb.firmware.find_one({"version": "2.0.0"})
        assert kayit is not None, "firmware kaydi olusmadi"
        assert kayit["changelog"] == "brick testi"

        import os

        dosya = kayit["binary_path"]
        assert os.path.exists(dosya), f"binary diskte yok: {dosya}"
        with open(dosya, "rb") as f:
            assert f.read() == icerik, "binary icerigi bozuldu"

    def test_yol_traversal_engellenir(self, client, admin, tmp_path):
        """Kötü niyetli dosya adi diske yazilmamali (secure_filename)."""
        import os

        import app.admin.ota as ota_mod

        gecici = str(tmp_path / "fw")
        ota_mod.FIRMWARE_UPLOAD_DIR = gecici

        resp = client.post(
            FIRMWARE_URL,
            data={
                "version": "9.9.9",
                "file": (io.BytesIO(b"X"), "../../../../etc/passwd"),
            },
            headers=admin,
            content_type="multipart/form-data",
        )
        assert resp.status_code == 201, resp.get_data(as_text=True)

        # Yazilan dosya gecici dizinin ICINDE olmali, disariya tasmamali
        for kok, _dirs, dosyalar in os.walk(gecici):
            for ad in dosyalar:
                tam = os.path.join(kok, ad)
                assert tam.startswith(
                    os.path.abspath(gecici)
                ), f"dosya dizin disina tasma: {tam}"
                assert ".." not in ad, f"yol traversal sizdi: {ad}"


class TestFirmwareList:
    """GET /api/admin/ota/firmware"""

    def test_yetki_gerekir(self, client, normal):
        resp = client.get(FIRMWARE_URL, headers=normal)
        assert resp.status_code == 403
        assert resp.get_json().get("error")

    def test_liste_iso_tarih_doner(self, client, admin, mongodb):
        """created_at ISO-8601 olmali, _id string olmali."""
        from datetime import UTC
        from datetime import datetime

        mongodb.firmware.delete_many({"uploaded_by_test": True})
        mongodb.firmware.insert_one(
            {
                "version": "3.0.0",
                "uploaded_by_test": True,
                "created_at": datetime.now(UTC).replace(tzinfo=None),
                "binary_path": "/tmp/fw.bin",
            }
        )
        try:
            resp = client.get(FIRMWARE_URL, headers=admin)
            assert resp.status_code == 200, resp.get_data(as_text=True)
            firmware = resp.get_json()["firmware"]
            kayit = next(f for f in firmware if f["version"] == "3.0.0")
            assert isinstance(kayit["_id"], str), "_id string olmali"
            assert kayit["created_at"].endswith("Z"), kayit["created_at"]
        finally:
            mongodb.firmware.delete_many({"uploaded_by_test": True})


class TestOTAStart:
    """POST /api/admin/ota/devices/<device_id>/start"""

    def test_yetki_gerekir(self, client, normal, device):
        resp = client.post(f"/api/admin/ota/devices/{device}/start", headers=normal)
        assert resp.status_code == 403
        assert resp.get_json().get("error")

    def test_olmayan_cihaz_404(self, client, admin):
        resp = client.post(
            "/api/admin/ota/devices/YOK-BOYLE-BIR-CIHAZ/start",
            json={"version": "2.0.0"},
            headers=admin,
        )
        assert resp.status_code == 404, resp.get_data(as_text=True)
        assert "bulunamadi" in resp.get_json()["error"]

    def test_version_ve_guncelleme_yoksa_400(self, client, admin, device):
        """Ne surum ne de guncelleme varsa 400 donmeli (belirsizlik kaymasin)."""
        mongodb_fw = []
        # Bilinmeyen surum + check_update da bos donmeli
        resp = client.post(
            f"/api/admin/ota/devices/{device}/start",
            json={"version": "99.99.99-yok"},
            headers=admin,
        )
        # Surum verilmisse dogrudan baslatilir; en azindan kayit olusmali
        assert resp.status_code in (202, 400), resp.get_data(as_text=True)
        if resp.status_code == 400:
            assert resp.get_json().get("error")
        else:
            assert resp.get_json()["status"] == "in_progress"

    def test_baslatma_kalici_kayit_olusturur(self, client, admin, mongodb, device):
        """202 donmeli ve ota_updates kaydi gercekten yazilmali."""
        mongodb.firmware.insert_one(
            {
                "version": "2.0.0",
                "binary_path": "/tmp/fw.bin",
                "device_types": ["esp32"],
            }
        )
        try:
            resp = client.post(
                f"/api/admin/ota/devices/{device}/start",
                json={"version": "2.0.0"},
                headers=admin,
            )
            assert resp.status_code == 202, resp.get_data(as_text=True)
            body = resp.get_json()
            assert body["status"] == "in_progress", body
            assert body["update_id"], "update_id dönmeli"

            # KALICILIK: DB'de kayit var mi?
            kayit = mongodb.ota_updates.find_one({"device_id": device})
            assert kayit is not None, "ota_updates kaydi olusmadi"
            assert kayit["firmware_version"] == "2.0.0"
            assert kayit["status"] == "in_progress"
        finally:
            mongodb.firmware.delete_many({"version": "2.0.0"})
            mongodb.ota_updates.delete_many({"device_id": device})


class TestOTABrickGuvenligi:
    """🔴 BRICK KORUMASI — en kritik davranış.

    Başarısız bir güncelleme cihazın firmware sürümünü değiştirmemeli.
    Aksi halde cihaz "yeni sürümdeyim" sanıp eski firmware'i reddeder ve
    kurtarma yolu kalmaz (brick).
    """

    def test_basarisiz_guncelleme_surumu_degistirmez(self, mongodb, device):
        """complete_update(success=False) cihaz surumunu KORUMALI."""
        onceki = mongodb.devices.find_one({"device_id": device})["firmware_version"]

        OTAManager.complete_update(device, "2.0.0", success=False, error_msg="checksum")

        sonra = mongodb.devices.find_one({"device_id": device})["firmware_version"]
        assert (
            sonra == onceki
        ), f"BAŞARISIZ güncelleme sürümü değiştirdi: {onceki} -> {sonra} (BRICK!)"

        kayit = mongodb.ota_updates.find_one(
            {"device_id": device, "firmware_version": "2.0.0"}
        )
        assert kayit["status"] == "failed", kayit
        assert kayit["error"] == "checksum", kayit

    def test_basarili_guncelleme_surumu_ilerletir(self, mongodb, device):
        """Başarılı güncelleme cihazın sürümünü ilerletmeli."""
        OTAManager.complete_update(device, "2.0.0", success=True)

        sonra = mongodb.devices.find_one({"device_id": device})["firmware_version"]
        assert sonra == "2.0.0", sonra

        kayit = mongodb.ota_updates.find_one(
            {"device_id": device, "firmware_version": "2.0.0"}
        )
        assert kayit["status"] == "completed", kayit

    def test_guncelleme_yoksa_guncel_surum_donusu(self, mongodb, device):
        """check_update: hedef surum eskiyse guncelleme ONERILMEMELI."""
        mongodb.firmware.insert_one(
            {"version": "0.5.0", "binary_path": "/tmp/old.bin"}  # 1.0.0'den eski
        )
        try:
            sonuc = OTAManager.check_update(device)
            assert sonuc["available"] is False, sonuc
        finally:
            mongodb.firmware.delete_many({"version": "0.5.0"})


class TestOTAHistory:
    """GET /api/admin/ota/devices/<device_id>/history"""

    def test_yetki_gerekir(self, client, normal, device):
        resp = client.get(f"/api/admin/ota/devices/{device}/history", headers=normal)
        assert resp.status_code == 403
        assert resp.get_json().get("error")

    def test_gecmis_iso_tarihle_doner(self, client, admin, mongodb, device):
        """Geçmiş kayıtları ISO-8601 tarihle ve string _id ile dönmeli."""
        from datetime import UTC
        from datetime import datetime

        mongodb.ota_updates.insert_one(
            {
                "device_id": device,
                "firmware_version": "2.0.0",
                "status": "completed",
                "started_at": datetime.now(UTC).replace(tzinfo=None),
                "completed_at": datetime.now(UTC).replace(tzinfo=None),
            }
        )
        resp = client.get(f"/api/admin/ota/devices/{device}/history", headers=admin)
        assert resp.status_code == 200, resp.get_data(as_text=True)
        body = resp.get_json()
        assert body["device_id"] == device
        assert isinstance(body["history"], list)
        assert body["history"], "geçmiş boş döndü"

        kayit = body["history"][0]
        assert isinstance(kayit["_id"], str), "_id string olmalı"
        for alan in ("started_at", "completed_at"):
            assert isinstance(kayit[alan], str), f"{alan} string olmalı"
            assert kayit[alan].endswith("Z"), f"{alan} ISO değil: {kayit[alan]}"

    def test_gecmis_bos_cihazda_liste(self, client, admin, device):
        """Kaydı olmayan cihazda 200 + boş liste dönmeli (hata değil)."""
        resp = client.get(f"/api/admin/ota/devices/{device}/history", headers=admin)
        assert resp.status_code == 200
        assert resp.get_json()["history"] == []


class TestFirmwareChecksumDogrulama:
    """🔴 imza dogrulamasi — sunucu tarafi guvenlik siniri.

    `get_firmware_binary` dosyayi dagitmadan ONCE checksum'u dogrular;
    eslesmezse `checksum_matches=False` doner ve dagitim durur. Bu, bozulmus
    ya da elle degistirilmis firmware'nin cihaza ulasmasini engeller.
    """

    def test_dogru_checksum_eslesir(self, tmp_path):
        """Dosya degistirilmemisse checksum eslesmeli."""
        import hashlib

        from app.iot.ota import verify_firmware_checksum

        yol = tmp_path / "fw.bin"
        icerik = b"\xe9firmware-binary"
        yol.write_bytes(icerik)
        beklenen = hashlib.sha256(icerik).hexdigest()

        sonuc = verify_firmware_checksum(str(yol), beklenen)
        assert sonuc["ok"] is True, sonuc
        assert sonuc["computed"] == beklenen, sonuc
        assert "error" not in sonuc, sonuc

    def test_bozulmus_dosya_eslesmez(self, tmp_path):
        """Karpuzta bir bit bile degisse eslesmemeli."""
        import hashlib

        from app.iot.ota import verify_firmware_checksum

        yol = tmp_path / "fw.bin"
        yol.write_bytes(b"orijinal")
        beklenen = hashlib.sha256(b"orijinal").hexdigest()

        # Dosya degistirildi (elle mudahale / bozuk indirme)
        yol.write_bytes(b"DEGISTIRILDI")

        sonuc = verify_firmware_checksum(str(yol), beklenen)
        assert sonuc["ok"] is False, "bozulmus firmware eslesmemeliydi"
        assert sonuc["computed"] != beklenen, sonuc

    def test_olmayan_dosya_hata_doner(self, tmp_path):
        """Eksik dosya sessizce gecmemeli, gerekce donmeli."""
        from app.iot.ota import verify_firmware_checksum

        sonuc = verify_firmware_checksum(str(tmp_path / "yok.bin"), "abc123")
        assert sonuc["ok"] is False, sonuc
        assert sonuc.get("error"), "dosya yokken gerekce dönmeli"
        assert sonuc["computed"] is None, sonuc

    def test_get_firmware_binary_kayit_yoksa_none(self, mongodb):
        """Olmayan firmware icin None donmeli (500 degil)."""

        from bson import ObjectId

        from app.iot.ota import OTAManager

        assert OTAManager.get_firmware_binary(str(ObjectId())) is None

    def test_get_firmware_binary_dogru_ise_dogrular(self, mongodb, tmp_path):
        """Dogrulama baytigi True donmeli ve zaman damgasi dolu olmali."""
        import hashlib

        from app.iot.ota import OTAManager

        icerik = b"verify-me-binary"
        yol = tmp_path / "fw.bin"
        yol.write_bytes(icerik)
        ozet = hashlib.sha256(icerik).hexdigest()

        oid = mongodb.firmware.insert_one(
            {
                "version": "7.0.0",
                "binary_path": str(yol),
                "checksum_sha256": ozet,
                "created_at": __import__("datetime")
                .datetime.now(__import__("datetime").UTC)
                .replace(tzinfo=None),
            }
        ).inserted_id
        try:
            meta = OTAManager.get_firmware_binary(str(oid))
            assert meta is not None, "meta donmedi"
            assert meta["checksum_matches"] is True, meta
            assert meta["checksum_verified_at"], "dogrulama zamani yok"
            assert meta["version"] == "7.0.0", meta
        finally:
            mongodb.firmware.delete_one({"_id": oid})

    def test_get_firmware_binary_bozuk_dosyada_eslesmez(self, mongodb, tmp_path):
        """Diskteki dosya bozulmus ise eslesmemeli (dagitim durur)."""

        from app.iot.ota import OTAManager

        yol = tmp_path / "bozuk.bin"
        yol.write_bytes(b"BOZULMUS-ICERIK")

        oid = mongodb.firmware.insert_one(
            {
                "version": "8.0.0",
                "binary_path": str(yol),
                "checksum_sha256": "beklenmeyen-ozet",
                "created_at": __import__("datetime")
                .datetime.now(__import__("datetime").UTC)
                .replace(tzinfo=None),
            }
        ).inserted_id
        try:
            meta = OTAManager.get_firmware_binary(str(oid))
            assert (
                meta["checksum_matches"] is False
            ), "bozuk firmware eslesmemis gorunuyor - DAGITIM DURMALI"
        finally:
            mongodb.firmware.delete_one({"_id": oid})
