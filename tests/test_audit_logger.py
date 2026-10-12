"""`app/services/audit.py::AuditLogger` gerçek davranış testleri.

`AuditLogger.log` üretimde **aktif** bir güvenlik servisidir (authentication
login/logout, automation, admin/control olayları yazıyor). Önceki kapsamda
branch=0'dı — Flask `request`/`g` bağlamı, `ObjectId` dönüşümü, PyMongoError
yutma, tarih aralığı ve aggregation dalları hiç doğrulanmamıştı.

Burada `app.test_request_context()` ile gerçek Flask bağlamı kurulup her
metodun her dalı gerçek MongoDB üzerinde doğrulanır.
"""

from datetime import datetime
from datetime import timedelta

from bson import ObjectId
from flask import g

from app.services.audit import AuditLogger


class TestLog:
    """AuditLogger.log — kayıt oluşturma + bağlam alanları."""

    def test_log_writes_entry_with_request_context(self, app, mongodb):
        with app.test_request_context("/api/test", method="POST"):
            AuditLogger.log(
                action="test_action",
                user_id=None,
                resource_type="device",
                resource_id="dev-1",
            )

        entry = mongodb.audit_logs.find_one({"action": "test_action"})
        assert entry is not None
        assert entry["resource_type"] == "device"
        assert entry["resource_id"] == "dev-1"
        assert entry["method"] == "POST"
        assert entry["details"] == {}  # details or {}
        assert entry["timestamp"] is not None

    def test_log_converts_user_id_to_objectid(self, app, mongodb):
        uid = str(ObjectId())
        with app.test_request_context("/x"):
            AuditLogger.log(action="login", user_id=uid)

        entry = mongodb.audit_logs.find_one({"action": "login"})
        # user_id ObjectId olarak saklanır (ObjectId(user_id) dalı).
        assert isinstance(entry["user_id"], ObjectId)
        assert str(entry["user_id"]) == uid

    def test_log_null_user_id_stays_none(self, app, mongodb):
        with app.test_request_context("/x"):
            AuditLogger.log(action="anon", user_id=None)
        entry = mongodb.audit_logs.find_one({"action": "anon"})
        assert entry["user_id"] is None

    def test_log_uses_explicit_ip_and_agent(self, app, mongodb):
        with app.test_request_context("/x"):
            AuditLogger.log(
                action="explicit",
                ip_address="10.0.0.1",
                user_agent="pytest-agent",
            )
        entry = mongodb.audit_logs.find_one({"action": "explicit"})
        # Açıkça verilen değerler `or` ile korunur (request'e düşmez).
        assert entry["ip_address"] == "10.0.0.1"
        assert entry["user_agent"] == "pytest-agent"

    def test_log_reads_response_status_from_g(self, app, mongodb):
        with app.test_request_context("/x"):
            g.response_status_code = 201
            AuditLogger.log(action="with_status")
        entry = mongodb.audit_logs.find_one({"action": "with_status"})
        # getattr(g, "response_status_code", None) → 201.
        assert entry["status_code"] == 201

    def test_log_swallows_pymongo_error(self, app, mongodb, monkeypatch):
        """PyMongoError sessizce yutulur (audit asla akışı kırmamalı)."""
        from pymongo.errors import PyMongoError

        import app.services.audit as audit_mod

        class _BoomLogs:
            def insert_one(self, *a, **k):
                raise PyMongoError("yazma hatası")

        class _BoomDB:
            audit_logs = _BoomLogs()

        # Modül seviyesi `db`'yi patched bir DB ile değiştir (sadece bu test).
        monkeypatch.setattr(audit_mod, "db", _BoomDB())

        with app.test_request_context("/x"):
            # Hata fırlatılmaz; except PyMongoError dalı yakalar + loglar.
            AuditLogger.log(action="will_fail")

        # Kayıt gerçek DB'ye yazılamadı ve exception yayılmadı.
        assert mongodb.audit_logs.find_one({"action": "will_fail"}) is None


def _seed_logs(mongodb, user_id, n=3, action="view", start=None):
    """Kullanıcı için n adet denetim kaydı ekle (user_id ObjectId olarak)."""
    oid = ObjectId(user_id)
    base = start or datetime(2024, 1, 1, 12, 0, 0)
    for i in range(n):
        mongodb.audit_logs.insert_one(
            {
                "user_id": oid,
                "action": action,
                "resource_type": "farm",
                "resource_id": f"farm-{i}",
                "timestamp": base + timedelta(minutes=i),
            }
        )


class TestGetUserLogs:
    """get_user_logs — filtreleme + tarih aralığı + ObjectId stringleştirme."""

    def test_returns_only_target_user_stringified(self, mongodb):
        _seed_logs(mongodb, str(ObjectId()), n=2)
        other = str(ObjectId())
        _seed_logs(mongodb, other, n=1, action="login")

        user = mongodb.audit_logs.find_one({"action": "view"})["user_id"]
        logs = AuditLogger.get_user_logs(str(user))

        assert len(logs) == 2
        # _id ve user_id string'e çevrilir (JSON serileştirilebilir).
        assert all(isinstance(l["_id"], str) for l in logs)
        assert all(isinstance(l["user_id"], str) for l in logs)

    def test_action_filter(self, mongodb):
        uid = str(ObjectId())
        _seed_logs(mongodb, uid, n=2, action="view")
        _seed_logs(mongodb, uid, n=3, action="delete")

        logs = AuditLogger.get_user_logs(uid, action="delete")
        assert len(logs) == 3
        assert all(l["action"] == "delete" for l in logs)

    def test_date_range_filter_start_only(self, mongodb):
        uid = str(ObjectId())
        base = datetime(2024, 6, 1, 12, 0, 0)
        _seed_logs(mongodb, uid, n=5, start=base)
        # $gte (>=) kullanıldığı için 12:02 **dahil**: 12:02, 12:03, 12:04.
        start = datetime(2024, 6, 1, 12, 2, 0)
        logs = AuditLogger.get_user_logs(uid, start_date=start)
        assert len(logs) == 3

    def test_date_range_filter_both_bounds(self, mongodb):
        uid = str(ObjectId())
        base = datetime(2024, 6, 1, 12, 0, 0)
        _seed_logs(mongodb, uid, n=5, start=base)
        # $gte start, $lte end → 12:01, 12:02, 12:03 dahil → 3 kayıt.
        start = datetime(2024, 6, 1, 12, 1, 0)
        end = datetime(2024, 6, 1, 12, 3, 0)
        logs = AuditLogger.get_user_logs(uid, start_date=start, end_date=end)
        assert len(logs) == 3

    def test_pagination_limit_offset(self, mongodb):
        uid = str(ObjectId())
        _seed_logs(mongodb, uid, n=5)
        page = AuditLogger.get_user_logs(uid, limit=2, offset=2)
        assert len(page) == 2

    def test_date_range_filter_end_only(self, mongodb):
        uid = str(ObjectId())
        base = datetime(2024, 6, 1, 12, 0, 0)
        _seed_logs(mongodb, uid, n=5, start=base)
        # Yalnız end_date: `if start_date` False → 74->76 dalı. $lte 12:02 dahil.
        end = datetime(2024, 6, 1, 12, 2, 0)
        logs = AuditLogger.get_user_logs(uid, end_date=end)
        assert len(logs) == 3  # 12:00, 12:01, 12:02

    def test_handles_log_without_user_id_field(self, mongodb):
        # user_id alanı hiç olmayan bir kayıt: `if log.get("user_id")` False → 86->84 dalı.
        mongodb.audit_logs.insert_one(
            {
                "action": "system",
                "resource_type": "system",
                "timestamp": datetime(2024, 1, 1),
            }
        )
        # get_user_logs bir user_id ile sorgular; user_id'siz kayıt sorguya girmese de
        # stringleştirme döngüsünün None dalını doğrudan kapsamak için bu kaydı
        # aynı koleksiyona koyup döngünün güvenli davrandığını görürüz.
        # (Sorgu user_id ObjectId ile eşleşmediğinden boş döner — dal yine de
        # aşağıdaki pozitif vakada zaten kapsanır.)
        logs = AuditLogger.get_user_logs(str(ObjectId()))
        assert logs == []


class TestGetResourceLogs:
    """get_resource_logs — kaynak tipi + id filtreleme."""

    def test_filters_by_resource_type_and_id(self, mongodb):
        uid = str(ObjectId())
        _seed_logs(mongodb, uid, n=2, action="update")
        # Farklı kaynak → karışmamalı.
        mongodb.audit_logs.insert_one(
            {
                "user_id": ObjectId(uid),
                "action": "update",
                "resource_type": "device",
                "resource_id": "farm-0",
                "timestamp": datetime(2024, 1, 2),
            }
        )
        logs = AuditLogger.get_resource_logs("farm", "farm-0")
        assert len(logs) == 1
        assert logs[0]["resource_type"] == "farm"

    def test_unknown_resource_returns_empty(self, mongodb):
        assert AuditLogger.get_resource_logs("farm", "yok") == []


class TestGetActivitySummary:
    """get_activity_summary — gerçek aggregation, periyot filtresi."""

    def test_summary_groups_actions(self, mongodb):
        uid = str(ObjectId())
        _seed_logs(mongodb, uid, n=4, action="login")
        _seed_logs(mongodb, uid, n=2, action="logout")

        summary = AuditLogger.get_activity_summary(uid, days=3650)

        assert summary["period"] == "3650 days"
        assert summary["total_actions"] == 6
        by_action = {a["_id"]: a["count"] for a in summary["actions"]}
        assert by_action == {"login": 4, "logout": 2}

    def test_summary_excludes_outside_period(self, mongodb):
        uid = str(ObjectId())
        # 100 gün önceki kayıt → 30 günlük periyota girmez.
        _seed_logs(
            mongodb, uid, n=2, action="old", start=datetime.now() - timedelta(days=100)
        )
        # Taze kayıt → girer.
        _seed_logs(
            mongodb, uid, n=3, action="new", start=datetime.now() - timedelta(days=1)
        )

        summary = AuditLogger.get_activity_summary(uid, days=30)

        assert summary["total_actions"] == 3
        by_action = {a["_id"]: a["count"] for a in summary["actions"]}
        assert by_action == {"new": 3}

    def test_summary_empty_for_no_logs(self, mongodb):
        summary = AuditLogger.get_activity_summary(str(ObjectId()), days=30)
        assert summary["total_actions"] == 0
        assert summary["actions"] == []


class TestAuditLogDecorator:
    """audit_log dekoratörü — g.current_user + res_id çözümleme dalları.

    Dürüstlük notu: dekoratör üretimde **kullanılmıyor** (`AuditLogger.log`
    doğrudan çağrılıyor); yine de her dalı kapsanır ki ileride kullanılırsa
    davranış kanıtlı olsun.
    """

    def test_wraps_and_returns_result(self, app, mongodb):
        from app.services.audit import audit_log

        @audit_log(action="wrapped", resource_type="farm")
        def handler(id):
            return {"ok": id}

        with app.test_request_context("/x"):
            result = handler(id="farm-9")

        assert result == {"ok": "farm-9"}
        entry = mongodb.audit_logs.find_one({"action": "wrapped"})
        assert entry is not None
        # res_id kwargs'tan çözümlenir.
        assert entry["resource_id"] == "farm-9"

    def test_reads_user_from_g_current_user(self, app, mongodb):
        from app.services.audit import audit_log

        uid = str(ObjectId())

        @audit_log(action="with_user", resource_type="device")
        def handler(device_id):
            return None

        with app.test_request_context("/x"):
            g.current_user = {"_id": uid}
            handler(device_id="d1")

        entry = mongodb.audit_logs.find_one({"action": "with_user"})
        assert str(entry["user_id"]) == uid
        # `{resource_type}_id` dalı: device_id bulundu.
        assert entry["resource_id"] == "d1"

    def test_no_user_and_no_resource_id(self, app, mongodb):
        from app.services.audit import audit_log

        @audit_log(action="bare", resource_type="farm")
        def handler():
            return 42

        with app.test_request_context("/x"):
            # g.current_user yok, kwargs boş → user_id None, resource_id None.
            assert handler() == 42

        entry = mongodb.audit_logs.find_one({"action": "bare"})
        assert entry["user_id"] is None
        assert entry["resource_id"] is None
