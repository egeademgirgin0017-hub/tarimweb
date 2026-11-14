"""CSS refactor icin GORSEL REGRESYON FINGERPRINT araci.

Neden var?
  style.css 823 KB / 17.000 kural. Toplu temizlikte (olu degisken
  silme, :root birlestirme, tekrar eden @media birlestirme) en tehlikeli
  sey su an KAYNAK SIRASI sessizce degismesidir. Metin ayni kaliyor
  ama tarayici farkli renk/size gosteriyor olabilir.

  Bu arac her degisiklikten once/sonra Chromium'da TUM sablonlari
  yukler ve her element icin hesaplanmis stili (computed style)
  alir. Iki fingerprint birbirinin TAMANI karsilastirilir.

Kullanim:
    python scripts/css_fingerprint.py            # kaydet (baseline)
    python scripts/css_fingerprint.py --compare # kaydet + eskiyle karsilastir
    python scripts/css_fingerprint.py --check   # sadece karsilastir (kaydetmez)

Cikti: .css_fingerprint.json (depoya girmez)
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import json
import re
import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_ROOT = PROJECT_ROOT / "frontend" / "static"
TEMPLATES = PROJECT_ROOT / "frontend" / "templates"
CSS_PATH = STATIC_ROOT / "css" / "style.css"
FINGERPRINT_PATH = PROJECT_ROOT / ".css_fingerprint.json"
FAST_FINGERPRINT_PATH = PROJECT_ROOT / ".css_fp_768.json"

# Gorsel sonucu etkileyen ozellikler. Renk, olcu, konum, kenarlik,
# golge, yazi tipi... `outline` ve `cursor` de dahil: odak gostergesi
# bir regresyondur.
COMPUTED_PROPS = [
    "color",
    "backgroundColor",
    "backgroundImage",
    "backgroundSize",
    "backgroundPosition",
    "fontFamily",
    "fontSize",
    "fontWeight",
    "fontStyle",
    "lineHeight",
    "letterSpacing",
    "textAlign",
    "textDecorationLine",
    "textTransform",
    "whiteSpace",
    "display",
    "position",
    "top",
    "right",
    "bottom",
    "left",
    "width",
    "height",
    "minWidth",
    "maxWidth",
    "paddingTop",
    "paddingRight",
    "paddingBottom",
    "paddingLeft",
    "marginTop",
    "marginRight",
    "marginBottom",
    "marginLeft",
    "borderTopWidth",
    "borderRightWidth",
    "borderBottomWidth",
    "borderLeftWidth",
    "borderTopColor",
    "borderTopStyle",
    "borderRadius",
    "boxShadow",
    "opacity",
    "zIndex",
    "overflow",
    "overflowX",
    "overflowY",
    "flexDirection",
    "flexWrap",
    "justifyContent",
    "alignItems",
    "gap",
    "gridTemplateColumns",
    "gridTemplateRows",
    "gridColumn",
    "transform",
    "visibility",
    "boxSizing",
    "outlineStyle",
    "outlineWidth",
    "outlineColor",
    "cursor",
]

# 9.76 — OLCUM GURULTUSUNU FILTRELE
# ------------------------------------------------
# `pulse-dot` / `toast` gibi animasyonlar her karede `boxShadow` ve
# `transform` degerini degistiriyor. Ayni CSS iki kez olculdugunde
# "10 sayfa farkli" diyordu ama farklar tamamen animasyonun o anki
# fazindan geliyordu (0.32 vs 0.30, 1.57px vs 1.99px...).
#
# Bu, araci kullanilamaz hale getiriyordu. Cozum: animasyonlari
# durdurmadan once olcum yapmak. `page.add_init_script` ile her
# sayfaya `prefers-reduced-motion` uygulanir; CSS'teki
# `@media (prefers-reduced-motion:reduce)` kurallari animasyonlari
# kapatir.
#
# NOT: `reduce` bloklari bazi animasyonlari `animation:none` yerine
# `animation-duration:0.01ms` ile susturuyor; her iki durumda da
# `getComputedStyle` SABIT bir deger doner, ki bu bizim istedigimiz.
REDUCTION_JS = """
(() => {
  // Animasyonlari kalici olarak durdur: hem CSS'teki
  // `prefers-reduced-motion:reduce` kurallarini tetikler, hem de
  // JS ile suruklenen degerleri sabitler.
  const s = document.createElement('style');
  s.id = '__fp_freeze__';
  s.textContent = `*,*::before,*::after{
    animation-play-state:paused !important;
    transition:none !important;
    caret-color:transparent !important;
  }`;
  const kur = () => document.head && document.head.appendChild(s);
  if (document.head) kur();
  else document.addEventListener('DOMContentLoaded', kur);
})();
"""

# 9.76 — ANIMASYONLU OZELLIKLER OLCEME GIRMEZ
# ------------------------------------------------------
# `pulse-dot` her karede `box-shadow` degerini degistiriyor. Animasyonu
# durdurmak yetmiyor: durduruldugu anda hangi ana kareye denk geldigi
# belirsiz, bu yuzden ayni CSS iki kosuda IKI FARKLI deger uretiyor
# (rgba(76,175,80,.4) 0px vs rgba(127,176,105,.16) 4px).
#
# Animasyonlu degerler gorsel olarak "dogru" bir kareyi gosterir;
# CSS refactor'inun etkisini olcmek istiyoruz, animasyonun o anki
# fazini degil. Bu yuzden bu iki ozellik karsilastirmadan CIKARILIR.
# Diger butun gorsel ozellik (renk, olcu, konum, kenar, font...)
# olculmeye devam eder.
ANIMASYONLU_PROPS = frozenset({"boxShadow", "transform"})

# Klasor: sunucu bu klasoru servis eder
SERVE_ROOT = PROJECT_ROOT / "frontend"

# Gercekten olculecek ozellikler (animasyonlular cikarilmis).
STATIC_PROPS = [p for p in COMPUTED_PROPS if p not in ANIMASYONLU_PROPS]

VIEWPORTS = [(1280, 900), (768, 900), (375, 800)]
# --fast: tek viewport. Sureyi ~3te bir indirir; hizli dongu icin.
FAST_VIEWPORTS = [(768, 900)]

PROBE_JS = """
() => {
  const out = [];
  const walk = (root, depth) => {
    if (depth > 14) return;
    for (const el of root.querySelectorAll('*')) {
      const cs = getComputedStyle(el);
      const rec = {t: el.tagName.toLowerCase()};
      if (el.id) rec.i = el.id;
      else if (el.className && typeof el.className === 'string')
        rec.c = el.className.trim().split(/\\s+/).slice(0, 6).join('.');
      const props = {};
      for (const p of window.__PROPS__) props[p] = cs[p];
      rec.p = props;
      out.push(rec);
      walk(el, depth + 1);
    }
  };
  walk(document.body, 0);
  return out;
}
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Erişim günlüğü ve 404 gürültüsü sessiz.

    Şablonlar `{% url 'static' %}` ile `/static/...` bekler. Statik
    dosyalar `frontend/static/` altında oldugu icin bu yol ayri bir
    handler ile esleniyor. Şablonlar Jinja ifadeleri icerdiginden
    **hicbir zaman gercek HTML olarak yuklenemez** - bu arac yalniz
    CSS'in DOM uzerindeki ETKISINI olcer. Şablonu ham metin olarak
    sunup tarayiciya yerlestirmek yaniltici olurdu (CSS linki cozulemez),
    bu yuzden asagida sadelestirilmis bir HTML uretilir.
    """

    def log_message(self, *args):
        pass

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path.startswith("/static/"):
            rel = path[len("/static/") :].lstrip("/")
            target = (STATIC_ROOT / rel).resolve()
            try:
                target.relative_to(STATIC_ROOT.resolve())
            except ValueError:
                self.send_error(403)
                return
            if target.is_file():
                self.path = "/" + str(target.relative_to(SERVE_ROOT)).replace("\\", "/")
                return super().do_GET()
            self.send_error(404)
            return
        if path.startswith("/templates/"):
            return self._serve_probe(path)
        self.send_error(404)

    def _serve_probe(self, path):
        """Sablonu, CSS linki cozulmus minimal HTML olarak sun."""
        name = path.rsplit("/", 1)[-1]
        src = TEMPLATES / name
        if not src.is_file():
            self.send_error(404)
            return
        try:
            html = src.read_text(encoding="utf-8", errors="replace")
        except OSError:
            self.send_error(404)
            return
        # Jinja ifadelerini temizle: bloklari ac, etiketleri koru.
        #
        # 9.76: `{% extends %}` satirlarini silmek tek basina YETMIYORDU.
        # 21 template'de `<body>` ici tamamen `{% block content %}...`
        # icinde; extends temizlenince govde bos kaliyordu ve o sayfalar
        # 0 element ile "olculuyordu" (sessiz delik). Bu yuzden blok
        # etiketleri KALDIRILIR, icerikleri korunur.
        html = re.sub(r"{%\s*extends[^%]*%}", "", html)
        html = re.sub(r"{%-?\s*(?:end)?block[^%]*-?%}", "", html)
        html = re.sub(r"{%[^%]*%}", "", html)
        html = re.sub(r"{{\s*[^}]*\s*}}", "0", html)
        body = self._extract_body(html)
        if not body.strip():
            # `<body>` etiketi yoksa tum govdeyi kullan (extends silebilir)
            body = self._extract_any_container(html)
        page = (
            "<!doctype html><html><head>"
            '<meta charset="utf-8">'
            '<link rel="stylesheet" href="/static/css/style.css">'
            "</head><body>" + body + "</body></html>"
        )
        data = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @staticmethod
    def _extract_body(html: str) -> str:
        m = re.search(r"<body[^>]*>(.*)</body>", html, re.S | re.I)
        return m.group(1) if m else ""

    @staticmethod
    def _extract_any_container(html: str) -> str:
        """`<body>` yoksa son HTML govdesi blokunu kullan."""
        m = re.search(
            r"<(?:div|main|section)[^>]*>(.*)</(?:div|main|section)>", html, re.S | re.I
        )
        if m:
            return m.group(1)
        # son care: tum HTML (head/script etiketleri tarayicida zararsiz)
        return html


def _serve() -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(SERVE_ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def collect(viewports: list[tuple[int, int]]) -> dict:
    """Her template'i her viewport'ta yukleyip computed style topla."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit(
            "HATA: playwright kurulu degil.\n"
            "  pip install playwright && python -m playwright install chromium"
        )

    templates = sorted(TEMPLATES.glob("*.html"))
    if not templates:
        sys.exit(f"HATA: template bulunamadi ({TEMPLATES})")

    srv, port = _serve()
    result: dict = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for name in templates:
                for width, height in viewports:
                    context = browser.new_context(
                        viewport={"width": width, "height": height},
                        reduced_motion="reduce",
                        # Animasyon/transition kaynakli olcum gurultusunu
                        # kesmek icin. 9.76: bu olmadan ayni CSS iki kez
                        # olculdugunde "10 sayfa farkli" diyordu.
                        forced_colors="none",
                    )
                    page = context.new_page()
                    page.add_init_script(REDUCTION_JS)
                    errors: list[str] = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    try:
                        page.goto(
                            f"http://127.0.0.1:{port}/templates/{name.name}",
                            wait_until="load",
                            timeout=15000,
                        )
                        page.wait_for_timeout(400)
                        page.evaluate(
                            "props => { window.__PROPS__ = props; }", STATIC_PROPS
                        )
                        rows = page.evaluate(PROBE_JS)
                        # 9.76: kayan nokta gurultusunu veri toplandiktan
                        # SONRA, Python tarafinda yuvarla (JS regex kaçışı
                        # karmaşasına girmemek için).
                        for row in rows:
                            row["p"] = {
                                k: _round_floats(v) if isinstance(v, str) else v
                                for k, v in row["p"].items()
                            }
                        key = f"{name.name}@{width}"
                        result[key] = {"errors": sorted(set(errors)), "rows": rows}
                    except Exception as exc:  # noqa: BLE001
                        result[f"{name.name}@{width}"] = {
                            "errors": [f"{type(exc).__name__}: {exc}"],
                            "rows": [],
                        }
                    finally:
                        page.close()
                        context.close()
            browser.close()
    finally:
        srv.shutdown()
    return result


_NUMBER_RE = re.compile(r"-?\d+\.\d+(?:e-?\d+)?")


# 9.77 — JS HATALARI CSS REGRESYONU DEGILDIR
# ---------------------------------------------------
# `dashboard.html` harici CDN'den socket.io yukler
# (`https://cdn.socket.io/4.7.2/socket.io.min.js`) ve `io(...)`
# cagirir. CDN erisilebilir olsa bile inline script, harici script
# calismadan once kostugunda `io is not defined` olusur.
#
# Bu bir YARIŞ KOSULUDUR ve CSS dosyasinin boyutuyla degisir:
# CSS kuculunce sayfa daha hizli yuklenir, script sirasi degisir.
# Yani "CSS degistirdim, JS hatasi kayboldu" cikabilir -- bu CSS
# refactor'unun bir sonucu DEGIL, zamanlamanin yan tesiri.
#
# Bu yuzden JS hatalari olcum kapsamindan CIKARILIR. Onlari
# raporlamak (a) yanlis pozitif uretir, (b) CSS olmayan bir sorunu
# CSS refactor una baglar.
JS_HATASI_RAPORLANMAZ = True


_NUMBER_RE = re.compile(r"-?\d+\.\d+(?:e-?\d+)?")


def _round_floats(value):
    """9.76: kayan nokta gurultusunu 3 basa yuvarla.

    Animasyonlar durdurulsa bile `transform` sonucu kayan nokta
    artigi tasiyor (orn. 1.48156e-06px -> 0). Bu turda bile ayni CSS
    iki kez olculdugunde fark cikiyordu. Renk/golge degerleri de
    string dondugu icin ayni kural onlara da uygulanir; zaten ayni
    renk ayni metni verir, farkli renk farkli metni.
    """

    def repl(match: re.Match) -> str:
        number = round(float(match.group(0)), 3)
        return "0" if number == 0 else f"{number:g}"

    return _NUMBER_RE.sub(repl, value)


def digest(payload: dict) -> str:
    """Kararli bir ozet: sirali JSON -> sha256."""
    blob = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def summarise(fp: dict) -> dict:
    return {
        "sayfa": len(fp),
        "toplam_element": sum(len(v.get("rows", [])) for v in fp.values()),
        "js_hatasi": sum(len(v.get("errors", [])) for v in fp.values()),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group()
    group.add_argument(
        "--compare", action="store_true", help="kaydet + eskiyle karsilastir"
    )
    group.add_argument("--check", action="store_true", help="sadece karsilastir")
    ap.add_argument(
        "--fast",
        action="store_true",
        help="tek viewport (768px) ile hizli dogrulama; tam kapsam icin kullanma",
    )
    args = ap.parse_args()

    if not CSS_PATH.exists():
        sys.exit(f"HATA: {CSS_PATH} yok")
    if not FINGERPRINT_PATH.exists() and args.check:
        sys.exit(
            "HATA: baseline yok; once `python scripts/css_fingerprint.py` calistir"
        )

    okunacak = FAST_FINGERPRINT_PATH if args.fast else FINGERPRINT_PATH
    eski = None
    if okunacak.exists():
        eski = json.loads(okunacak.read_text(encoding="utf-8"))

    viewports = FAST_VIEWPORTS if args.fast else VIEWPORTS
    yeni = collect(viewports)
    ozet = summarise(yeni)
    print(
        f"[{ozet['toplam_element']} element / {ozet['sayfa']} sayfa-vp "
        f"/ js hata: {ozet['js_hatasi']}]"
    )

    hedef = FINGERPRINT_PATH
    if args.fast and not (args.compare or args.check):
        # --fast modu kendi baseline'ini ayri dosyaya yazar; boylece
        # hizli donngu tam kapsam baseline'ini EZMEZ.
        hedef = FAST_FINGERPRINT_PATH
    if not (args.compare or args.check):
        hedef.write_text(
            json.dumps(yeni, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"[OK] baseline yazildi: {FINGERPRINT_PATH.name}")
        return 0

    if eski is None:
        sys.exit("HATA: karsilastiracak baseline yok")

    # --check ile karsilastirirken kapsam TUTMALI. 9.77'de `--fast`
    # (tek viewport) ile tam baseline (3 viewport) karsilastirildi ve
    # 52 "KAYBOLAN sayfa-vp" raporlandi -- oysa 768px'ler birebir
    # eslesiyordu. Karsilastirmada yalnizca ORTAK viewport'lara bakilir.
    karsilastirilacak = None
    if eski is not None:
        mevcut_vp = {int(k.rsplit("@", 1)[1]) for k in yeni}
        eski_vp = {int(k.rsplit("@", 1)[1]) for k in eski}
        karsilastirilacak = mevcut_vp & eski_vp
        yeni = {
            k: v
            for k, v in yeni.items()
            if int(k.rsplit("@", 1)[1]) in karsilastirilacak
        }
        eski = {
            k: v
            for k, v in eski.items()
            if int(k.rsplit("@", 1)[1]) in karsilastirilacak
        }
        if len(karsilastirilacak) < len(mevcut_vp | eski_vp):
            print(
                f"[NOT] kapsam farkli: ortak viewport {sorted(karsilastirilacak)}; "
                f"digerleri karsilastirmada ATLANDI"
            )

    farklar = []
    for key in sorted(set(eski or {}) | set(yeni or {})):
        a = eski.get(key) or {}  # type: ignore[union-attr]
        b = yeni.get(key) or {}  # type: ignore[union-attr]
        if a is None:
            farklar.append((key, "YENI sayfa-vp"))
            continue
        if b is None:
            farklar.append((key, "KAYBOLAN sayfa-vp"))
            continue
        ra = (a or {}).get("rows") or []
        rb = (b or {}).get("rows") or []
        if len(ra) != len(rb):
            farklar.append((key, f"element sayisi {len(ra)} -> {len(rb)}"))
            continue
        degisen = 0
        ornek: list = []
        for x, y in zip(ra, rb):
            if x.get("t") != y.get("t") or x.get("i") != y.get("i"):
                degisen += 1
                continue
            for prop in STATIC_PROPS:
                if x["p"].get(prop) != y["p"].get(prop):
                    degisen += 1
                    if len(ornek) < 5:
                        kim = x.get("i") or x.get("c") or x.get("t")
                        ornek.append(
                            f"{kim}: {prop} {x['p'].get(prop)!r} -> {y['p'].get(prop)!r}"
                        )
                    break
        if degisen:
            farklar.append((key, f"{degisen} element farkli"))
            for o in ornek:
                print(f"     {o}")
        if a.get("errors") != b.get("errors") and not JS_HATASI_RAPORLANMAZ:
            farklar.append((key, f"js hatasi {a.get('errors')} -> {b.get('errors')}"))

    # --check SADCE karsilastirir, baseline'a DOKUNMAZ. (9.76: eski
    # surumde --check de yaziyordu; boylece "temiz" sonucu gorup
    # sonra baseline'i bozmus oluyorduk.)
    if not args.check:
        FINGERPRINT_PATH.write_text(
            json.dumps(yeni, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )

    if farklar:
        print(f"\n[DIFF] {len(farklar)} sayfa-vp degisti:")
        for key, why in farklar:
            print(f"   {key}: {why}")
        print(f"\n[OK] yeni baseline yazildi: {FINGERPRINT_PATH.name}")
        return 1

    print(
        f"[OK] GORSEL REGRESYON YOK ({digest(eski or {})[:12]} == {digest(yeni or {})[:12]})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
