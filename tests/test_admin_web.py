"""Admin web UI (/admin/*) sayfa testleri — app/admin/web.py kapsamı.

admin_web_bp yalnız app/routes.py üzerinden kayıtlıdır; test client prod
kayıtlı blueprint'lerle çalışır. Guard (web_admin_required) Bearer JWT ile
admin yetkisini canlı DB'den doğrular.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest
from conftest import auth_headers
from pymongo.errors import ConnectionFailure
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from tests.conftest import register_and_login_email
from tests.conftest import register_user


def _assert_page(resp, heading):
    """HTML sayfasi gercekten dogru sablonu render etti mi?

    `assert resp.status_code == 200` YETERSIZDIR: 200 donen sayfa bos
    bir govde, baska bir sablon ya da hata sayfasi olabilir. Burada
    hem HTTP kodu hem de sayfanin KENDI basligi dogrulanir.
    """
    assert resp.status_code == 200, resp.status_code
    body = resp.get_data(as_text=True)
    assert "<html" in body.lower(), "gecerli HTML dokumani bekleniyordu"
    assert heading in body, f"beklenen baslik yok: {heading!r}"
    return body


def _login_headers(client, mongodb, role="admin"):
    """Kullanıcı kaydı + giriş yapar; istenirse rolü DB'den yükseltir."""
    token, email = register_and_login_email(client)
    if role != "user":
        mongodb.users.update_one({"email": email}, {"$set": {"role": role}})
    return auth_headers(token)


class TestAdminWebGuard:
    """web_admin_required koruması."""

    def test_anonymous_redirects_to_login(self, client):
        resp = client.get("/admin/dashboard")
        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/login"

    def test_non_admin_redirects_to_login(self, client):
        headers = _login_headers(client, None, role="user")
        resp = client.get("/admin/dashboard", headers=headers)
        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/login"

    def test_logout_clears_jwt_cookie(self, client):
        resp = client.get("/admin/logout")
        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/login"


class TestAdminWebPages:
    """Admin sayfalarının render'ı (pragma: no cover kaldırma kanıtı)."""

    def test_dashboard_renders_for_admin(self, client, mongodb):
        headers = _login_headers(client, mongodb)
        resp = client.get("/admin/dashboard", headers=headers)
        _assert_page(resp, "Admin Dashboard")

    def test_users_page_renders(self, client, mongodb):
        headers = _login_headers(client, mongodb)
        resp = client.get("/admin/users", headers=headers)
        _assert_page(resp, "Kullanıcı Yönetimi")

    def test_audit_page_renders_with_action_filter(self, client, mongodb):
        headers = _login_headers(client, mongodb)
        resp = client.get("/admin/audit?page=1&action=login", headers=headers)
        body = _assert_page(resp, "Denetim Kayıtları")
        assert "login" in body, "aksiyon filtresi sayfaya yansımalı"

    def test_audit_page_invalid_page_falls_back(self, client, mongodb):
        headers = _login_headers(client, mongodb)
        resp = client.get("/admin/audit?page=abc", headers=headers)
        _assert_page(resp, "Denetim Kayıtları")

    def test_health_page_renders(self, client, mongodb):
        headers = _login_headers(client, mongodb)
        resp = client.get("/admin/health", headers=headers)
        body = _assert_page(resp, "Sistem Sağlığı")
        assert "mongo" in body.lower(), body[:400]

    def test_health_api_returns_json(self, client):
        resp = client.get("/admin/api/health")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["mongo"] in ("ok", "down")
        assert "devices" in body

    def test_audit_page_with_log_without_user_id(self, client, mongodb):
        """user_id'siz denetim kaydı da render edilir (şablon güvenliği)."""
        headers = _login_headers(client, mongodb)
        mongodb.audit_logs.insert_one(
            {"action": "unit_test_no_user", "timestamp": datetime.utcnow()}
        )
        resp = client.get("/admin/audit?action=unit_test_no_user", headers=headers)
        body = _assert_page(resp, "Denetim Kayıtları")
        assert "unit_test_no_user" in body, "user_id'siz kayıt render edilmeli"


class TestAdminWebLoginAndSecondaryPages:
    """Login sayfası, oturum yolu ve ikincil admin sayfaları."""

    def test_login_page_renders_for_anonymous(self, client):
        resp = client.get("/admin/login")
        _assert_page(resp, "TOPRAK")

    def test_session_user_id_alone_does_not_grant_admin_access(
        self, client, mongodb, monkeypatch
    ):
        """Oturumdaki user_id tek başına erişim sağlamaz; JWT tek kimlik kaynağıdır.

        Ölü dal kaldırılmadan önce ``_get_current_user`` session'ı bir kaynak
        daha gibi ele alıyordu. ``session["user_id"]`` yazan hiçbir üretim yolu
        olmadığı için dal her istekte JWT'ye düşüyordu; yine de yetki kararı
        iki kaynağa bölünmüştü.

        Burada JWT **kasıtlı olarak yok**: oturum tek başına duruyor. Kanıt
        gözlenen davranış değil, session yoluna hiç girilmediğidir —
        ``db.users.find_one`` çağrılırsa test bilerek patlar.
        """
        register_user(client)

        class _Users:
            @staticmethod
            def find_one(_query):
                raise AssertionError("session yoluna gidilmemeli")

        monkeypatch.setattr("app.admin.web.db", SimpleNamespace(users=_Users()))
        with client.session_transaction() as sess:
            sess["user_id"] = "session-user-id"

        resp = client.get("/admin/login")

        _assert_page(resp, "TOPRAK")

    def test_login_page_redirects_for_jwt_admin(self, client, mongodb):
        """JWT ile giriş yapan admin oturum alanı boşken de dashboard'a gider."""
        headers = _login_headers(client, mongodb)

        resp = client.get("/admin/login", headers=headers)

        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/dashboard"

    def test_stale_session_does_not_shadow_jwt_admin(
        self, client, mongodb, monkeypatch
    ):
        """Session okunmaya çalılmaz; JWT admin tek başına tanınır.

        Eski dal, session kaydı okunurken hata olursa JWT'ye düşüyordu. Artık
        hiç denenmiyor: ``db.users.find_one`` çağrılırsa test bilerek patlar.
        """
        headers = _login_headers(client, mongodb)

        class _Users:
            @staticmethod
            def find_one(_query):
                raise AssertionError("session yoluna gidilmemeli")

        monkeypatch.setattr("app.admin.web.db", SimpleNamespace(users=_Users()))
        with client.session_transaction() as sess:
            sess["user_id"] = "session-user-id"

        resp = client.get("/admin/login", headers=headers)

        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/dashboard"

    def test_invalid_cookie_token_redirects_to_login(self, client):
        client.set_cookie("token", "not-a-jwt")
        resp = client.get("/admin/dashboard")
        assert resp.status_code == 302
        assert resp.headers["Location"] == "/admin/login"

    @pytest.mark.parametrize(
        "path,heading",
        [
            ("/admin/farms", "Çiftlik Yönetimi"),
            ("/admin/devices", "Cihaz Yönetimi"),
            ("/admin/analytics", "Platform Analitikleri"),
            ("/admin/backup", "Sistem & Yedekleme"),
            # NOT: /admin/control buradan çıkarıldı — artık YALNIZCA "yönetici"
            # rolüne açık; aşağıdaki TestYoneticiKontrol sinifi kapsar.
        ],
    )
    def test_secondary_pages_render(self, client, mongodb, path, heading):
        headers = _login_headers(client, mongodb)
        resp = client.get(path, headers=headers)
        _assert_page(resp, heading)


class TestYoneticiKontrol:
    """/admin/control (Sistem Kontrol Merkezi) yalnızca 'yönetici' rolüne açık.

    Rol hiyerarşisi: yönetici > admin. Kill-switch (sistemi kapatma) yetkisi
    en üst role verildiği için sayfa ve API sıradan admin'i geçirmez.
    """

    def test_yonetici_control_render_eder(self, client, mongodb):
        headers = _login_headers(client, mongodb, role="yönetici")
        resp = client.get("/admin/control", headers=headers)
        _assert_page(resp, "Sistem Kontrol Merkezi")

    def test_admin_control_giremez(self, client, mongodb):
        """Sıradan 'admin' kontrol merkezine giremez (sınır kanıtı)."""
        headers = _login_headers(client, mongodb)  # role="admin"
        resp = client.get("/admin/control", headers=headers)
        assert resp.status_code in (302, 403), resp.status_code
        assert "Sistem Kontrol Merkezi" not in resp.get_data(as_text=True)

    def test_kullanici_control_giremez(self, client, mongodb):
        """Sıradan kullanıcı da giremez."""
        headers = _login_headers(client, mongodb, role="user")
        resp = client.get("/admin/control", headers=headers)
        assert resp.status_code in (302, 403), resp.status_code


class TestAdminWebHealthFallbacks:
    """_health_payload hata yolları: mongo/redis/cihaz sorgusu erişilemezse."""

    def test_mongo_client_missing_reports_down(self, client, monkeypatch):
        monkeypatch.setattr("app.admin.web.db_instance.client", None)
        resp = client.get("/admin/api/health")
        assert resp.status_code == 200
        assert resp.get_json()["mongo"] == "down"

    def test_mongo_ping_failure_reports_down(self, client, monkeypatch):
        class _FailingAdmin:
            @staticmethod
            def command(*args, **kwargs):
                raise ConnectionFailure("ping failed")

        class _FailingClient:
            admin = _FailingAdmin()

        monkeypatch.setattr("app.admin.web.db_instance.client", _FailingClient())
        resp = client.get("/admin/api/health")
        assert resp.get_json()["mongo"] == "down"

    def test_redis_failure_reports_down(self, client, monkeypatch):
        class _FailingRedis:
            @staticmethod
            def ping():
                raise RedisError("redis down")

        from app.services.cache import cache

        monkeypatch.setattr(cache, "_redis", _FailingRedis())
        resp = client.get("/admin/api/health")
        assert resp.get_json()["redis"] == "down"

    def test_device_query_failure_defaults_to_zero(self, client, monkeypatch):
        import app.database as database_module

        class _FailingDevices:
            @staticmethod
            def count_documents(_query):
                raise PyMongoError("device query failed")

        monkeypatch.setattr(
            database_module, "db", SimpleNamespace(devices=_FailingDevices())
        )
        resp = client.get("/admin/api/health")
        assert resp.get_json()["devices"] == {
            "total": 0,
            "online_15m": 0,
            "offline": 0,
        }


class TestAdminWebRateLimitStats:
    """_rate_limit_stats: Redis LIMITER anahtar taraması ve üst sınır."""

    @staticmethod
    def _purge_limiter_keys(redis_conn):
        """LIMITER* anahtarlarını sil (tarama sonucunu deterministik yapar)."""
        keys = list(redis_conn.scan_iter("LIMITER*", count=200))
        if keys:
            redis_conn.delete(*keys)

    def test_unavailable_without_redis_url(self, app, monkeypatch):
        from app.admin.web import _rate_limit_stats

        monkeypatch.setitem(app.config, "RATELIMIT_STORAGE_URI", "")
        monkeypatch.setitem(app.config, "REDIS_URL", "")
        with app.app_context():
            assert _rate_limit_stats() == {"available": False, "entries": []}

    def test_unavailable_for_invalid_redis_url(self, app, monkeypatch):
        """Geçersiz Redis URL'i (ValueError) istatistiği boş bırakır."""
        from app.admin.web import _rate_limit_stats

        monkeypatch.setitem(app.config, "RATELIMIT_STORAGE_URI", "not-a-valid-url")
        with app.app_context():
            assert _rate_limit_stats() == {"available": False, "entries": []}

    def test_reads_limiter_keys_and_caps_at_50(self, app):
        import redis as redis_module

        from app.admin.web import _rate_limit_stats

        with app.app_context():
            url = app.config.get("RATELIMIT_STORAGE_URI") or app.config.get("REDIS_URL")
            redis_conn = redis_module.Redis.from_url(url, decode_responses=True)
            try:
                redis_conn.ping()
            except RedisError:
                redis_conn.close()
                pytest.skip("Redis erisilemiyor")
            try:
                # 1) Sayacı 0 olan anahtar → zcount yolu denenir (WRONGTYPE → 0)
                self._purge_limiter_keys(redis_conn)
                redis_conn.set("LIMITER_unit_zero", "0")
                zero_stats = _rate_limit_stats()

                # 2) 50+ sayaç → liste 50 kayıtta kesilir (break yolu)
                self._purge_limiter_keys(redis_conn)
                for i in range(52):
                    redis_conn.set(f"LIMITER_unit_{i}", "3")
                bulk_stats = _rate_limit_stats()
            finally:
                self._purge_limiter_keys(redis_conn)
                redis_conn.close()

        assert zero_stats == {"available": True, "entries": []}
        assert bulk_stats["available"] is True
        assert len(bulk_stats["entries"]) == 50
