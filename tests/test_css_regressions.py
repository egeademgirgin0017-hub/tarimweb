"""frontend/static/css/style.css — 9.75 CSS regresyon testleri.

Bu dosya 9.75'te iki GERCEK, tarayicida olculmus hatayi kisitlar:

1. `.stat-grid` dosyanin EN SONUNDA `repeat(auto-fit,minmax(200px,1fr))`
   ile tanimliydi. Ayni ozguluktaki mobil kurali
   (`@media(max-width:768px) .stat-grid{grid-template-columns:1fr}`)
   yine dosyanin ustunde oldugu icin EZILIYORDU.
   Playwright olcumu: 768px'te 3 kolon -> kartlar 2 satira bolunuyordu.
   Mobilde tek kolon olmaliydi.

2. Dort girdi bileseni base kuralda `outline:none` yaziyor, fakat
   `:focus` kurallari yalnizca `border-color` degistiriyordu. Sonuc:
   odak gostergesi TAMAMEN kayboluyordu (WCAG 2.4.7 ihlali).

Kurallar:
  * Playwright/Chromium yoksa testler ATLANIR (normal; CI'da kuruludur).
  * CSS metin uzerinden dogrulanan kisim her zaman calisir.
"""

import functools
import http.server
import re
import threading
from pathlib import Path

import pytest

CSS_PATH = (
    Path(__file__).resolve().parent.parent / "frontend" / "static" / "css" / "style.css"
)

# outline:none yazan ve odak gostergesi KAYBOLAN bilesenler.
# `.search-box input` ve `.tags-input input` haric: onlarin :focus
# kuralinda zaten 3px box-shadow var, kendi gostergelerini tasiyor.
OUTLINE_COKANLAR = [
    ".cmdk-input",
    ".cmd-palette-input",
    ".chat-input-area input",
    ".comment-form textarea",
]


@pytest.fixture(scope="module")
def css_text():
    return CSS_PATH.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def page(probe_html):
    """Stil dosyasini yerel HTTP uzerinden yukleyen Chromium sayfasi.

    file:// ile yuklemek cssRules okumayi SecurityError ile engelliyor;
    bu yuzden gercek bir HTTP sunucusu kuruluyor.
    """
    pw = pytest.importorskip("playwright.sync_api")

    static_root = CSS_PATH.parent.parent
    handler = functools.partial(_QuietHandler, directory=str(static_root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    pw_st = pw.sync_playwright().start()
    browser = pw_st.chromium.launch()
    # Viewport 768px: mobil kirilim noktasi. Varsayilan 1280px olsaydi
    # mobil kurallar hic uygulanmaz ve test yanlis gecerdi.
    pg = browser.new_page(viewport={"width": 768, "height": 900})
    pg.goto(f"http://127.0.0.1:{port}/_css_probe.html")
    pg.wait_for_timeout(500)
    yield pg
    browser.close()
    pw_st.stop()
    server.shutdown()


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def probe_html():
    """Dort bileseni iceren prob sayfasini yazar."""
    html = (
        "<!doctype html><html><head>"
        '<link rel="stylesheet" href="/css/style.css"></head><body>'
        '<input class="cmdk-input" id="a">'
        '<input class="cmd-palette-input" id="pl">'
        '<div class="chat-input-area"><input id="ch"></div>'
        '<textarea class="comment-form textarea" id="c"></textarea>'
        '<div class="stat-grid" id="g">'
        '<div class="stat-card">1</div><div class="stat-card">2</div>'
        '<div class="stat-card">3</div><div class="stat-card">4</div>'
        "</div></body></html>"
    )
    target = CSS_PATH.parent.parent / "_css_probe.html"
    target.write_text(html, encoding="utf-8")
    yield target
    target.unlink(missing_ok=True)


# ══════════════════════════════════════════════════════════════
# 1) .stat-grid kaynak sirasi regresyonu (tarayicida olculdu)
# ══════════════════════════════════════════════════════════════


def test_stat_grid_mobilde_tek_kolon(page):
    """768px altinda .stat-grid TEK kolon olmali (9.75 oncesi: 3 kolon)."""
    sonuc = page.evaluate("""() => {
            const g = document.getElementById('g');
            const cs = getComputedStyle(g);
            const satirlar = [...g.children].map(c => Math.round(c.getBoundingClientRect().top));
            return {kolon: cs.gridTemplateColumns, satir: new Set(satirlar).size};
        }""")
    # 4 kart tek satirda ise -> grid-template-columns tek deger (tek kolon)
    assert (
        sonuc["satir"] == 4
    ), f"768px'te kartlar {sonuc['satir']} satira bolundu: {sonuc['kolon']}"
    assert " " not in sonuc["kolon"].strip(), f"tek kolon degil: {sonuc['kolon']}"


def test_stat_grid_mobil_kurali_dosyanin_sonunda(page, css_text):
    """Mobil kural, `.stat-grid` auto-fit kuralindan SONRA gelmeli.

    Kaynak sirasi onemli: ayni ozgulukta iki kural varsa son kural kazanir.
    9.75'te mobil kural once, auto-fit sonra geliyordu -> 768px'te
    mobilde tek kolon olmasi gereken yerde 3 kolon cikiyordu.
    """
    auto_fit = css_text.rfind(
        ".stat-grid{display:grid;grid-template-columns:repeat(auto-fit"
    )
    mobil = css_text.rfind(
        "@media(max-width:768px){.stat-grid{grid-template-columns:1fr}}"
    )
    assert auto_fit > 0, ".stat-grid auto-fit kurali bulunamadi"
    assert mobil > 0, "mobil tek-kolon kurali bulunamadi"
    assert mobil > auto_fit, (
        "mobil tek-kolon kurali, .stat-grid auto-fit kuralindan ONCE "
        "geliyor; 9.75'teki regresyon geri donmus olur"
    )


# ══════════════════════════════════════════════════════════════
# 2) Odak gorunurlugu (WCAG 2.4.7) regresyonu
# ══════════════════════════════════════════════════════════════


@pytest.mark.parametrize("el_id", ["a", "pl", "ch", "c"])
def test_girdi_bilesenlerinde_odak_halkasi_var(page, el_id):
    """Odakta outline-style 'none' OLMAMALI (9.75 oncesi: none idi)."""
    stil = page.evaluate(
        """(id) => {
            const el = document.getElementById(id);
            el.focus();
            const cs = getComputedStyle(el);
            return {os: cs.outlineStyle, ow: cs.outlineWidth,
                    focus: el.matches(':focus')};
        }""",
        el_id,
    )
    assert stil["focus"], f"#{el_id} odaklanmadi"
    assert stil["os"] != "none", (
        f"#{el_id} odakta gosterge yok (outline-style:none) — "
        "base kuraldaki outline:none kazaniyor"
    )


@pytest.mark.parametrize("secici", OUTLINE_COKANLAR)
def test_outline_none_bilesenin_focus_kurali_outline_veriyor(css_text, secici):
    """`outline:none` yazan bilesenin `:focus` kurali outline vermeli.

    Ayni secici birden fazla `:focus` kuralina sahip olabilir; hepsi
    kontrol edilir ve EN SONDAKI (kaynak sirasiyla kazanan) eslesme
    outline vermek zorunda.
    """
    govdeler = re.findall(re.escape(secici) + r":focus[^{]*\{([^}]*)\}", css_text)
    assert govdeler, f"{secici}:focus kurali hic yok"
    son = govdeler[-1]  # kaynak sirasiyla kazanan kural
    assert "outline" in son, (
        f"{secici}:focus kurali outline vermiyor -> odak gostergesi kaybolur. "
        f"Son eslesme: {{{son.strip()[:80]}}} (toplam {len(govdeler)} kural)"
    )


def test_minify_bakini_yorumlari_sayiyor(css_text):
    """Yorumlarda {} olmamali; minify bakinin kurali yorumlari da sayar.

    9.75'te bir yorumda `@media(...){...}` yazmak minify'yi BOZDU
    (scripts/minify_css.py -> 'suslu parantez dengesi bozuldu').
    """
    yorumlar = re.findall(r"/\*.*?\*/", css_text, re.S)
    bozuk = [y for y in yorumlar if "{" in y or "}" in y]
    assert not bozuk, "yorumlarinda suslu parantez var, minify guard'i patlar: " + str(
        [" ".join(y.split())[:60] for y in bozuk[:2]]
    )


# ══════════════════════════════════════════════════════════════
# 3) TANIMSIZ CSS DEGISKENI (9.76)
# ══════════════════════════════════════════════════════════════

# `var(--x)` tanimsizsa tarayici o OZELLIGI TUMDEN UYGULAMAZ
# (inherit olur). Yani renk/kenarlik sessizce KAYBOLUR.
TANIMSIZ_KULLANILAN = ["--ink-200", "--red"]


@pytest.mark.parametrize("degisken", TANIMSIZ_KULLANILAN)
def test_degisken_style_css_te_tanimli(degisken, css_text):
    """Template'lerde kullanilan degisken style.css'te tanimli OLMALI."""
    assert re.search(
        re.escape(degisken) + r"\s*:", css_text
    ), f"{degisken} kullaniliyor ama style.css'te tanimsiz -> gorsel ozellik uygulanmiyor"


@pytest.mark.parametrize("degisken", TANIMSIZ_KULLANILAN)
def test_degisken_temde_gercekten_kullaniliyor(degisken):
    """Bu tanimlar template'lerde GERCEKTEN kullaniliyor olmali.

    Kullanilmiyorsa tanim eklemek gereksiz; test bunu ispat eder.
    """
    import glob

    kullanim = 0
    for f in glob.glob(str(CSS_PATH.parent.parent.parent / "templates" / "*.html")):
        html = Path(f).read_text(encoding="utf-8", errors="replace")
        kullanim += len(re.findall(re.escape(f"var({degisken})"), html))
    assert kullanim > 0, f"{degisken} hicbir template'te kullanilmiyor; tanim gereksiz"


def test_root_blogu_bozulmamis(css_text):
    """:root blogu yorum icinde kalmamali (9.76'da boyle bozduk).

    Noktali virgul yanlislikla silinince `/* ... */` yorumu
    :root'un ICINDE kaliyor ve yuzlerce degisken tanimsiz kaliyordu.
    """
    i = css_text.find(":root{")
    assert i >= 0, ":root bulunamadi"
    son = css_text.find("}", i)
    blok = css_text[i : son + 1]
    assert "/*" not in blok, ":root blogunun icinde yorum var; tanimlar kaybolur"
    # butun degiskenler gercekten tanimli mi
    tanimlanan = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", blok))
    assert len(tanimlanan) > 100, f":root beklenmedik sekilde kucuk ({len(tanimlanan)})"


def test_tum_template_degiskenleri_tanimli(css_text):
    """Guvenlik agi: template'lerdeki HICBIR var(--x) tanimsiz olmamali."""
    import glob

    templates = CSS_PATH.parent.parent.parent / "templates"
    tanimli = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", css_text))
    eksikler = {}
    for f in sorted(glob.glob(str(templates / "*.html"))):
        html = Path(f).read_text(encoding="utf-8", errors="replace")
        for v in set(re.findall(r"var\(\s*(--[a-zA-Z0-9-]+)", html)):
            if v not in tanimli:
                eksikler.setdefault(v, []).append(Path(f).name)
    assert (
        not eksikler
    ), "template'lerde kullanilan ama style.css'te TANIMSIZ degiskenler: " + "; ".join(
        f"{k} ({len(v)} dosya)" for k, v in sorted(eksikler.items())
    )
