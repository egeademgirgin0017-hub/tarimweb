"""Kapsam bosluklari: saglik uclari, maliyet analizi, push, parsel ve admin cihaz uclari."""

from unittest.mock import patch

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.push import utils as push_utils
from tests.conftest import auth_headers
from tests.conftest import register_and_login

# ------------------------------------------------------------ health routes


def test_health_detailed_and_health(client):
    detailed = client.get("/health/detailed")
    assert detailed.status_code == 200
    body = detailed.get_json()
    assert "cache" in body
    assert "uptime_seconds" in body

    simple = client.get("/health")
    assert simple.status_code in (200, 503)
    assert simple.get_json() is not None

    with patch("app.database.db_instance") as db_instance:
        db_instance.ping.side_effect = PyMongoError("mongo yok")
        broken = client.get("/health")
    assert broken.status_code in (200, 503)
    assert broken.get_json() is not None


# ------------------------------------------------------------- intelligence


@patch("app.analytics.intelligence.db")
def test_intelligence_cost_analysis(mock_db):
    from app.analytics.intelligence import AnalyticsIntelligence

    mock_db.irrigation_logs.aggregate.return_value = [{"total_liters": 2000}]
    mock_db.energy_logs.aggregate.return_value = [{"total_kwh": 100}]
    result = AnalyticsIntelligence.get_cost_analysis("f1", days=30)
    assert result["period_days"] == 30
    assert result["water"]["total_liters"] == 2000
    assert result["water"]["estimated_cost_tl"] == 30.0
    assert result["energy"]["estimated_cost_tl"] == 250.0
    assert result["total_estimated_cost_tl"] == 280.0

    mock_db.irrigation_logs.aggregate.return_value = []
    mock_db.energy_logs.aggregate.return_value = []
    empty = AnalyticsIntelligence.get_cost_analysis("f1")
    assert empty["water"]["total_liters"] == 0
    assert empty["total_estimated_cost_tl"] == 0.0


# -------------------------------------------------------------------- push


class _PushError(Exception):
    def __init__(self, status_code):
        super().__init__("push hatasi")
        self.response = type("R", (), {"status_code": status_code})()


def test_push_utils_payload_and_send_one(app):
    assert push_utils._payload_from({}) is None
    assert '"title": "t"' in push_utils._payload_from({"title": "t"})

    with app.app_context():
        with (
            patch.object(push_utils, "_web_push_error", _PushError),
            patch.object(push_utils, "webpush", side_effect=_PushError(410)),
        ):
            with patch("app.push.utils.db") as mock_db:
                assert (
                    push_utils._send_one({"endpoint": "https://x", "_id": "s1"}, "{}")
                    is False
                )
                assert mock_db.push_subscriptions.delete_one.called

                mock_db.push_subscriptions.delete_one.side_effect = PyMongoError("x")
                assert (
                    push_utils._send_one({"endpoint": "https://x", "_id": "s1"}, "{}")
                    is False
                )

        with (
            patch.object(push_utils, "_web_push_error", _PushError),
            patch.object(push_utils, "webpush", side_effect=_PushError(500)),
        ):
            assert push_utils._send_one({"endpoint": "https://x"}, "{}") is False

        with patch.object(push_utils, "webpush", side_effect=TypeError("bozuk")):
            assert push_utils._send_one({"endpoint": "https://x"}, "{}") is False


# ------------------------------------------------------------------ fields


def test_fields_endpoints(client, mongodb):
    token = register_and_login(client)
    headers = auth_headers(token)

    missing = client.post("/api/fields", json={}, headers=headers)
    assert missing.status_code == 400
    assert "error" in missing.get_json()

    farm_id = client.post("/api/farms", json={"name": "T"}, headers=headers).get_json()[
        "farm_id"
    ]
    created = client.post(
        "/api/fields", json={"farm_id": farm_id, "name": "Parsel"}, headers=headers
    )
    assert created.status_code == 201

    field_id = str(mongodb.fields.find_one({"name": "Parsel"})["_id"])
    detail = client.get(f"/api/fields/{field_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.get_json()["name"] == "Parsel"

    listed = client.get(f"/api/fields?farm_id={farm_id}", headers=headers)
    assert listed.status_code == 200
    assert listed.get_json() is not None

    not_found = client.get(f"/api/fields/{ObjectId()}", headers=headers)
    assert not_found.status_code == 404
    assert "error" in not_found.get_json()

    patched = client.patch(
        f"/api/fields/{field_id}", json={"name": "Yeni"}, headers=headers
    )
    assert patched.status_code == 200

    missing_patch = client.patch(
        f"/api/fields/{ObjectId()}", json={"name": "X"}, headers=headers
    )
    assert missing_patch.status_code == 404

    missing_delete = client.delete(f"/api/fields/{ObjectId()}", headers=headers)
    assert missing_delete.status_code == 404

    deleted = client.delete(f"/api/fields/{field_id}", headers=headers)
    assert deleted.status_code == 200


# ----------------------------------------------------------- admin devices


def test_admin_devices_forbidden_paths(client):
    token = register_and_login(client)
    headers = auth_headers(token)

    forbidden = client.delete(f"/api/admin/devices/{ObjectId()}", headers=headers)
    assert forbidden.status_code == 403
    assert "error" in forbidden.get_json()

    authorize = client.patch(
        f"/api/admin/devices/{ObjectId()}/authorize",
        json={"action": "authorize"},
        headers=headers,
    )
    assert authorize.status_code == 403

    pending = client.get("/api/admin/devices/pending", headers=headers)
    assert pending.status_code == 403

    stats = client.get("/api/admin/devices/stats", headers=headers)
    assert stats.status_code == 403
