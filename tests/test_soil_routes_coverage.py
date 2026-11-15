"""Kapsam testleri: app.api.soil_routes (tum dallar).

Toprak analizi uclari daha once yalnizca dolayli (chatbot metni) aniliyordu;
bu dosya CRUD, dogrulama, PyMongo hata yollari ve ``_build_analysis``
esik/dallarini dogrudan calistirir.
"""

from types import SimpleNamespace

import pytest
from conftest import auth_headers
from conftest import register_and_login
from pymongo.errors import PyMongoError

from app.api import soil_routes


class _RaisingCollection:
    """Her erisimde PyMongoError firlatan sahte koleksiyon."""

    def find(self, *args, **kwargs):
        raise PyMongoError("boom")

    def find_one(self, *args, **kwargs):
        raise PyMongoError("boom")

    def find_one_and_delete(self, *args, **kwargs):
        raise PyMongoError("boom")

    def insert_one(self, *args, **kwargs):
        raise PyMongoError("boom")


def _headers(client):
    return auth_headers(register_and_login(client))


def _payload(field_id, ph, n, p, k, om, **extra):
    body = {
        "field_id": field_id,
        "ph": ph,
        "nitrogen": n,
        "phosphorus": p,
        "potassium": k,
        "organic_matter": om,
    }
    body.update(extra)
    return body


def _create(client, headers, field_id="f1", ph=6.5, n=60, p=40, k=200, om=4.0, **rest):
    return client.post(
        "/api/soil/tests",
        json=_payload(field_id, ph, n, p, k, om, **rest),
        headers=headers,
    )


class TestSoilTestCrud:
    def test_requires_auth(self, client):
        assert client.get("/api/soil/tests").status_code == 401

    def test_create_list_get_delete(self, client):
        headers = _headers(client)
        created = _create(client, headers)
        assert created.status_code == 201
        body = created.get_json()
        assert body["success"] is True
        assert body["test"]["salinity"] == 0
        test_id = body["test"]["id"]

        listed = client.get("/api/soil/tests", headers=headers)
        assert listed.status_code == 200
        assert listed.get_json()["count"] == 1

        filtered = client.get("/api/soil/tests?field_id=f1", headers=headers)
        assert filtered.get_json()["count"] == 1
        empty = client.get("/api/soil/tests?field_id=other", headers=headers)
        assert empty.get_json()["count"] == 0

        fetched = client.get(f"/api/soil/tests/{test_id}", headers=headers)
        assert fetched.status_code == 200
        assert fetched.get_json()["test"]["id"] == test_id

        deleted = client.delete(f"/api/soil/tests/{test_id}", headers=headers)
        assert deleted.status_code == 200
        assert deleted.get_json()["message"] == "Toprak testi silindi"

        assert (
            client.get(f"/api/soil/tests/{test_id}", headers=headers).status_code == 404
        )
        assert (
            client.delete(f"/api/soil/tests/{test_id}", headers=headers).status_code
            == 404
        )

    def test_create_missing_fields(self, client):
        headers = _headers(client)
        resp = client.post("/api/soil/tests", json={"field_id": "f1"}, headers=headers)
        assert resp.status_code == 400
        assert "Eksik alanlar" in resp.get_json()["error"]

    def test_create_invalid_number(self, client):
        headers = _headers(client)
        resp = client.post(
            "/api/soil/tests",
            json=_payload("f1", "abc", 1, 1, 1, 1),
            headers=headers,
        )
        assert resp.status_code == 400

    def test_create_explicit_salinity_and_date(self, client):
        headers = _headers(client)
        resp = _create(
            client,
            headers,
            salinity=1.5,
            test_date="2026-01-01",
        )
        assert resp.status_code == 201
        assert resp.get_json()["test"]["salinity"] == 1.5
        assert resp.get_json()["test"]["test_date"] == "2026-01-01"

    def test_invalid_object_id(self, client):
        headers = _headers(client)
        assert (
            client.get("/api/soil/tests/not-an-id", headers=headers).status_code == 400
        )
        assert (
            client.delete("/api/soil/tests/not-an-id", headers=headers).status_code
            == 400
        )


class TestSoilTestDatabaseErrors:
    @pytest.fixture
    def broken_db(self, monkeypatch):
        fake = SimpleNamespace(soil_tests=_RaisingCollection())
        monkeypatch.setattr(soil_routes, "db", fake)
        return fake

    def test_list_503(self, client, broken_db):
        headers = _headers(client)
        assert client.get("/api/soil/tests", headers=headers).status_code == 503

    def test_create_503(self, client, broken_db):
        headers = _headers(client)
        resp = _create(client, headers)
        assert resp.status_code == 503

    def test_get_503(self, client, broken_db):
        headers = _headers(client)
        resp = client.get(f"/api/soil/tests/{'0' * 24}", headers=headers)
        assert resp.status_code == 503

    def test_delete_503(self, client, broken_db):
        headers = _headers(client)
        resp = client.delete(f"/api/soil/tests/{'0' * 24}", headers=headers)
        assert resp.status_code == 503

    def test_analysis_503(self, client, broken_db):
        headers = _headers(client)
        assert client.get("/api/soil/analysis/f1", headers=headers).status_code == 503

    def test_summary_503(self, client, broken_db):
        headers = _headers(client)
        assert client.get("/api/soil/summary", headers=headers).status_code == 503


class TestSoilAnalysis:
    def test_analysis_missing_field(self, client):
        headers = _headers(client)
        resp = client.get("/api/soil/analysis/yok", headers=headers)
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        ("ph", "n", "p", "k", "om", "expected"),
        [
            (5.0, 10, 5, 50, 1.0, {"ph": "kötü", "n": "kritik_düşük"}),
            (5.7, 30, 20, 100, 2.0, {"ph": "düşük", "n": "düşük"}),
            (6.5, 60, 40, 200, 4.0, {"ph": "optimal", "n": "yeterli"}),
            (8.0, 100, 80, 400, 6.0, {"ph": "yüksek", "n": "yüksek"}),
        ],
    )
    def test_analysis_grades(self, client, ph, n, p, k, om, expected):
        headers = _headers(client)
        _create(client, headers, field_id="f-grade", ph=ph, n=n, p=p, k=k, om=om)
        resp = client.get("/api/soil/analysis/f-grade", headers=headers)
        assert resp.status_code == 200
        analysis = resp.get_json()["analysis"]
        assert analysis["ph"]["status"] == expected["ph"]
        assert analysis["nitrogen"]["status"] == expected["n"]
        assert analysis["grade"] in {"A", "B", "C", "D"}

    def test_analysis_fertilizer_recommendations(self, client):
        headers = _headers(client)
        _create(client, headers, field_id="f-low", ph=5.0, n=10, p=5, k=50, om=1.0)
        body = client.get("/api/soil/analysis/f-low", headers=headers).get_json()
        nutrients = {rec["nutrient"] for rec in body["fertilizer_recommendation"]}
        assert nutrients == {"Azot (N)", "Fosfor (P)", "Potasyum (K)"}

    def test_analysis_no_fertilizer_when_sufficient(self, client):
        headers = _headers(client)
        _create(client, headers, field_id="f-ok", ph=6.5, n=60, p=40, k=200, om=4.0)
        body = client.get("/api/soil/analysis/f-ok", headers=headers).get_json()
        assert body["fertilizer_recommendation"] == []
        assert body["analysis"]["grade"] == "A"

    def test_summary_groups_by_field(self, client):
        headers = _headers(client)
        _create(client, headers, field_id="a")
        _create(client, headers, field_id="a")
        _create(client, headers, field_id="b")
        body = client.get("/api/soil/summary", headers=headers).get_json()
        assert body["total_tests"] == 3
        counts = {row["field_id"]: row["test_count"] for row in body["summary"]}
        assert counts == {"a": 2, "b": 1}

    def test_summary_empty(self, client):
        headers = _headers(client)
        body = client.get("/api/soil/summary", headers=headers).get_json()
        assert body == {"success": True, "summary": [], "total_tests": 0}
