"""E2E testleri — Playwright tarayıcı otomasyonu + HTTP uçları.

Çalıştırma:
    pytest tests/test_e2e_playwright.py

Sunucu gerektirir (varsayılan ``http://localhost:8090``; ``E2E_BASE_URL``
ile değiştirilebilir). Sunucu erişilemezse testler **gerekçeli olarak
atlanır** — CI'da sunucu koşmadığı için beklenen davranış budur.

Neden kalıcı skip kaldırıldı
---------------------------
Bu dosyadaki 9 test ``@pytest.mark.skip(reason=...)`` ile KALICI olarak
kapatılmıştı: hiçbir koşuda çalışmıyorlardı. Kalıcı skip yeşil görünür
ama **sıfır kapsam** demektir; üstelik içlerindeki iddialar zamanla
bayatlamıştı (login formu artık ``identifier`` + ``pw`` kullanıyor,
``/dashboard`` sunucu tarafında değil istemci tarafında yönlendiriyor).
Artık koşula bağlı skip kullanılıyor: sunucu varsa gerçek test koşar.
"""

import os
import re

import pytest
import requests

BASE_URL = os.environ.get("E2E_BASE_URL", "http://localhost:8090")

# İstemci tarafı yönlendirme: /dashboard kimliksizken location.href ile
# /login'e gider (sunucu 200 döner), bu yüzden URL beklenir.
_LOGIN_URL = re.compile(r".*/login.*")


def _server_up() -> bool:
    """Sunucu ayakta mı? (sağlık ucu 200/404 dönerse erişilebilir sayılır)"""
    try:
        resp = requests.get(f"{BASE_URL}/health", timeout=5)
        return resp.status_code in (200, 404)
    except Exception:
        return False


@pytest.fixture(autouse=True)
def _sunucu_gerekli():
    """Sunucu yoksa testleri anlamlı bir gerekçeyle atla."""
    if not _server_up():
        pytest.skip(f"Sunucu erisilebilir degil: {BASE_URL}")


class TestLoginFlow:
    """Login akışı E2E testleri."""

    def test_login_page_loads(self, page):
        """Login sayfası yüklenmeli."""
        page.goto(f"{BASE_URL}/login")
        assert "login" in page.url.lower()
        baslik = page.title()
        assert "TOPRAK" in baslik or "Giriş" in baslik, baslik

    def test_login_form_elements(self, page):
        """Login formunda kimlik + parola + gönder butonu olmalı.

        9.97: eski test ``input[type='email']`` / ``input[name='email']``
        arıyordu; güncel form telefon VEYA e-posta kabul eden tek bir
        ``#identifier`` alanı kullanıyor. Yani bu test o hâliyle güncel
        formda ASLA geçemezdi.
        """
        page.goto(f"{BASE_URL}/login")
        page.wait_for_load_state("networkidle")

        assert page.locator("#identifier").count() == 1, "kimlik alanı yok"
        assert page.locator("#pw").count() == 1, "parola alanı yok"
        buton = page.locator("button[type='submit'], input[type='submit']")
        assert buton.count() > 0, "gönder butonu yok"

    def test_register_page_loads(self, page):
        """Kayıt sayfası yüklenmeli."""
        page.goto(f"{BASE_URL}/register")
        assert "register" in page.url.lower()

    def test_dashboard_redirects_to_login(self, page):
        """Girişsiz dashboard isteği login'e yönlendirmeli.

        Önce `test_navigation_to_dashboard` adıyla, `LoginFlow` sınıfı
        içinde ve **assert'siz** duruyordu — "hata vermedi" yeşili.
        Yönlendirme istemci tarafında olduğu için URL beklenir.
        """
        page.goto(f"{BASE_URL}/dashboard")
        page.wait_for_url(_LOGIN_URL, timeout=15000)
        assert "/login" in page.url.lower(), page.url


class TestDashboard:
    """Dashboard E2E testleri."""

    def test_dashboard_requires_auth(self, page):
        """Dashboard auth gerektirir: login formuna düşmeli."""
        page.goto(f"{BASE_URL}/dashboard")
        page.wait_for_url(_LOGIN_URL, timeout=15000)
        assert page.locator("form").count() > 0, "login formu yok"

    def test_static_files_loaded(self, page):
        """Statik dosyalar yüklenmeli."""
        page.goto(f"{BASE_URL}/login")
        page.wait_for_load_state("networkidle")

        css_loaded = page.evaluate("() => document.styleSheets.length > 0")
        assert css_loaded


class TestAPIEndpoints:
    """API uçları E2E testleri (HTTP; tarayıcı gerekmez)."""

    def test_health_endpoint(self):
        """Health ucu çalışmalı."""
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        assert response.status_code == 200
        data = response.json()
        assert "status" in data, data

    def test_metrics_endpoint(self):
        """Metrics ucu Prometheus formatında olmalı."""
        response = requests.get(f"{BASE_URL}/metrics", timeout=5)
        assert response.status_code == 200
        # 9.52: 200 + boş gövde geçerdi. Prometheus exposition formatı
        # `# HELP`/`# TYPE` satırları ve en az bir metrik içermeli.
        govde = response.text
        assert "# HELP" in govde, f"Prometheus yardım satırı yok: {govde[:200]!r}"
        assert "# TYPE" in govde, f"Prometheus tip satırı yok: {govde[:200]!r}"
        assert len(govde.strip()) > 100, f"metrik gövdesi boş: {len(govde)} karakter"

    def test_404_page(self):
        """Olmayan sayfa 404 dönmeli."""
        response = requests.get(f"{BASE_URL}/nonexistent-page", timeout=5)
        assert response.status_code == 404


# ── Playwright fixtures (isteğe bağlı) ──────────────────────────────────
@pytest.fixture
def page():
    """Playwright page fixture'ı."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("Playwright kurulu degil")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        pg = browser.new_page()
        try:
            yield pg
        finally:
            browser.close()
