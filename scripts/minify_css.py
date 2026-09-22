"""Statik CSS dosyalarini minify eder.

Kullanim:
    python scripts/minify_css.py            # frontend/static/css/*.css -> *.min.css uretir
    python scripts/minify_css.py --check    # CI: min.css dosyalari kaynak ile senkron mu? (yazmaz)

Kaynak dosyalari (style.css) depoda tutulur; uretilen style.min.css commit edilir
ve template'ler + service worker onu referans eder.
"""

from __future__ import annotations

import argparse
import gzip
from pathlib import Path

import rcssmin

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSS_DIR = PROJECT_ROOT / "frontend" / "static" / "css"


def minified_css(css: str) -> str:
    """CSS metnini minify et; sonucun blok dengesini korudugunu dogrula."""
    out = str(rcssmin.cssmin(css, keep_bang_comments=False))
    if css.count("{") != out.count("{") or css.count("}") != out.count("}"):
        raise SystemExit("HATA: minify sonrasi suslu parantez dengesi bozuldu.")
    return out


def gz_path_for(dest: Path) -> Path:
    """Bir min.css dosyasinin pre-compressed (.gz) kardesinin yolunu dondurur."""
    return dest.with_name(dest.name + ".gz")


def render(source: Path) -> tuple[str, bytes]:
    """Kaynagi minify eder ve (minified metin, gzip baytlari) dondurur.

    Diske HICBIR SEY yazmaz; bu sayede --check modu salt-okunur kalir.
    """
    css = source.read_text(encoding="utf-8")
    out = minified_css(css)
    # nginx 'gzip_static on' ile bu dosyayi anlik sikistirma maliyeti olmadan sunar.
    return out, gzip.compress(out.encode("utf-8"), compresslevel=9, mtime=0)


def write_pair(source: Path, dest: Path) -> tuple[int, int]:
    """min.css + .gz uretir ve diske yazar; (kaynak bayt, cikti bayt) dondurur."""
    out, gz = render(source)
    dest.write_text(out, encoding="utf-8")
    gz_path = gz_path_for(dest)
    # Windows: mevcut .gz dosyasi uzerine truncate yazma bazi durumlarda
    # OSError(22) ile reddedilir; sil + yeniden olustur her platformda calisir.
    gz_path.unlink(missing_ok=True)
    gz_path.write_bytes(gz)
    return len(source.read_bytes()), len(out.encode("utf-8"))


def collect_targets() -> list[tuple[Path, Path]]:
    targets = []
    for css_file in sorted(CSS_DIR.glob("*.css")):
        if css_file.name.endswith(".min.css"):
            continue
        targets.append((css_file, css_file.with_name(css_file.stem + ".min.css")))
    if not targets:
        raise SystemExit(f"HATA: {CSS_DIR} altinda minify edilecek .css bulunamadi.")
    return targets


def run(write: bool) -> int:
    failures = 0
    for source, dest in collect_targets():
        if write:
            src_bytes, out_bytes = write_pair(source, dest)
        else:
            src_bytes = len(source.read_bytes())
            # --check modu: diske YAZMADAN taze cikti ile karsilastir.
            fresh, fresh_gz = render(source)
            out_bytes = len(fresh.encode("utf-8"))
            if not dest.exists():
                print(
                    f"[BULUNAMADI] {dest.name} uretilmemis; 'python scripts/minify_css.py' calistirin."
                )
                failures += 1
                continue
            if dest.read_text(encoding="utf-8") != fresh:
                print(
                    f"[BAYAT] {dest.name} kaynak ile senkron degil; 'python scripts/minify_css.py' calistirin."
                )
                failures += 1
                continue
            gz_path = gz_path_for(dest)
            if not gz_path.exists():
                print(
                    f"[BULUNAMADI] {gz_path.name} uretilmemis; 'python scripts/minify_css.py' calistirin."
                )
                failures += 1
                continue
            # gzip Python surumune gore byte farki gosterebilir (zlib varyasyonu);
            # bu yuzden .gz'yi byte-kiyaslamak yerine SEMANTIK kontrol yapiyoruz:
            # .gz'yi dekompreslersek guncel minified CSS'ye esit olmali (surtumden bagimsiz).
            try:
                decompressed = gzip.decompress(gz_path.read_bytes())
            except Exception:
                decompressed = b""
            if decompressed != fresh.encode("utf-8"):
                print(
                    f"[BAYAT] {gz_path.name} kaynak ile senkron degil; 'python scripts/minify_css.py' calistirin."
                )
                failures += 1
                continue
        ratio = 100 * (1 - out_bytes / src_bytes) if src_bytes else 0
        print(
            f"[OK] {source.name}: {src_bytes:,} -> {out_bytes:,} bayt ({ratio:.1f}% kucuk)"
        )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="min.css dosyalarini yeniden uretmeden guncelliklerini dogrula (CI modu)",
    )
    args = parser.parse_args()

    failures = run(write=not args.check)
    if failures:
        print(f"\n{failures} hata — yukaridaki dosyalari duzeltin.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
