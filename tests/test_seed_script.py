"""scripts/seed_sample_data.py regresyon testleri.

Bu testler seed script'inin ÜRETİM şemasıyla uyumlu olduğunu kanıtlar.
Eski script'in üç kaybı burada kilitlenir:

1. Veri silme: eski script tüm koleksiyonlari `delete_many({})` ile
   bosaltiyordu. Kaynakta `delete_many` olmamali.
2. Bozuk parola hash'i: eski script `password` alanina plaintext yaziyordu;
   uygulama `password_hash` okuyor -> uretilen kullanicilar giris yapamazdi.
3. Bozuk cihaz token'i: eski script `device_token` yaziyordu; uretim
   `device_token_hash` (SHA256) bekliyor -> heartbeat reddediliyordu.
"""

import sys
from pathlib import Path

import pytest
from werkzeug.security import check_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import seed_sample_data as seed  # noqa: E402


@pytest.fixture()
def seeded(mongodb):
    """Test DB'sine gercek seed calistirir ve kullanici/farma/cihaz id'lerini dondurur."""
    result = seed.run_seed(mongodb, dry_run=False)
    return {"db": mongodb, "result": result, "user_ids": result["user_ids"]}


# ---------------------------------------------------------------------------
# 1) Veri silme mayini
# ---------------------------------------------------------------------------
class TestNoDataDestruction:
    def test_source_has_no_delete_many(self):
        """Seed hicbir koleksiyonu bosaltmamali (uretim verisi kaybolmamali).

        Yalnizca CALISTIRILAN KOD taranir; modul dokumandasinda `delete_many`
        kelimesi geciyor olabilir (eski davranisin aciklamasi olarak).
        """
        import ast

        tree = ast.parse(Path(seed.__file__).read_text(encoding="utf-8"))
        called = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert "delete_many" not in called
        assert "delete_one" not in called
        assert "drop" not in called

    def test_seed_preserves_preexisting_data(self, mongodb):
        """Seed calistiginda once var olan kayit silinmemeli."""
        mongodb.users.insert_one({"email": "mevcut@ornek.com", "name": "Korunacak"})
        assert mongodb.users.count_documents({}) == 1

        seed.run_seed(mongodb, dry_run=False)

        assert mongodb.users.find_one({"email": "mevcut@ornek.com"}) is not None


# ---------------------------------------------------------------------------
# 2) Parola hash'i uretimle ayni mi
# ---------------------------------------------------------------------------
class TestUserSchema:
    def test_password_hash_is_verifiable(self, seeded):
        """Seed'in yazdigi hash GERCEKTEN dogrulanabilir olmali."""
        for sample in seed.SAMPLE_USERS:
            doc = mongodb_user(seeded["db"], sample["email"])
            assert doc is not None, f"seed kullaniciyi yazmadi: {sample['email']}"
            assert check_password_hash(
                doc["password_hash"], sample["password"]
            ), f"{sample['email']} icin yazilan hash dogrulanamadi"

    def test_password_never_stored_plaintext(self, seeded):
        """Plaintext parola alani TUTULMAMALI (uretim yalnizca password_hash okur)."""
        for sample in seed.SAMPLE_USERS:
            doc = mongodb_user(seeded["db"], sample["email"])
            assert "password" not in doc
            assert doc["password_hash"] != sample["password"]

    def test_email_verified_and_role_present(self, seeded):
        """Login `email_verified` arar; yetki `role` okur."""
        for sample in seed.SAMPLE_USERS:
            doc = mongodb_user(seeded["db"], sample["email"])
            assert doc.get("email_verified") is True
            assert doc.get("role") == sample.get("role")


# ---------------------------------------------------------------------------
# 3) Idempotans
# ---------------------------------------------------------------------------
class TestIdempotency:
    def test_second_run_creates_no_duplicates(self, seeded):
        """Ikinci kosu kayit sayilarini degistirmemeli."""
        before = {
            name: seeded["db"][name].count_documents({})
            for name in ("users", "farms", "devices")
        }

        seed.run_seed(seeded["db"], dry_run=False)

        after = {
            name: seeded["db"][name].count_documents({})
            for name in ("users", "farms", "devices")
        }
        assert after == before


# ---------------------------------------------------------------------------
# 4) Cihaz token'i uretimle ayni mi
# ---------------------------------------------------------------------------
class TestDeviceSchema:
    def test_device_token_hash_is_sha256(self, seeded):
        """Cihazlar `device_token_hash` (64 hex) tasiyin, plaintext degil."""
        docs = list(seeded["db"].devices.find({}))
        assert docs
        for doc in docs:
            assert "device_token" not in doc
            assert len(doc["device_token_hash"]) == 64
            int(doc["device_token_hash"], 16)  # hex gecerli mi

    def test_devices_are_authorized_and_owned(self, seeded):
        """Heartbeat `authorized` arar; cihaz sahibiyle bagli olmali."""
        user_ids = {str(oid) for oid in seeded["user_ids"].values()}
        for doc in seeded["db"].devices.find({}):
            assert doc.get("authorized") is True
            assert str(doc.get("user_id")) in user_ids


# ---------------------------------------------------------------------------
# 5) Referans bütünlüğü (sessiz "None" bozulması)
# ---------------------------------------------------------------------------
class TestReferentialIntegrity:
    def test_farm_user_id_is_real_objectid(self, seeded):
        """`upserted_id` None dondugunde str(None) -> "None" yazilirdi."""
        user_ids = set(str(oid) for oid in seeded["user_ids"].values())
        docs = list(seeded["db"].farms.find({}))
        assert docs
        for doc in docs:
            assert str(doc["user_id"]) in user_ids
            assert str(doc["user_id"]) != "None"


# ---------------------------------------------------------------------------
# 6) dry-run hicbir sey yazmamali
# ---------------------------------------------------------------------------
class TestDryRun:
    def test_dry_run_writes_nothing(self, mongodb):
        counts_before = {
            name: mongodb[name].count_documents({})
            for name in ("users", "farms", "devices")
        }

        seed.run_seed(mongodb, dry_run=True)

        counts_after = {
            name: mongodb[name].count_documents({})
            for name in ("users", "farms", "devices")
        }
        assert counts_after == counts_before


def mongodb_user(db, email):
    return db.users.find_one({"email": email})
