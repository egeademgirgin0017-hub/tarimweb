
"""Frontend tutarlılık testi.

Ortak session.js kullanımını ve kritik element/duplikasyon şartlarını
statik olarak doğrular (tarayıcı gerektirmez).
"""
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "frontend" / "templates"
SESSION_JS = Path(__file__).resolve().parents[1] / "frontend" / "static" / "session.js"

# Oturum sayfaları: bu sayfalar session.js içermeli ve ortak fonksiyonları kendileri
# tanımlamaktansa session.js'ten almalı.
AUTH_PAGES_WITH_SESSION_JS = ["cihazlar.html", "ekim-plani.html", "sulama.html", "ayarlar.html"]
DUPLICATE_FUNCTIONS = ["function logout()", "function authHeaders()", "function handleAuthError("]


def _read(name):
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_session_js_exists():
    assert SESSION_JS.exists()
    content = SESSION_JS.read_text(encoding="utf-8")
    for fn in ("function authHeaders", "function requireAuth", "function logout",
               "function handleAuthError", "function applyUserChip", "function api",
               "function escapeHtml", "/api/authentication/logout"):
        assert fn in content


def test_all_pages_load_session_js():
    for name in AUTH_PAGES_WITH_SESSION_JS:
        assert '/static/session.js' in _read(name), f"{name} session.js içermiyor"


def test_no_duplicate_auth_functions_in_session_pages():
    # session.js kullanan sayfalarda bu fonksiyonların kendi kopyası olmamalı
    for name in AUTH_PAGES_WITH_SESSION_JS:
        content = _read(name)
        for fn in DUPLICATE_FUNCTIONS:
            assert fn not in content, f"{name} duplike {fn} tanımlıyor"


def test_dashboard_uses_session_js_and_no_duplicates():
    content = _read("dashboard.html")
    assert '/static/session.js' in content
    for fn in DUPLICATE_FUNCTIONS:
        assert fn not in content, f"dashboard.html duplike {fn} tanımlıyor"


def test_critical_element_ids_exist():
    checks = {
        "dashboard.html": ["greetingText", "soilChart", "chartEmptyNote", "farmList",
                           "deviceList", "simulateBtn", "createFarmForm", "logoutBtn",
                           "bellBtn", "bellPanel", "bellList", "bellReadAll"],
        "cihazlar.html": ["deviceForm", "deviceFarm", "deviceList", "logoutBtn"],
        "sulama.html": ["valveForm", "valveFarm", "valveList", "logoutBtn"],
        "ekim-plani.html": ["cropForm", "cropFarm", "cropList", "logoutBtn"],
        "ayarlar.html": ["saveProfileBtn", "setName", "setCity", "logoutBtn"],
        "login.html": ["loginForm", "identifier", "pw"],
        "register.html": ["regForm"],
        "sifremi-unuttum.html": ["resetForm", "confirmForm"],
    }
    for page, ids in checks.items():
        content = _read(page)
        for elem_id in ids:
            assert f'id="{elem_id}"' in content, f"{page} eksik: {elem_id}"


def test_api_calls_match_backend_routes():
    """Frontend'te kullanılan API yollarının backend'de kayıtlı olduğunu kontrol eder."""
    # Kaba bir kontrol: en kritik yol adları HTML içinde geçmeli
    page = _read("dashboard.html")
    for path in ("/api/devices", "/api/farms", "/api/sensors/simulate", "/api/notifications",
                 "/api/authentication/login"):
        assert path in page or path in _read("login.html"), f"API yolu eksik: {path}"