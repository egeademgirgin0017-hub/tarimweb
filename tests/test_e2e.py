"""
TOPRAK Platform - E2E Testler (Playwright + Selenium fallback)
================================================================
Kullanim:
    # Playwright ile (onerilen):
    pytest tests/test_e2e.py -v -m e2e

    # Sadece hizli smoke testler:
    pytest tests/test_e2e.py -v -m "e2e and smoke"

Not: Bu testler calisan bir sunucu gerektirir (BASE_URL).
Sunucu yoksa testler otomatik atlanir (skip).
"""

import os

import pytest
import requests

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:5000")


def _server_up() -> bool:
    try:
        resp = requests.get(f"{BASE_URL}/health", timeout=5)
        return resp.status_code in (200, 404)
    except Exception:
        return False


# --- Playwright UI testleri -------------------------------------------------

try:
    import playwright.sync_api  # noqa: F401

    _PLAYWRIGHT_AVAILABLE = True
except ImportError:
    _PLAYWRIGHT_AVAILABLE = False

needs_playwright = pytest.mark.skipif(
    not _PLAYWRIGHT_AVAILABLE, reason="playwright kurulu degil"
)


@pytest.mark.e2e
@pytest.mark.smoke
@needs_playwright
class TestPublicPages:
    """Herkese acik sayfalar yukleniyor mu?"""

    @pytest.fixture(autouse=True)
    def _setup(self):
        if not _server_up():
            pytest.skip(f"Sunucu erisilebilir degil: {BASE_URL}")
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=True)
        self.page = self.browser.new_page()
        yield
        self.browser.close()
        self._pw.stop()

    def test_home_loads(self):
        self.page.goto(BASE_URL, timeout=15000)
        assert self.page.title() != ""
        # 500 hatasi yok
        assert "Internal Server Error" not in self.page.content()

    def test_login_page_loads(self):
        self.page.goto(f"{BASE_URL}/login", timeout=15000)
        content = self.page.content().lower()
        assert "login" in content or "giri" in content or "email" in content

    def test_register_page_loads(self):
        self.page.goto(f"{BASE_URL}/register", timeout=15000)
        content = self.page.content().lower()
        assert "register" in content or "kay" in content or "email" in content

    def test_404_page(self):
        resp = self.page.goto(f"{BASE_URL}/boyle-bir-sayfa-yok-xyz", timeout=15000)
        # 9.52: `resp.status in (200, 404)` iki değerli bir kalandı — her iki
        # durumda da test geçiyordu, yani sayfa 200 dönse bile (404 handler
        # çalışmıyorsa) test yeşil kalırdı. Artık 404 kesin bekleniyor.
        assert resp.status == 404, f"olmayan sayfa 404 vermeliydi: {resp.status}"


@pytest.mark.e2e
@needs_playwright
class TestAuthFlow:
    """Kayit -> giris -> cikis akisi."""

    @pytest.fixture(autouse=True)
    def _setup(self):
        if not _server_up():
            pytest.skip(f"Sunucu erisilebilir degil: {BASE_URL}")
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=True)
        self.page = self.browser.new_page()
        yield
        self.browser.close()
        self._pw.stop()

    def test_api_register_login_logout(self):
        import uuid

        email = f"e2e-{uuid.uuid4().hex[:8]}@test.com"
        password = "E2eTest123!"

        # Kayit (9.96: kayit ucu /api/authentication'da degil, /api/users altinda)
        r = requests.post(
            f"{BASE_URL}/api/users/register",
            json={"name": "E2E Test", "email": email, "password": password},
            timeout=10,
        )
        assert r.status_code in (200, 201, 400, 409), r.text

        # Giris
        r = requests.post(
            f"{BASE_URL}/api/authentication/login",
            json={"email": email, "password": password},
            timeout=10,
        )
        assert r.status_code == 200, r.text
        token = r.json().get("token") or r.json().get("access_token")
        assert token, f"Token alinamadi: {r.text}"

        # Korumali endpoint
        r = requests.get(
            f"{BASE_URL}/api/authentication/me",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        assert r.status_code == 200, r.text


@pytest.mark.e2e
class TestWeatherAPI:
    """Weather API uc noktalari (auth'lu)."""

    def test_weather_requires_auth(self):
        if not _server_up():
            pytest.skip(f"Sunucu erisilebilir degil: {BASE_URL}")
        r = requests.get(f"{BASE_URL}/api/weather/current?lat=41&lon=29", timeout=10)
        assert r.status_code in (401, 400)

    def test_weather_city_requires_auth(self):
        if not _server_up():
            pytest.skip(f"Sunucu erisilebilir degil: {BASE_URL}")
        r = requests.get(
            f"{BASE_URL}/api/weather/current-by-city?city=Istanbul", timeout=10
        )
        assert r.status_code in (401, 400)
