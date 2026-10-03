"""
E2E Tests - Playwright ile tarayici otomasyon testleri.
Kurulum: pip install playwright && playwright install
Calistir: pytest tests/test_e2e_playwright.py --slowmo=1000
"""

import pytest


class TestLoginFlow:
    """Login akisi E2E testleri."""

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_login_page_loads(self, page):
        """Login sayfasi yuklenmeli."""
        page.goto("http://localhost:8090/login")
        assert page.title() == "TOPRAK" or "login" in page.url.lower()

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_login_form_elements(self, page):
        """Login formu elementleri olmali."""
        page.goto("http://localhost:8090/login")
        page.wait_for_load_state("networkidle")

        # Form elementleri kontrol
        assert page.locator("input[type='email'], input[name='email']").count() > 0
        assert (
            page.locator("input[type='password'], input[name='password']").count() > 0
        )
        assert page.locator("button[type='submit'], input[type='submit']").count() > 0

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_register_page_loads(self, page):
        """Register sayfasi yuklenmeli."""
        page.goto("http://localhost:8090/register")
        assert "register" in page.url.lower()

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_dashboard_redirects_to_login(self, page):
        """Girişsiz dashboard isteği login'e yönlendirmeli.

        Önce `test_navigation_to_dashboard` adıyla, `LoginFlow` sınıfı
        içinde ve **assert'siz** duruyordu — "hata vermedi" yeşili.
        """
        page.goto("http://localhost:8090/dashboard")
        page.wait_for_load_state("networkidle")
        assert (
            "/login" in page.url.lower()
        ), f"girişsiz dashboard login'e yönlendirilmedi: {page.url}"


class TestDashboard:
    """Dashboard E2E testleri."""

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_dashboard_requires_auth(self, page):
        """Dashboard auth gerektirir."""
        page.goto("http://localhost:8090/dashboard")
        page.wait_for_load_state("networkidle")
        # Login sayfasina yonlendirilmeli
        assert "login" in page.url.lower() or page.locator("form").count() > 0

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_static_files_loaded(self, page):
        """Static dosyalar yuklenmeli."""
        page.goto("http://localhost:8090/login")
        page.wait_for_load_state("networkidle")

        # CSS kontrol
        css_loaded = page.evaluate("() => document.styleSheets.length > 0")
        assert css_loaded


class TestAPIEndpoints:
    """API endpoint E2E testleri."""

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_health_endpoint(self, request):
        """Health endpoint calismali."""
        import requests

        response = requests.get("http://localhost:8090/health", timeout=5)
        assert response.status_code == 200
        data = response.json()
        assert "status" in data

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_metrics_endpoint(self, request):
        """Metrics endpoint calismali."""
        import requests

        response = requests.get("http://localhost:8090/metrics", timeout=5)
        assert response.status_code == 200
        # 9.52: 200 + boş gövde geçerdi. Prometheus exposition formatı
        # `# HELP`/`# TYPE` satırları ve en az bir metrik içermeli.
        govde = response.text
        assert "# HELP" in govde, f"Prometheus yardım satırı yok: {govde[:200]!r}"
        assert "# TYPE" in govde, f"Prometheus tip satırı yok: {govde[:200]!r}"
        assert len(govde.strip()) > 100, f"metrik gövdesi boş: {len(govde)} karakter"

    @pytest.mark.skip(reason="E2E test - requires running server and Playwright")
    def test_404_page(self, request):
        """404 sayfasi calismali."""
        import requests

        response = requests.get("http://localhost:8090/nonexistent-page", timeout=5)
        assert response.status_code == 404


# Playwright fixtures (istege bagli)
@pytest.fixture
def page():
    """Playwright page fixture."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            yield page
            browser.close()
    except ImportError:
        pytest.skip("Playwright kurulu degil")
