"""Kapsam bosluklari: harita uclari ve MongoDB index kurulumu."""

from unittest.mock import patch

from pymongo.errors import OperationFailure
from pymongo.errors import PyMongoError

from app.map import _norm_name
from tests.conftest import auth_headers
from tests.conftest import register_and_login

# ---------------------------------------------------------------------- map


def test_map_norm_name():
    assert _norm_name(None) == ""
    assert _norm_name("  Şehir  ") == "sehir"


def test_map_data_and_regions(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)
    user_id = str(mongodb.users.find_one()["_id"])

    mongodb.sehirler.insert_one(
        {
            "name": "Konya",
            "latitude": 37.8,
            "longitude": 32.5,
            "ilceler": [
                {"name": "Selçuklu", "latitude": 37.9, "longitude": 32.4},
                {"name": "Kordsuz"},
            ],
        }
    )
    mongodb.farms.insert_one(
        {"user_id": user_id, "name": "T", "latitude": 39.0, "longitude": 32.0}
    )
    mongodb.devices.insert_one(
        {"user_id": user_id, "device_name": "ESP", "location": "selcuklu"}
    )

    resp = client.get("/api/map/data", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert any(m["type"] == "district" for m in body["cities"])
    assert body["farms"][0]["name"] == "T"
    assert body["devices"][0]["name"] == "ESP"
    assert body["count"] >= 3

    regions = client.get("/api/map/regions", headers=headers)
    assert regions.status_code == 200
    assert regions.get_json()["regions"][0]["il"] == "Konya"

    farm_id = str(mongodb.farms.find_one()["_id"])
    detail = client.get(f"/api/map/farms/{farm_id}", headers=headers)
    assert detail.status_code == 200


# ------------------------------------------------------------------ indexes


class _NoCollections:
    """`getattr` None dondurur, `db[name]` TypeError firlatir."""

    def __getattr__(self, name):
        return None

    def __getitem__(self, name):
        raise TypeError("koleksiyon yok")


def test_indexes_missing_collections():
    from app.models import indexes

    with patch("app.database.db", _NoCollections()):
        result = indexes.init_db_indexes()
    assert result["created"] == 0
    assert result["errors"] > 0


def test_indexes_index_information_and_legacy_drops():
    from app.models import indexes

    class _Collection:
        def index_information(self):
            return {"eski_idx": {"key": [("a", 1)]}}

        def drop_index(self, name):
            raise PyMongoError("dusmedi")

        def create_index(self, keys, name=None, **opts):
            raise OperationFailure("zaten var", code=85)

    class _DB:
        def __getattr__(self, name):
            return _Collection()

    with (
        patch.dict(indexes.LEGACY_INDEX_DROPS, {"devices": ["eski_idx"]}, clear=True),
        patch("app.database.db", _DB()),
    ):
        result = indexes.init_db_indexes()
    assert result["errors"] == 0
    assert result["skipped"] > 0


def test_indexes_create_index_errors_and_stats():
    from app.models import indexes

    class _Collection:
        def index_information(self):
            return {}

        def create_index(self, keys, name=None, **opts):
            raise PyMongoError("olusturulamadi")

    class _DB:
        def __getattr__(self, name):
            return _Collection()

    with patch("app.database.db", _DB()):
        result = indexes.init_db_indexes()
    assert result["errors"] > 0

    class _BrokenDB:
        def __getitem__(self, name):
            raise PyMongoError("yok")

    with patch("app.database.db", _BrokenDB()):
        stats = indexes.get_index_stats()
    assert stats["devices"]["index_count"] == 0
