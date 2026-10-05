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


def _prob_temizle(target):
    """Prob dosyasini sil; yoksa sessizce gec.

    Fixture'dan AYRI bir fonksiyon olmasi tesaduf degil: 9.84'te
    dogrudan `unlink` idi ve hicbir test bunu denetlemiyordu - satir
    silinse bile tum testler yesil kaliyordu. Ayri fonksiyon sayesinde
    `test_prob_temizligi_kalinti_birmaz` bunu dogrulayabiliyor.
    """
    try:
        target.unlink(missing_ok=True)
    except OSError:
        # Dosya kilitliyse sessizce gec: testin asil amaci CSS
        # dogrulamak, prob temizligi onu BOZMAMALI.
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
    try:
        yield target
    finally:
        # 9.84: dogrudan `unlink` yerine `finally`. Test iptal
        # edilirse (pytest-timeout, Ctrl+C) `yield` sonrasi kod
        # CALISMAZ ve prob dosyasi depoda kalir; gorulen: mutasyon
        # kosusunda pytest-timeout sonrasi untracked dosya belirdi.
        _prob_temizle(target)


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

# ══════════════════════════════════════════════════════════════
# 3b) DEGISKEN KULLANIM HARITASI (9.81)
# ══════════════════════════════════════════════════════════════
# Neden ayri fonksiyon? `test_degisken_temde_gercekten_kullaniliyor`
# ve `test_tum_template_degiskenleri_tanimli` **ayni soruyu iki farkli
# yerden** soruyordu ve ikisinin kapsami farkliydi:
#
#   * template testi  -> sadece `templates/*.html`
#   * tanimsiz testi  -> sadece `templates/*.html`
#
# Oysa 5 template'te `var(--x)` **inline <script> icinde** geciyor
# (cihazlar, dashboard, ekim-plani, login, register). JS'te uretilen
# bir degisken bu testleri GECER, kodu kiralirdi.
#
# Burada tek bir tarayici kuruluyor: HTML + inline script + JS dosyalari
# birlikte taranir. Kural tek yerde yasar; testler ayni haritaya bakar.

_PROJE_KOK = Path(__file__).resolve().parent.parent
_VAR_KULLANIM = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)")
_SCRIPT_BLOCK = re.compile(r"<script[^>]*>(.*?)</script>", re.S | re.I)
_SET_PROPERTY = re.compile(r"""setProperty\(\s*['"](--[A-Za-z0-9_-]+)""")


def _js_dosyalari():
    """Uretim JS'i. `js/dist/` kopyalarini atla: kaynak degil, kopya.

    Atlanmazsa `dist/app.js` icindeki degisken hem sayilir hem de
    kaynakta olmadigi icin tanimsiz gibi gorunur.
    """
    static = _PROJE_KOK / "frontend" / "static"
    return [p for p in sorted(static.rglob("*.js")) if "dist" not in p.parts]


def _tum_kullanim_noktalari():
    """(degisken, kaynak_etiketi) ikilileri: var(--x) ve setProperty('--x').

    Kaynak etiketi kuralin KENDISINI belgeler: "bu degisken JS'ten mi,
    inline script'ten mi, yoksa HTML'den mi geldi?"
    """
    noktalar = []
    templates = _PROJE_KOK / "frontend" / "templates"
    for f in sorted(templates.glob("*.html")):
        html = f.read_text(encoding="utf-8", errors="replace")
        for v in _VAR_KULLANIM.findall(html):
            noktalar.append((v, f.name))
        # Inline <script> icinde uretilen degiskenler. `var(--x)` HTML
        # taramasinda zaten sayiliyor; buradaki deger `setProperty` olanlar.
        # JS ile ayni yol: uretilen degisken de tanimli olmak ZORUNDA.
        for blok in _SCRIPT_BLOCK.findall(html):
            for v in _SET_PROPERTY.findall(blok):
                noktalar.append((v, f"{f.name} <script>"))
    for js in _js_dosyalari():
        metin = js.read_text(encoding="utf-8", errors="replace")
        for v in _VAR_KULLANIM.findall(metin):
            noktalar.append((v, js.name))
        for v in _SET_PROPERTY.findall(metin):
            noktalar.append((v, js.name))
    return noktalar


def _kullanim_haritasi():
    """{degisken: (toplam, [dosya...])}"""
    harita = {}
    for v, kaynak in _tum_kullanim_noktalari():
        toplam, dosyalar = harita.setdefault(v, (0, []))
        harita[v] = (toplam + 1, dosyalar + [kaynak])
    return harita


_DEGISKEN_KULLANIMI = _kullanim_haritasi()


@pytest.mark.parametrize("degisken", TANIMSIZ_KULLANILAN)
def test_degisken_style_css_te_tanimli(degisken, css_text):
    """Template'lerde kullanilan degisken style.css'te tanimli OLMALI."""
    assert re.search(
        re.escape(degisken) + r"\s*:", css_text
    ), f"{degisken} kullaniliyor ama style.css'te tanimsiz -> gorsel ozellik uygulanmiyor"


@pytest.mark.parametrize("degisken", TANIMSIZ_KULLANILAN)
def test_degisken_temde_gercekten_kullaniliyor(degisken):
    """Bu tanimlar GERCEKTEN kullaniliyor olmali.

    Kullanilmiyorsa tanim eklemek gereksiz; test bunu ispat eder.

    9.81: kapsam `templates/*.html` ile sinirliydi; inline `<script>`
    ve `static/**/*.js` kaciyordu. JS'te uretilen bir degisken testi
    gecer, kod kirlirdi. Artik `_DEGISKEN_KULLANIMI` tum kaynaklari
    tarar.
    """
    toplam, _ = _DEGISKEN_KULLANIMI.get(degisken, (0, []))
    assert (
        toplam > 0
    ), f"{degisken} hicbir kaynakta kullanilmiyor (html + inline script + js); tanim gereksiz"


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


def test_tum_kaynaklarda_degiskenler_tanimli(css_text):
    """Guvenlik agi: hicbir kaynaktaki var(--x) tanimsiz olmali.

    9.81: kapsam `templates/*.html` ile sinirliydi; JS icinde uretilen
    bir degisken testi gecer, kod sessizce kirilirdi. Artik inline
    `<script>` ve uretim JS dosyalari da taraniyor.
    """
    tanimli = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", css_text))
    eksikler = {}
    for v, dosyalar in _DEGISKEN_KULLANIMI.items():
        if v not in tanimli:
            eksikler[v] = dosyalar
    assert (
        not eksikler
    ), "kullanilan ama style.css'te TANIMSIZ degiskenler: " + "; ".join(
        f"{k} ({len(v)} yer: {', '.join(sorted(set(v))[:3])})"
        for k, v in sorted(eksikler.items())
    )


def test_degisken_haritasi_js_kapsamini_gercekten_okuyor(monkeypatch):
    """Tarayici JS dosyalarini GERCEKTEN okuyor mu?

    9.81'de yazdigim ilk deneme "haritada `.js` kaynagi gorunmeli"
    diyordu ve KIRMIZI oldu: bugun uretim JS'inde `var(--x)` /
    `setProperty('--x')` **yok**. Yani o test kural degil, bugunku
    olcumu denetliyordu - yarin bir JS `var(--x)` ekledigimde
    kapsam dogrulanmadan yesile donerdi.

    Dogru soru su: "JS'i tarayan kol gercekten dosyalari okuyor mu?"
    Bunu gecici bir dosya enjekte ederek CANLI kanitliyorum.
    """
    gecici = _PROJE_KOK / "frontend" / "static" / "_kanit_testi.js"
    gecici.write_text(
        "el.style.setProperty('--kanit-js-123', '1');"
        "el.style.cssText = 'color: var(--kanit-js-123)';",
        encoding="utf-8",
    )
    try:
        harita = _kullanim_haritasi()
        kaynaklar = {k for _, dosyalar in harita.values() for k in dosyalar}
        assert any("_kanit_testi.js" in k for k in kaynaklar), (
            "JS taramasi dosyayi okumadi; var(--x) ve setProperty('--x') "
            "JS icinde yakalanmiyor"
        )
    finally:
        gecici.unlink(missing_ok=True)

    # Kanit dosyasi silindikten sonra harita yeniden kurulmali ve
    # gecici degisken ORTANMALI: yoksa test kendi pisligini birakirdi.
    temiz = _kullanim_haritasi()
    assert not any(
        "kanit" in v for v in temiz
    ), "kanit dosyasi kalinti birakmadi; test iz birakmiyor"


def test_degisken_haritasi_inline_script_yolunu_da_okuyor():
    """Ayni kanit, bu kez INLINE <script> icin.

    Yukaridaki test JS dosyasini kanitladi; bu, `templates/*.html`
    icindeki `<script>` bloklarinin da tarandigini gosterir. Iki yol
    ayri koptuysa (JS kapali, inline kapali) harita sessizce yarim
    kalir ve "her kaynak taraniyor" iddiasi yalan olur.
    """
    gecici = _PROJE_KOK / "frontend" / "templates" / "_kanit_inline.html"
    gecici.write_text(
        "<script>el.style.setProperty('--kanit-inline-9', '1');</script>",
        encoding="utf-8",
    )
    try:
        harita = _kullanim_haritasi()
        assert "--kanit-inline-9" in harita, (
            "inline <script> taramasi calismiyor; setProperty('--x') "
            "template icinde yakalanmiyor"
        )
        toplam, dosyalar = harita["--kanit-inline-9"]
        assert any(
            "<script>" in d for d in dosyalar
        ), f"inline kaynak etiketi isaretsiz geldi: {dosyalar}"
    finally:
        gecici.unlink(missing_ok=True)

    assert (
        "--kanit-inline-9" not in _kullanim_haritasi()
    ), "kanit template'i kalinti birakmadi; test iz birakmiyor"


# ══════════════════════════════════════════════════════════════
# 4) OLU SINIF ENVANTERI (9.83)
# ══════════════════════════════════════════════════════════════
# Neden var?
#
# Tarayida 567 sinif tanimli; 426 tanesi template/JS'te HICBIR yerde
# gecmiyor (accordion, alert, avatar, anim-* ...). Bunlar buyuk bir
# bilesen kutuphanesi ve muhtemelen BILINCCI olarak hazirlanmis.
# **Silmedim** - bilesen kutuphanesi silinmez.
#
# Ama dokumanin 9.76 tuzagi burada da gecerli: kaynakta gorunmeyen
# sey SILINEMEZ. `is-hidden` tam ornegi - CSS'te var, template'te
# yok, JS calisma aninda uretiliyor.
#
# Bu bolum bir karar degil, bir KURAL. Amaci: ileride biri olu sinif
# silmek isteyip gorsel dogrulama yaparsa, elinde hazir kanit olsun.
# Kural koda gomuldugu icin sonraki tur ayni tuzagi yasamaz.

_SINIF_SECICI = re.compile(r"\.(-?[A-Za-z_][\w-]*)(?=[\s,:>+~.#\[])")


def _TUM_KAYNAKLAR():
    """Taranacak kaynak dosyalar: template'ler + uretim JS."""
    templates = _PROJE_KOK / "frontend" / "templates"
    return sorted(templates.glob("*.html")) + _js_dosyalari()


def _css_siniflari(css_text):
    """Secici konumundaki siniflar. Yorumlar once atilir.

    Ondalik degerler (`margin:.35s`) sinif SANILMASIN: 9.83'te ilk
    olcum 4.755 sinif dedi, gercek sayi 567. Yanlissa liste de yanliss
    olur - o yuzden once sayimin makul oldugu sabitleniyor.
    """
    return set(_SINIF_SECICI.findall(re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)))


def _kaynakta_gecen_mi(sinif):
    """Sinif herhangi bir kaynakta gecer mi? (tam kelime siniri)

    `is-hidden` gibi durum siniflari JS'te uretilir: kaynakta
    gorunmezler ama SILINEMEZLER.
    """
    desen = re.compile(r"\b" + re.escape(sinif) + r"\b")
    return any(
        desen.search(yol.read_text(encoding="utf-8", errors="replace"))
        for yol in _TUM_KAYNAKLAR()
    )


def _olu_siniflar(css_text):
    return sorted(s for s in _css_siniflari(css_text) if not _kaynakta_gecen_mi(s))


def test_sinif_sayaci_bozulmamis(css_text):
    r"""Sinif sayaci gercekten sinif sayiyor mu?

    9.83'te ilk olcum 4.755 sinif dedi; gercek sayi 567. Sebep:
    `margin:.35s` gibi ondaliklar da `.(\w+)` kalipla eslesiyordu.

    Aralik genis birakildi: proje buyuyunce kirilmaz, ama ondalik
    kacagi geri donerse (bir ondalik binlerce sinif sayabilir)
    hemen yakalanir.
    """
    toplam = len(_css_siniflari(css_text))
    assert (
        100 < toplam < 2000
    ), f"CSS sinif sayisi makul degil ({toplam}); eslesme regex'i bozulmus olabilir"


def test_olu_sinif_listesi_olculebiliyor(css_text):
    """Olu sinif listesi uretilebiliyor ve karar icin hazir.

    Burada KARSILASTIRMA yok: su an bir sey silmek istenmiyor. Oyunun
    amaci, liste uretilebilsin ki ileride silme karari verildiginde
    kanit hazir olsun.
    """
    olu = _olu_siniflar(css_text)
    assert olu, "hic olu sinif bulunamadi; tarama bozulmus olabilir"
    tanimli = _css_siniflari(css_text)
    bozuk = [s for s in olu if s not in tanimli]
    assert not bozuk, f"olu listede CSS'te olmayan kayit var: {bozuk[:5]}"


# ══════════════════════════════════════════════════════════════
# 5) PROB KALINTISI (9.84)
# ══════════════════════════════════════════════════════════════
# Bulgu: `probe_html` fixture'i dosyayi `yield` SONRASINDA siliyordu.
# Test iptal edilirse (pytest-timeout, Ctrl+C) o satir calismaz ve
# `frontend/static/_css_probe.html` depoda kalir. 9.84'te goruldu:
# mutasyon kosusu timeout'landiktan sonra `git status` untracked
# dosya gosterdi.
#
# Yan etki ciddi: kalinti "kendi degisikligim" sanilir ve commit'e
# yanlislikla girer. Dokuman 9.40 ve 9.63'te ayni hata iki kez
# yasandi.
#
# Ikinci katman: once fixture'da `unlink` satiri vardi ve HICBIR test
# bunu denetlemiyordu - satir silinse testler yesil kaliyordu.
# Simdi temizlik ayri fonksiyonda ve asagidaki test onu dogrular.


def test_prob_temizligi_kalinti_birmaz():
    """_prob_temizle yazilmis dosyayi siler, yoksa sessizce gecer."""
    gecici = CSS_PATH.parent.parent / "_prob_testi.html"
    try:
        gecici.write_text("<html></html>", encoding="utf-8")
        assert gecici.exists(), "gecici dosya yazilamadi"
        _prob_temizle(gecici)
        assert not gecici.exists(), "_prob_temizle dosyayi silmedi"
        # Ikinci cagri (dosya yok) PATLATMAMALI: fixture ayni yolu
        # iki kez gezerse sessizce gecmesi gerekiyor.
        _prob_temizle(gecici)
    finally:
        gecici.unlink(missing_ok=True)


def test_prob_fixture_hata_durumunda_da_temizler():
    """Fixture iptal edilse bile prob dosyasi silinmeli (`finally`)."""
    target = CSS_PATH.parent.parent / "_css_probe.html"
    # Fixture'in govdesini, tuketmeden once dosyayi yazdirmak icin
    # gercekekten cagirip YIELD eden noktada durduruyoruz.
    gen = probe_html.__wrapped__()
    yol = next(gen)
    try:
        assert yol.exists(), "fixture yazmadi"
    finally:
        # Bu, pytest'in iptal davranisini taklit eder: tuketmeden
        # biraktigimizda `finally` (ve dolayisiyla temizlik) saga
        # kalmalidir.
        gen.close()
    assert not target.exists(), (
        "fixture tuketilmeden birakildiginda prob dosyasi kaldi; "
        "`finally` yerine dogrudan `yield` sonrasi unlink var"
    )
