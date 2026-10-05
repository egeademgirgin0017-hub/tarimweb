"""Frontend tutarlılık testi.

Ortak session.js kullanımını ve kritik element/duplikasyon şartlarını
statik olarak doğrular (tarayıcı gerektirmez).
"""

from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "frontend" / "templates"
SESSION_JS = Path(__file__).resolve().parents[1] / "frontend" / "static" / "session.js"
MOBILE_DIR = Path(__file__).resolve().parents[1] / "mobile"

# Oturum sayfaları: bu sayfalar session.js içermeli ve ortak fonksiyonları kendileri
# tanımlamaktansa session.js'ten almalı.
AUTH_PAGES_WITH_SESSION_JS = [
    "cihazlar.html",
    "ekim-plani.html",
    "sulama.html",
    "ayarlar.html",
    "harita.html",
    "karsilastirma.html",
]
DUPLICATE_FUNCTIONS = [
    "function logout()",
    "function authHeaders()",
    "function handleAuthError(",
]


def _read(name):
    return (TEMPLATES / name).read_text(encoding="utf-8")


def test_session_js_exists():
    assert SESSION_JS.exists()
    content = SESSION_JS.read_text(encoding="utf-8")
    for fn in (
        "function authHeaders",
        "function requireAuth",
        "function logout",
        "function handleAuthError",
        "function applyUserChip",
        "function api",
        "function escapeHtml",
        "/api/authentication/logout",
    ):
        assert fn in content


def test_all_pages_load_session_js():
    for name in AUTH_PAGES_WITH_SESSION_JS:
        assert "/static/session.js" in _read(name), f"{name} session.js içermiyor"


def test_no_duplicate_auth_functions_in_session_pages():
    # session.js kullanan sayfalarda bu fonksiyonların kendi kopyası olmamalı
    for name in AUTH_PAGES_WITH_SESSION_JS:
        content = _read(name)
        for fn in DUPLICATE_FUNCTIONS:
            assert fn not in content, f"{name} duplike {fn} tanımlıyor"


def test_dashboard_uses_session_js_and_no_duplicates():
    content = _read("dashboard.html")
    assert "/static/session.js" in content
    for fn in DUPLICATE_FUNCTIONS:
        assert fn not in content, f"dashboard.html duplike {fn} tanımlıyor"


def test_critical_element_ids_exist():
    checks = {
        "dashboard.html": [
            "greetingText",
            "soilChart",
            "chartEmptyNote",
            "farmList",
            "deviceList",
            "logoutBtn",
            "bellBtn",
            "bellPanel",
            "bellList",
            "bellReadAll",
        ],
        "cihazlar.html": ["deviceList", "logoutBtn"],
        "sulama.html": ["valveForm", "valveFarm", "valveList", "logoutBtn"],
        "ekim-plani.html": ["cropForm", "cropFarm", "cropList", "logoutBtn"],
        "ayarlar.html": [
            "saveProfileBtn",
            "setName",
            "setCity",
            "logoutBtn",
            "savePrefsBtn",
            "setPush",
            "setWeekly",
        ],
        "harita.html": ["map", "logoutBtn"],
        "karsilastirma.html": [
            "devA",
            "devB",
            "days",
            "compareBtn",
            "statsGrid",
            "chart",
            "logoutBtn",
        ],
        "login.html": ["loginForm", "identifier", "pw"],
        "register.html": ["regForm"],
        "sifremi-unuttum.html": ["resetForm", "confirmForm"],
    }
    for page, ids in checks.items():
        content = _read(page)
        for elem_id in ids:
            assert f'id="{elem_id}"' in content, f"{page} eksik: {elem_id}"


def test_esp_data_tool_admin_only():
    """Sahte veri aracı (simulate) ve tarla/cihaz ekleme yalnızca admin.html'de olmalı.

    Dashboard'da tarla ekleme, cihaz ekleme ve il/ilçe seçimi bulunmamalı;
    tarlalar admin tarafından cihazla birlikte eklenir.
    """
    dashboard = _read("dashboard.html")
    assert "farmCity" not in dashboard, "dashboard'da il seçimi olmamalı"
    assert "farmDistrict" not in dashboard, "dashboard'da ilçe seçimi olmamalı"
    assert "farmDevice" not in dashboard, "dashboard'da cihaz seçimi olmamalı"
    assert "createFarmForm" not in dashboard, "dashboard'da tarla ekleme formu olmamalı"

    admin = _read("admin.html")
    assert "/api/admin/esp/generate" in admin or "esp/generate" in admin
    assert (
        "/api/admin/devices/register" in admin
    ), "admin'de cihaz kayıt endpoint'i olmalı"


def test_new_pages_served(client):
    """Harita ve karşılaştırma sayfaları TAM HTML dokümanı dönmeli."""
    for path in ("/harita", "/karsilastirma"):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} -> {resp.status_code}"
        body = resp.get_data(as_text=True)
        head = body[:60].lower()
        assert "<!doctype html>" in head or "<html" in head, f"{path} HTML değil"
        assert "TOPRAK" in body, f"{path} kabuk sayfası eksik"
        assert "</html>" in body.lower(), f"{path} eksik HTML dokümanı"


def test_new_pages_use_map_and_chart_libraries():
    """Harita Leaflet, karşılaştırma Chart.js kullanmalı."""
    harita = _read("harita.html")
    assert "leaflet" in harita.lower()
    assert "/api/map/data" in harita

    karsilastirma = _read("karsilastirma.html")
    assert "chart.js" in karsilastirma.lower()
    assert "/api/compare/devices" in karsilastirma


def test_ayarlar_page_has_download_buttons():
    """Ayarlar sayfası rapor/Excel indirme butonlarını içermeli."""
    content = _read("ayarlar.html")
    for url in (
        "/api/reports/weekly",
        "/api/reports/monthly",
        "/api/excel/all",
        "/api/excel/sensors",
        "/api/excel/devices",
    ):
        assert url in content, f"Indirme butonu eksik: {url}"
    assert "dl-btn" in content


def test_api_calls_match_backend_routes():
    """Frontend'te kullanılan API yollarının backend'de kayıtlı olduğunu kontrol eder."""
    # Kaba bir kontrol: en kritik yol adları HTML içinde geçmeli
    page = _read("dashboard.html")
    admin = _read("admin.html")
    for path in (
        "/api/devices",
        "/api/farms",
        "/api/notifications",
        "/api/authentication/login",
    ):
        assert path in page or path in _read("login.html"), f"API yolu eksik: {path}"
    # Sahte veri aracı dashboard'dan kaldırıldı; admin panelinde ESP Data sekmesinde
    assert "/api/admin/esp/generate" in admin or "/api/sensors/simulate" in admin


def test_mobile_pwa_files_exist():
    """PWA dosyaları ve ikonlar mevcut olmalı."""
    assert (MOBILE_DIR / "manifest.json").exists()
    assert (MOBILE_DIR / "sw.js").exists()
    assert (MOBILE_DIR / "index.html").exists()
    # Service worker ve manifest içerik işaretçileri
    manifest = (MOBILE_DIR / "manifest.json").read_text(encoding="utf-8")
    assert "TOPRAK" in manifest or "toprak" in manifest.lower()
    assert "icon-192.png" in manifest and "icon-512.png" in manifest
    sw = (MOBILE_DIR / "sw.js").read_text(encoding="utf-8")
    assert "CACHE_NAME" in sw
    assert "addEventListener" in sw


def test_mobile_page_has_pwa_meta():
    """Mobil ana sayfa PWA meta etiketlerini ve kilidi içermeli."""
    page = (MOBILE_DIR / "index.html").read_text(encoding="utf-8")
    assert 'rel="manifest"' in page
    assert 'name="theme-color"' in page
    assert "beforeinstallprompt" in page
    assert "serviceWorker" in page
    # Tüm bölümlere menü linkleri
    for href in (
        "/login",
        "/register",
        "/dashboard",
        "/cihazlar",
        "/ekim-plani",
        "/sulama",
        "/ayarlar",
        "/sifremi-unuttum",
    ):
        assert href in page, f"Mobil menü eksik: {href}"


def test_pwa_routes_served(client):
    """Flask uygulaması PWA uçlarını servis etmeli (web + mobil)."""
    resp = client.get("/mobile")
    assert resp.status_code == 200
    assert b"TOPRAK" in resp.data or b"toprak" in resp.data.lower()

    # Web PWA manifest'i (ana sitedeki 10+ template bu yolu kullanir)
    resp = client.get("/manifest.json")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["name"] == "TOPRAK — Akıllı Tarım Platformu"
    assert body["start_url"] == "/dashboard"
    assert body["icons"][0]["src"] == "/static/icons/icon-192.png"

    resp = client.get("/sw.js")
    assert resp.status_code == 200
    assert b"CACHE_NAME" in resp.data

    # Mobil PWA manifest'i ve SW'si ayri alt yollarda servis edilir
    resp = client.get("/mobile/manifest.json")
    assert resp.status_code == 200
    mobile_body = resp.get_json()
    assert mobile_body["name"] == "TOPRAK — Akıllı Tarım"
    assert mobile_body["start_url"] == "/mobile"

    resp = client.get("/mobile/sw.js")
    assert resp.status_code == 200
    assert b"CACHE_NAME" in resp.data

    resp = client.get("/static/icons/icon-192.png")
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"


ROOT = Path(__file__).resolve().parents[1]


def test_service_workers_guard_against_ngrok_interstitial():
    """SW'ler ngrok uyari sayfasini onbellege yazmamali.

    Ngrok free-tier, tarayici benzeri isteklere JS/JSON yerine HTML uyari
    sayfasi (HTTP 200) doner. SW'ler bu yaniti cache'lerse leaflet.js gibi
    varliklar kalici olarak bozulur. Bu testler korumanin kaldirilmadigini
    dogrular.
    """
    web_sw = (ROOT / "frontend" / "static" / "sw.js").read_text(encoding="utf-8")
    mobile_sw = (ROOT / "mobile" / "sw.js").read_text(encoding="utf-8")
    for sw in (web_sw, mobile_sw):
        assert (
            "ngrok-skip-browser-warning" in sw
        ), "SW interstitial atlatma basligini kullanmiyor"
        assert "x-correlation-id" in sw, "SW gercek yanit ayrimini yapmiyor"
        assert "text/html" in sw, "SW HTML yanitlari icin koruma icermiyor"
        # addAll yanitlari dogrulamaz; dogrulanmis tekil fetch kullanilmali
        assert "cache.addAll" not in sw, "SW dogrulanmamis cache.addAll kullaniyor"


def test_sw_css_js_network_first():
    """9.93: CSS/JS network-first olmali (cache-first bayat CSS'i gizliyordu).

    Bulgu: duzeltme sunucuya hemen ulastigi halde tarayici `/static/`
    altinda eski `style.min.css`i onbellekten sunmaya devam ediyordu.
    `cache-control: no-cache` basligi SW tarafindan hic okunmuyordu;
    kullanici "hala yesil" diye geri bildiriyordu. Kanit: `_sw_proof.py`
    (isaret TEK yuklemede gelmeli).

    Bu test iki yonu de kilitler:
      1) CSS/JS dali ONCE fetch etmeli (network-first)
      2) `caches.match` yalnizca `.catch` fallback'i olmali - eski
         `caches.match(req).then((hit) => hit || fetch...)` deseni
         geri gelirse (cache-first) kirmizi duser.
    """
    sw = (ROOT / "frontend" / "static" / "sw.js").read_text(encoding="utf-8")

    # CSS/JS dali: `const CSS_JS` ile `return;` arasini al
    bas = sw.find("const CSS_JS")
    assert bas != -1, "CSS/JS dali sw.js'de bulunamadi (9.93 dalini silmissin?)"
    bit = sw.find("return;", bas)
    assert bit != -1, "CSS/JS dali kapanmamis"
    dali = sw[bas:bit]

    fetch_idx = dali.find("fetch(withSkipHeader(req))")
    cache_idx = dali.find("caches.match(req)")
    assert fetch_idx != -1, "CSS/JS dali fetch ile baslamiyor (network-first kirildi)"
    assert cache_idx != -1, "CSS/JS dali cevrimdisi fallback'i yok (offline kirilir)"
    assert fetch_idx < cache_idx, (
        "CSS/JS dali ONCE cache'e bakiyor (cache-first geri geldi); "
        "9.93 hatasi: bayat CSS kullanicidan gizlenir"
    )
    # cache-first deseninin imkansi geri donusu degil: dallanmada cache
    # eslesmesi fetch'ten once gelmemeli
    assert "hit ||" not in dali, "CSS/JS dali cache-hit oneceliginde (eski desen)"


def test_session_js_sends_ngrok_skip_header():
    """session.js API cagrilarinda ngrok atlatma basligini gondermeli."""
    content = SESSION_JS.read_text(encoding="utf-8")
    assert "ngrok-skip-browser-warning" in content
    assert "parseBody" in content


def test_harita_recovers_when_leaflet_missing():
    """Harita sayfasi, Leaflet yuklenemezse onbellegi temizleyip kurtarmali."""
    content = _read("harita.html")
    assert "recoverLeafletLibrary" in content
    assert "typeof L === 'undefined'" in content


def test_favicon_reference_resolves():
    """base.html'in favicon referansi gercekten var olan bir dosyaya gitmeli."""
    assert "/static/icons/favicon.ico" in _read("base.html")
    assert (ROOT / "frontend" / "static" / "icons" / "favicon.ico").exists()
