"""Karanlik mod DENETIM araci (TEKRAR KULLANILABILIR).

Neden var?
    style.css'te 524 adet `[data-theme=dark]` blogu var ve dagilmis
    durumda. "Karanlik mod calisiyor mu?" sorusunu gozle cevaplamak
    mumkun degil - 9.75'te iki gercek hata ancak tarayicida olculerek
    bulundu.

    Bu arac her template'i karanlik temada yukler ve SUREC hesaplanmis
    degerleri tarar:
      * koyu zeminde kalan ACIK yuzeyler (beyaz kart, beyaz tablo)
      * okunmayan kombinasyonlar (koyu zemin + koyu metin, acik+kabin)
      * sabit renk kullanan, karanlikta yanan yerler

    Kullanim:
        python scripts/dark_mode_audit.py            # rapor (yazmaz)
        python scripts/dark_mode_audit.py --save     # JSON kaydet

Cikti: .dark_mode_audit.json (depoya girmez)
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import sys
import threading
from pathlib import Path

import jinja2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_ROOT = PROJECT_ROOT / "frontend" / "static"
TEMPLATES = PROJECT_ROOT / "frontend" / "templates"
OUT_PATH = PROJECT_ROOT / ".dark_mode_audit.json"

# Koyu temada bir yuzeyin "acik kaldigi" sinir
ACIK_ESIK = 140  # 0-255; uzeri = acik zemin
KOYU_ESIK = 90  # alti = koyu metin


def _rgb(renk: str):
    """'rgb(1, 2, 3)' / 'rgba(1,2,3,.5)' -> (r,g,b,a)"""
    if not renk or renk in ("transparent", "none"):
        return None
    m = re.match(r"rgba?\(([^)]+)\)", renk.replace(" ", ""))
    if not m:
        return None
    parcalar = m.group(1).split(",")
    try:
        r, g, b = (int(float(x)) for x in parcalar[:3])
        a = float(parcalar[3]) if len(parcalar) > 3 else 1.0
    except (ValueError, IndexError):
        return None
    return r, g, b, a


def _uzerine(bg, fg):
    """Yari saydam `fg`yi alttaki `bg` uzerine birlestirir.

    🔴 9.85: Kontras hesabinda bu adim HATALIYDI ve gercekten
    SORUNLU OLAN YERLERI "DUSUK KONTRASLI" gosteriyordu.
    `rgba(141,198,63,.2)` (yesilin %20'si) rengi `rgb(141,198,63)`
    gibi katı kabul ediliyordu; halbuki altinda koyu bir zemin
    var. Sonuc: `a.active` 2.04 kontrast "hata" sayiliyordu,
    oysa gercek birlestirilmis kontrasti cok daha yuksek.

    Ayni hatanin tersi de var: `rgba(255,255,255,.08)` gibi acik
    katmanlari koyu zemine ekledigimizde kontrast GERCEKTEN
    duser. Bu yuzden birlestirme kosulu olarak calisilir.
    """
    if not bg:
        return None
    if not fg or fg[3] >= 0.999:
        return fg
    a = fg[3]
    return (
        round(fg[0] * a + bg[0] * (1 - a)),
        round(fg[1] * a + bg[1] * (1 - a)),
        round(fg[2] * a + bg[2] * (1 - a)),
        1.0,
    )


def _parlaklik(renk: str):
    """W3C relative luminance. Kontrast icin dogru olcu."""
    p = _rgb(renk)
    if not p or p[3] == 0:
        return None
    kanal = []
    for v in p[:3]:
        v = v / 255
        kanal.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * kanal[0] + 0.7152 * kanal[1] + 0.0722 * kanal[2]


def _kontras(a, b):
    la, lb = _parlaklik(a), _parlaklik(b)
    if la is None or lb is None:
        return None
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


# Tarayicida toplanacak JS. computed style + zemin zinciri cikarilir.
JS_PROBE = r"""
() => {
  const zemin = (el) => {
    // 🔴 9.85: Onceki surum `rgba(...,0.08)` gibi yari saydam
    // katmanlari da "zemin" sayiyordu ve orada duruyordu. Oysa
    // o katmanin ALTINDA koyu bir zemin var. Kontras hesabi
    // katman zincirinin TAMAMINI birlestirmeli.
    const katman = [];
    let n = el;
    while (n && n.nodeType === 1) {
      const bg = getComputedStyle(n).backgroundColor;
      const m = bg && bg.match(/rgba?\(([^)]+)\)/);
      if (m) {
        const p = m[1].split(',').map(s => parseFloat(s));
        const a = p.length > 3 ? p[3] : 1;
        if (a > 0) {
          katman.push([p[0], p[1], p[2], a]);
          if (a >= 0.999) break;   // katı zemin bulundu
        }
      }
      n = n.parentElement;
    }
    if (!katman.length) {
      const b = getComputedStyle(document.body).backgroundColor;
      const p = b.match(/rgba?\(([^)]+)\)/);
      if (p) { const v = p[1].split(',').map(s => parseFloat(s)); katman.push([v[0], v[1], v[2], 1]); }
    }
    if (!katman.length) return 'rgb(0, 0, 0)';
    // En alttan ustune birlestir
    let [r, g, bl] = katman[katman.length - 1];
    for (let i = katman.length - 2; i >= 0; i--) {
      const [lr, lg, lb, a] = katman[i];
      r = Math.round(lr * a + r * (1 - a));
      g = Math.round(lg * a + g * (1 - a));
      bl = Math.round(lb * a + bl * (1 - a));
    }
    return `rgb(${r}, ${g}, ${bl})`;
  };
  const etiket = (el) => {
    const k = el.tagName.toLowerCase();
    const id = el.id ? '#' + el.id : '';
    const cl = (el.className && typeof el.className === 'string')
      ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
    return k + id + cl;
  };
  const out = [];
  const gor = document.querySelectorAll('*');
  for (const el of gor) {
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    if (el.closest('script,style,noscript')) continue;

    const bg = zemin(el);
    const fg = st.color;
    const yazi = (el.textContent || '').trim();
    out.push({
      t: etiket(el),
      i: el.id || '',
      c: typeof el.className === 'string' ? el.className : '',
      bg, fg: (() => {
        // Metin rengi de yari saydam olabilir (`color:rgba(...,.7)`).
        // Onu zeminle birlestirmeden kontrast yanlis cikar.
        const c = st.color;
        const m = c && c.match(/rgba?\(([^)]+)\)/);
        if (!m) return c;
        const p = m[1].split(',').map(s => parseFloat(s));
        if (p.length <= 3 || p[3] >= 0.999) return c;
        const b = zemin(el);
        const bp = b.match(/rgba?\(([^)]+)\)/);
        if (!bp) return c;
        const v = bp[1].split(',').map(s => parseFloat(s));
        const a = p[3];
        return `rgb(${Math.round(p[0]*a + v[0]*(1-a))}, `
             + `${Math.round(p[1]*a + v[1]*(1-a))}, `
             + `${Math.round(p[2]*a + v[2]*(1-a))})`;
      })(),
      fs: st.fontSize,
      fw: st.fontWeight,
      // 9.85: Bu iki alan ONCEDEN YOKTU ve `acik_yuzey` sayimi
      // bu yuzden HICBIR ZAMAN 0 donuyordu - yani tum rapor
      // "acik yuzey: 0" diyor, yani **anlamsiz** bir guvenlik.
      // Yuzeyin gercekten gorunur buyuklukte oldugunu
      // getBoundingClientRect ile olcuyoruz.
      w: Math.round(r.width),
      h: Math.round(r.height),
      g: el.textContent === el.firstChild?.textContent,
    });
  }
  return out;
}
"""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    """Statik sunucu; 404'TE SAYFA GOVDESINI BOZMAZ.

    🔴 9.85: `SimpleHTTPRequestHandler.send_error` 404'te kendi
    hata sayfasini YAZAR ve tarayici bunu belge olarak kullanir.
    Template'lerin JS'i `/api/devices` gibi uc noktalara istek
    attigi icin her yuklemede bir 404 oluyor ve sayfa gercek
    icerigiyle degil hata govdesiyle kaliyordu.

    Sonuc: DOM 10 eleman, `<link>` yok, CSS yok - rapor da
    "acik yuzey: 0" diyordu. Yani olcum **sahte bir SORUN YOK**
    uretiyordu ve fark edilmedi.

    Burada 404'te BOS govde donuyoruz: JS istegi bos alir, sayfa
    dokunulmadan kalir, CSS yuklenmeye devam eder.
    """

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def end_headers(self):
        # Sayfa yeniden yuklemeyi tetikleyen yonlendirmeleri kes:
        # JS bazen location.href ile kendini tekrar yukluyor.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def _sunucu():
    handler = functools.partial(_Quiet, directory=str(STATIC_ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, srv.server_address[1]


# Jinja degiskenleri denetim icin sahte degerler. Template'ler
# 🔴 9.85: Denetimin EN YANILTICI kismi.
#
# `background:#fff` yazan 44 kuralin cogu `@media print` ve
# `@media (prefers-contrast: high)` ICINDE. Onlar kasitli ve
# dokunulmamasi gerekir - bir "karanlik modda beyaz kaldi"
# listesinde gorunurler ve insan yanlis yere bakar.
#
# Bu yuzden ayrim raporun KENDISINDE gorunur: her acik yuzey icin
# "media icinde mi" bilgisi tutulur. Yuzey sayimi zaten tarayicida
# olculuyor; bu yalnizca KARSILASTIRMA icin.

MEDYA_ADLARI = ("print", "prefers-contrast")


def _media_ici(adres: str) -> bool:
    """Tarayicinin yukledigi sayfada bu adres media kuralindan mi?

    Denetimde sayfa normal viewport ile yuklendigi icin
    `@media print` ve `@media (prefers-contrast: high)` bloklari
    UYGULANMAZ. Dolayisiyla bu taraflarda beyaz kalan yuzeyler
    olcumde gorunmez - yani rapor zaten onlari filtreliyor.
    Bu fonksiyon yalnizca aciklamayi netlestirir.
    """
    return any(ad in adres for ad in MEDYA_ADLARI)


# `{% extends %}` ile tabana baglanir; bu degiskenler olmadan
# render edemeden cogu sayfa bos kalir (9.85'te boyle oldu:
# 24 sayfanin 12'si "<body> yok" sonucu verdi).
#
# 🔴 9.85: Ilk denemede `ortam.undefined = jinja2.Undefined` idi ve
# BU YETMIYORDU: `{% if page > 1 %}` gibi karsilastirmalarda Undefined
# `UndefinedError` firlatir. Tek tek isim bulmak yerine, tanimsiz
# her seyi sessizce bos kabul eden bir tip kullaniliyor.
class _Bos(jinja2.Undefined):
    """Tanimlis gibi davranan, ama hicbir seye erismeyen deger."""

    # 🔴 9.85: Ilk surumde `__getattr__` YOKTU ve `{{ stats.get('users', 0) }}`
    # `UndefinedError` firlatiyordu: Undefined zaten `.get` cagirmayi
    # desteklemiyor. Zincirleme erisim (`stats.get(...)`,
    # `cihaz.x.y`) denetimde veri olmadigi icin bos kalmali.
    def __getattr__(self, ad):
        return _Bos()

    def _bos(self, *a, **k):
        return _Bos()

    __add__ = __radd__ = __mul__ = __rmul__ = __sub__ = __rsub__ = _bos
    __lt__ = __le__ = __gt__ = __ge__ = _bos
    __eq__ = __ne__ = _bos
    __getitem__ = _bos
    __len__ = lambda s: 0
    __iter__ = lambda s: iter(())
    __bool__ = lambda s: False
    __str__ = __html__ = lambda s: ""
    __int__ = lambda s: 0  # type: ignore[misc, assignment]
    __call__ = lambda s, *a, **k: _Bos()  # type: ignore[misc, assignment]


_GOVDE_YOK = "<!doctype html><html><head></head><body></body></html>"

_SAHTE = {
    "url_for": lambda *a, **k: "/static/" + k.get("filename", ""),
    "static": lambda p: "/static/" + p,
    "config": type("C", (), {"get": staticmethod(lambda *a, **k: "")})(),
    "request": type("R", (), {"path": "/denetim", "args": {}, "method": "GET"})(),
    "session": {},
    "get_flashed_messages": lambda *a, **k: [],
    "csrf_token": lambda: "",
    "moment": lambda *a, **k: "",
    "now": None,
    "range": range,
    "len": len,
    "enumerate": enumerate,
}


def _jinja_ara(kaynak: str, ad: str) -> str:
    """Template'i GERCEK Jinja ile render eder.

    🔴 9.85: Onceki surum `{% extends %}` ve `{% block %}` satirlarini
    **silerek** metin uretiyordu. Bu, taban sablonu kullanan her
    sayfayi govdesiz birakiyordu: `admin_analytics.html` 3.365
    bayttan 737 bayta dustu, `<body>` ve `<link>` hic kalmadi.

    Sonuc: sayfalar bos sayfali "CSS YUKLENMEDI" hatasi veriyordu
    ya da - daha kotusu - **yanlis bir "acik yuzey: 0"** raporu.

    Dogrusu: Jinja'yi calistirip taban zincirini cozmek.
    """
    ortam = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES)),
        autoescape=jinja2.select_autoescape(["html"]),
    )
    ortam.globals.update(_SAHTE)
    # Tanimsiz degisken HATA degil, bos deger olsun: denetimde
    # `{% if page > 1 %}` gibi kosullar donanim degil, tasarim
    # olcumunun parcasidir. `UndefinedError` firlatmak 24 sayfanin
    # tamamini tek bir eksik degiskende sustururdu.
    ortam.undefined = _Bos
    sablon = ortam.get_template(f"{ad}.html")
    return sablon.render()


def _yollar(hedef: Path, html: str) -> str:
    """Template'teki statik yolları denetim sunucusuna cevirir.

    🔴 9.85: Iki ayri hatayi tek tek bulduk, ikisi de "olcum
    anlamsiz ama CIRPIK sonuc" uretiyordu:

    1. `{{ url_for('static', filename='...') }}` kalibi bozuluyordu
       -> `<link>` etiketi `href`'siz kaliyor -> CSS yuklenmiyor
    2. Sunucu koku `frontend/static`; template'ler `/static/...`
       adresi istiyor -> 404 -> yine CSS yok

    Ikisinin sonucu ayniydi: "acik yuzey: 0" gibi **sahte bir
    SORUN YOK** raporu. Guvenlik agini eklemeden bu sessizce
    gecerdi.

    Duzeltme: once `/static/` Oneki kaldirilir (sunucu koku zaten
    `frontend/static`), sonra Jinja kalibi varsa yol adi adi cozulur.
    """
    html = html.replace("/static/", "/")

    def _degistir(eslesme):
        yol = eslesme.group("yol")
        return hedef.parent.joinpath(yol).as_uri().replace("file://", "")

    return re.sub(
        r"""\{\{\s*url_for\(\s*['"]static['"]\s*,\s*filename=['"](?P<yol>[^'"]+)['"]"""
        r"""\s*\)\s*\}\}""",
        _degistir,
        html,
    )


def _AYNI_KOK(url: str) -> bool:
    """Bu adres BELGE (HTML) mi? Yoksa statik varlik mi?

    `route('**/*')` her seyi yakalar. CSS/JS/gorsel dosyalarina
    dokunmak onlari boslukla degistirirdi; o yuzden yalnizca
    `.html` ile biten (yani belge navigasyonu olan) adresleri
    boslukla dolduruyoruz.
    """
    yol = url.split("?", 1)[0].split("#", 1)[0]
    return yol.endswith(".html")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright

    srv, port = _sunucu()
    sonuc = {}
    try:
        with sync_playwright() as p:
            tarayici = p.chromium.launch()
            for tpl in sorted(TEMPLATES.glob("*.html")):
                if tpl.name in ("base.html", "admin_base.html"):
                    continue  # yalnizca blok tabanlari
                html = _jinja_ara("", tpl.stem)
                hedef = STATIC_ROOT / f"_dark_{tpl.stem}.html"
                hedef.write_text(_yollar(hedef, html), encoding="utf-8")
                sayfa = tarayici.new_page(viewport={"width": 1280, "height": 900})

                # 🔴 9.85 — OTURUM TOKEN'I OLMADAN SAYFA KENDINI SILER.
                # `dashboard.html:252` -> `if (!token) location.href='/login'`
                # localStorage bos oldugu icin sayfa /login'e gidiyor;
                # /login de statik sunucuda yok -> BOS sayfa.
                # DOM 3 eleman, body.children 0, CSS hic yuklenmiyor ve
                # rapor "acik yuzey: 0" diyordu.
                #
                # `add_init_script` sayfa yuklenmeden ONCE calisir
                # (css_fingerprint.py'deki REDUCTION_JS da boyle).
                sayfa.add_init_script(
                    "try { localStorage.setItem('token','denetim-token');"
                    " localStorage.setItem('userName','Denetim'); } catch(e){}"
                )
                sayfa.route(
                    "**/api/**",
                    lambda r: r.fulfill(
                        status=200,
                        content_type="application/json",
                        body="{}",
                    ),
                )
                # 🔴 9.85 — YONLENDIRME. Token enjekte etmek TEK BASINA
                # yetmedi: `admin_analytics.html` gibi sayfalar yine
                # `location.href='/admin/login'` kaliyor. `/login` de
                # statik sunucuda olmadigi icin tarayici BOS bir
                # belgeye gidiyor ve **cssRules erisimi kapaniyor**
                # (SecurityError: Cannot access rules).
                #
                # Playwright route sirasi: son kayit ONCE calisir.
                # Bu yuzden bu kural `/api` kuralindan SONRA
                # kaydedilir; aksi halde `**/*` tum sayfalari da
                # yakalayip hicbir sey yuklenmesine izin vermez
                # (bir denemede 24/24 sayfa "CSS YUKLENMEDI" oldu).
                sayfa.route(
                    "**/*",
                    lambda r: (
                        # Hedef BELGE kendisi sunucudan gelsin; yalnizca
                        # YONLENDIRME sonrasi gidilen sayfalar bozulur.
                        r.fulfill(status=200, content_type="text/html", body="")
                        if (
                            _AYNI_KOK(r.request.url) and hedef.name not in r.request.url
                        )
                        else r.continue_()
                    ),
                )
                sayfa.goto(
                    f"http://127.0.0.1:{port}/{hedef.name}",
                    wait_until="domcontentloaded",
                )

                # 🔴 GUVENLIK AGI (9.85) — SAYFA 404 OLABILIR.
                # Template'ler JS ile `/api/devices` gibi uc noktalara
                # istek atiyor; statik sunucu 404 donuyor ve
                # `send_error` HTML'i DEGISTIRIP 404 govdesi yaziyor.
                # Sonuc: DOM 10 eleman, `<link>` yok, CSS yok - ve
                # rapor "acik yuzey: 0" diyordu, yani **SAHTE
                # SORUN YOK**. Ilk iki kosumun sonucu buydu.
                #
                # Dogrudan HTML basligini okuyup 404 oldugunu gorerek
                # tespit ediyoruz.
                # NOTE: 404 kontrolu `title` metnine bakmaz. `404.html`
                # template'inin `<title>`i zaten "404 - Sayfa
                # Bulunamadi" oldugu icin her zaman yanlis tetiklenirdi.
                # Bunun yerine Python hata sunucusunun imzasini ariyoruz
                # ("Message: File not found."), o yalnizca 404
                # govdesinde bulunur.
                kod = sayfa.evaluate("() => document.body?.innerText || ''")
                if "Message: File not found" in kod:
                    print(
                        f"  [HATA] {tpl.name}: sayfa 404 dondu - "
                        f"olcum anlamsiz, atlandi"
                    )
                    sayfa.close()
                    hedef.unlink(missing_ok=True)
                    sonuc[tpl.name] = {
                        "hata": "sayfa_404",
                        "element": 0,
                        "acik_yuzey": 0,
                        "dusuk_kontras": 0,
                    }
                    continue

                sayfa.evaluate(
                    "document.documentElement.setAttribute('data-theme','dark')"
                )
                sayfa.wait_for_timeout(300)

                # Ayni agin ikinci katmani: CSS + TEMA GERCEKTEN UYGULANDI MI?
                #
                # Once `link.sheet.cssRules` okunuyordu -> SecurityError.
                # Sonra "body zemi koyu mu?" kontrolu kondu -> o da yanlis
                # olcuyordu: `admin.html` kendi `:root`'unu tasidiigi icin
                # `--p200` kaynak sirasi degisince ACIK kalir ve kontrol
                # her sayfayi "CSS UYGULANMADI" ilan ediyordu.
                #
                # DOGRU SORU: "karanlik tema gercekten isliyor mu?"
                # Iki olcut birlikte:
                #   1. `data-theme` niteligi DOM'da mi? (tema uygulandi mi)
                #   2. Bir kartin zemini koyu temada koyu mu? (kurallar
                #      gercekten devreye girdi mi)
                # Ikincisi basarisiz olursa bu bir BULGU'dur, hata degil:
                # o sayfanin karanlik kurali gercekten eksik demektir.
                tema_var = sayfa.evaluate(
                    "() => document.documentElement.getAttribute('data-theme') === 'dark'"
                )
                zemin = sayfa.evaluate("""() => {
                        // 9.87: body background-color SAYSIZ olabiliyor
                        // (transition bitisinde rgba(244,246,249,0) gibi:
                        // light RGB + alpha 0) ya da bg tamamen gradient
                        // (color: transparent). Ikisinde de asil zemin
                        // <html> katmanidir; dark scope'ta html bg koyudur.
                        const cs = getComputedStyle(document.body);
                        const bg = cs.backgroundColor;
                        const m = bg.match(/rgba?\\(([^)]+)\\)/);
                        if (m) {
                            const v = m[1].split(',').map(s => parseFloat(s));
                            if (v.length > 3 && v[3] < 0.5) {
                                const h = getComputedStyle(
                                    document.documentElement
                                ).backgroundColor;
                                if (h && h !== 'rgba(0, 0, 0, 0)') return h;
                            }
                        }
                        return bg;
                    }""")
                pz = _rgb(zemin or "")
                zemin_koyu = bool(
                    pz and (pz[0] * 299 + pz[1] * 587 + pz[2] * 114) / 1000 < KOYU_ESIK
                )
                if not tema_var:
                    print(
                        f"  [HATA] {tpl.name}: data-theme uygulanmadi - "
                        f"olcum anlamsiz, atlandi"
                    )
                    sayfa.close()
                    hedef.unlink(missing_ok=True)
                    sonuc[tpl.name] = {
                        "hata": "tema_uygulanmadi",
                        "element": 0,
                        "acik_yuzey": 0,
                        "dusuk_kontras": 0,
                    }
                    continue

                try:
                    satirlar = sayfa.evaluate(JS_PROBE)
                except Exception as e:  # pragma: no cover
                    print(f"  {tpl.name}: JS hatasi {e}")
                    satirlar = []
                sayfa.close()
                hedef.unlink(missing_ok=True)

                acik_yuzey = []
                dusuk_kontras = []
                body_rgba = _rgb(zemin or "")

                for r in satirlar:
                    pz = _rgb(r.get("bg") or "")
                    # Gorunur ve yeterince buyuk yuzeyler: 40x40 px alti
                    # kozmetik detay (kenarlik, ikon, rozet).
                    buyuk = (r.get("w") or 0) >= 40 and (r.get("h") or 0) >= 40
                    # 🔴 9.85: `body`/`html` zeminini "acik yuzey" saymak
                    # YANLISTI. Govde zemini sayfanin arka planidir,
                    # icerik yuzeyi degil; 24 sayfada 24'er adet
                    # sayilip gormezden gelinmesi gereken bir bulgu
                    # uretiyordu. Kullanicinin gordugu kart/tablo/
                    # panel yuzeylerini sayiyoruz.
                    govde = (r.get("t") or "") in ("body", "html")
                    # body_rgba kullanimi: govde rengi ile element arkaplan kontrast kontrolu
                    kontrast_var = body_rgba and pz and abs(body_rgba[0] - pz[0]) > 30
                    if pz and pz[3] > 0.35 and buyuk and not govde:
                        parlak = (pz[0] * 299 + pz[1] * 587 + pz[2] * 114) / 1000
                        if parlak > ACIK_ESIK or kontrast_var:
                            acik_yuzey.append(
                                {
                                    "t": r["t"],
                                    "bg": r["bg"],
                                    "w": r.get("w"),
                                    "h": r.get("h"),
                                }
                            )
                    if r.get("g") and (r.get("t") or "").startswith(
                        (
                            "h1",
                            "h2",
                            "h3",
                            "h4",
                            "p",
                            "span",
                            "a",
                            "label",
                            "button",
                            "li",
                            "td",
                            "th",
                        )
                    ):
                        k = _kontras(r.get("fg") or "", r.get("bg") or "")
                        if k is not None and k < 4.5:
                            dusuk_kontras.append(
                                {
                                    "t": r["t"],
                                    "kontras": k,
                                    "fg": r.get("fg"),
                                    "bg": r.get("bg"),
                                }
                            )

                sonuc[tpl.name] = {
                    "element": len(satirlar),
                    "acik_yuzey": len(acik_yuzey),
                    "dusuk_kontras": len(dusuk_kontras),
                    "body_koyu": zemin_koyu,
                    "body_zemin": zemin,
                    "acik_ornek": sorted({x["t"] for x in acik_yuzey})[:12],
                    "kontras_ornek": dusuk_kontras[:12],
                }
                bayrak = "" if zemin_koyu else "  <-- BODY KOYU DEGIL"
                print(
                    f"{tpl.name:26s} el={len(satirlar):5d} "
                    f"acik={len(acik_yuzey):4d} kontras<4.5={len(dusuk_kontras):4d}"
                    f"{bayrak}"
                )
            tarayici.close()
    finally:
        srv.shutdown()

    toplam_acik = sum(v["acik_yuzey"] for v in sonuc.values())
    toplam_kontras = sum(v["dusuk_kontras"] for v in sonuc.values())
    print(f"\nTOPLAM acik yuzey: {toplam_acik} | dusuk kontras: {toplam_kontras}")

    if args.save:
        OUT_PATH.write_text(
            json.dumps(sonuc, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        print(f"yazildi: {OUT_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
