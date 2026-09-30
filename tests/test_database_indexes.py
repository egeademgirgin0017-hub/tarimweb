"""ensure_indexes davranisinin regresyon testleri (9.49).

Canli veritabaninda 18 adet `device_id: null` kayit vardi ve bu yuzden
unique index "E11000 duplicate key: {device_id: null}" ile KURULAMIYORDU;
her acilista gurultulu uyari uretiyordu. Cozum: partial unique index.
Burada kanitlanan uc davranis:

  1) null kayitlar varken partial unique index KURULUR
  2) ayni anahtar deseni + ayni unique -> "atlandi", yeniden kurulmaz
  3) ayni anahtar deseni ama unique FARKLI -> eski dusurulur, istenen kurulur
"""

from __future__ import annotations

import pytest
from pymongo.errors import DuplicateKeyError

from app.database import Database


@pytest.fixture
def probe_db(mongodb):
    """Gecici, izole bir Database handle'i (canli DB'ye dokunmaz)."""
    coll = mongodb.devices
    coll.drop()
    db = Database.__new__(Database)  # __init__ cagrilmaz: baglanti degismez
    db._db = mongodb.database
    db.client = mongodb.database.client
    return coll


def _device_indexes(coll):
    return {ix["name"]: ix for ix in coll.list_indexes()}


def test_partial_unique_index_built_despite_null_device_ids(probe_db):
    """18 adet device_id=null varken index KURULMALI (regresyon: kurulmazdi)."""
    probe_db.insert_many(
        [{"_id": i, "device_id": None} for i in range(18)]
        + [{"_id": 100, "device_id": "ESP-1"}]
    )
    probe_db.create_index([("device_id", 1)], name="device_id_1")  # eski durum

    db = Database.__new__(Database)
    db._db = probe_db.database
    db.client = probe_db.database.client
    db.ensure_indexes(app=None)

    idx = _device_indexes(probe_db)
    target = idx.get("idx_devices_device_id")
    assert target is not None, "hedef index kurulmadi"
    assert target["unique"] is True, "unique degil"
    assert target.get("partialFilterExpression") is not None, "partial degil"
    assert "device_id_1" not in idx, "eski (unique olmayan) index dusurulmemis"


def test_partial_index_actually_enforces_uniqueness(probe_db):
    """null'lar haric gercek device_id'ler benzersiz olmali."""
    probe_db.insert_many(
        [{"_id": i, "device_id": None} for i in range(3)]
        + [{"_id": 50, "device_id": "ESP-1"}]
    )
    db = Database.__new__(Database)
    db._db = probe_db.database
    db.client = probe_db.database.client
    db.ensure_indexes(app=None)

    with pytest.raises(DuplicateKeyError):
        probe_db.insert_one({"_id": 51, "device_id": "ESP-1"})
    # null olanlar birbirini engellememeli (partial index'in amaci bu)
    probe_db.insert_many(
        [{"_id": 60, "device_id": None}, {"_id": 61, "device_id": None}]
    )


def test_equivalent_index_is_skipped_not_recreated(probe_db):
    """Ayni anahtar deseni + ayni unique varsa dokunulmamali (idempotent)."""
    probe_db.create_index([("user_id", 1)], name="user_id_1", unique=False)
    db = Database.__new__(Database)
    db._db = probe_db.database
    db.client = probe_db.database.client
    db.ensure_indexes(app=None)

    # user_id_1 korunmus olmali: esdeger tespiti onu "atlandi" yapmamali,
    # cunku anahtar deseni ayni ama unique farki YOK (ikisi de unique=False).
    idx = _device_indexes(probe_db)
    assert "idx_devices_user_id" not in idx or "user_id_1" in idx
    assert "user_id_1" in idx, "esdeger index yanlislikla dusuruldu"


def test_no_noise_for_equivalent_named_index(probe_db, capsys):
    """Esdeger index atlandiginda 'olusturulamadi' UYARISI uretilmemeli."""
    probe_db.create_index([("farm_id", 1)], name="farm_id_1")
    db = Database.__new__(Database)
    db._db = probe_db.database
    db.client = probe_db.database.client
    db.ensure_indexes(app=None)

    out = capsys.readouterr().out
    assert "Index olusturulamadi" not in out, out
    assert "Index atlandi (esdeger mevcut)" in out, out
