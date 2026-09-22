"""scripts/minify_css.py — CSS minify hattinin testleri.

Kritik kurallar:
  * commit edilen style.min.css/.gz, style.css ile SENKRON olmali,
  * --check (CI) modu diske HICBIR SEY yazmamali (salt-okunur kalmali).

rcssmin yalnizca requirements-dev.txt'te oldugu icin modul, kutuphane yoksa
collection hatasi vermek yerine atlanir (dev/CI ortaminda kuruludur).
"""

import gzip
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "frontend" / "templates"

SAMPLE_CSS = """
/* yorum: minify sonrasi silinmeli */
.card {
    color: #ffffff;
    margin: 0px 0px 0px 0px;
}
@media (max-width: 600px) {
    .card { display: none; }
}
"""


@pytest.fixture()
def mcss():
    """scripts.minify_css modulu (rcssmin kurulu degilse test atlanir)."""
    pytest.importorskip("rcssmin")
    import scripts.minify_css as mod

    return mod


@pytest.fixture()
def css_dir(mcss, tmp_path, monkeypatch):
    """Gecici bir CSS dizinini modulun CSS_DIR'i gibi gosterir."""
    monkeypatch.setattr(mcss, "CSS_DIR", tmp_path)
    return tmp_path


def _write_sample(css_dir, text=SAMPLE_CSS):
    source = css_dir / "style.css"
    source.write_text(text, encoding="utf-8")
    return source, css_dir / "style.min.css"


class TestMinifiedCss:
    """minified_css() yardimcisi."""

    def test_comment_stripped_and_compacted(self, mcss):
        out = mcss.minified_css(SAMPLE_CSS)

        assert "/*" not in out
        assert "\n" not in out
        assert len(out) < len(SAMPLE_CSS)
        assert ".card" in out

    def test_brace_balance_preserved(self, mcss):
        out = mcss.minified_css(SAMPLE_CSS)

        assert out.count("{") == SAMPLE_CSS.count("{")
        assert out.count("}") == SAMPLE_CSS.count("}")

    def test_unbalanced_output_is_rejected(self, mcss, monkeypatch):
        """rcssmin blok dengesini bozarsa pipeline gurultulu sekilde durmali."""
        monkeypatch.setattr(mcss.rcssmin, "cssmin", lambda css, **kwargs: "{")

        with pytest.raises(SystemExit):
            mcss.minified_css(SAMPLE_CSS)


class TestCollectTargets:
    """collect_targets() -- hangi dosyalar minify edilir."""

    def test_skips_already_minified(self, mcss, css_dir):
        _write_sample(css_dir)
        (css_dir / "extra.css").write_text(".a{color:red}", encoding="utf-8")
        (css_dir / "extra.min.css").write_text(".a{color:red}", encoding="utf-8")

        names = [dest.name for _, dest in mcss.collect_targets()]

        assert names == ["extra.min.css", "style.min.css"]

    def test_raises_when_nothing_to_minify(self, mcss, css_dir):
        (css_dir / "style.min.css").write_text(".a{}", encoding="utf-8")

        with pytest.raises(SystemExit):
            mcss.collect_targets()


class TestWritePair:
    """write_pair() -- .min.css + .gz uretimi."""

    def test_creates_min_and_gz(self, mcss, css_dir):
        source, dest = _write_sample(css_dir)

        src_bytes, out_bytes = mcss.write_pair(source, dest)

        fresh, fresh_gz = mcss.render(source)
        assert dest.read_text(encoding="utf-8") == fresh
        assert mcss.gz_path_for(dest).read_bytes() == fresh_gz
        assert out_bytes < src_bytes

    def test_gz_decompresses_to_minified_css(self, mcss, css_dir):
        source, dest = _write_sample(css_dir)
        mcss.write_pair(source, dest)

        raw = gzip.decompress(mcss.gz_path_for(dest).read_bytes()).decode("utf-8")

        assert raw == dest.read_text(encoding="utf-8")

    def test_gz_is_byte_stable(self, mcss, css_dir):
        """mtime=0 sayesinde ayni girdi her zaman ayni .gz uretir."""
        source, _ = _write_sample(css_dir)

        assert mcss.render(source)[1] == mcss.render(source)[1]


class TestCheckMode:
    """--check modu: dogrulama yapar, diske YAZMAZ."""

    def test_check_does_not_write_files(self, mcss, css_dir):
        """Regresyon: --check eskiden dosyalari yeniden uretiyordu."""
        source, dest = _write_sample(css_dir)
        mcss.write_pair(source, dest)
        before_min = dest.read_bytes()
        before_gz = mcss.gz_path_for(dest).read_bytes()

        failures = mcss.run(write=False)

        assert failures == 0
        assert dest.read_bytes() == before_min
        assert mcss.gz_path_for(dest).read_bytes() == before_gz

    def test_check_does_not_create_missing_files(self, mcss, css_dir):
        _write_sample(css_dir)

        failures = mcss.run(write=False)

        assert failures == 1
        assert not (css_dir / "style.min.css").exists()
        assert not (css_dir / "style.min.css.gz").exists()

    def test_check_detects_stale_min_css(self, mcss, css_dir):
        source, dest = _write_sample(css_dir)
        mcss.write_pair(source, dest)
        dest.write_text(".eski{color:red}", encoding="utf-8")

        failures = mcss.run(write=False)

        assert failures == 1
        assert dest.read_text(encoding="utf-8") == ".eski{color:red}"

    def test_check_detects_stale_gz(self, mcss, css_dir):
        source, dest = _write_sample(css_dir)
        mcss.write_pair(source, dest)
        mcss.gz_path_for(dest).write_bytes(b"bozuk")

        failures = mcss.run(write=False)

        assert failures == 1

    def test_write_then_check_is_clean(self, mcss, css_dir):
        _write_sample(css_dir)

        assert mcss.run(write=True) == 0
        assert mcss.run(write=False) == 0


class TestCli:
    """main() — CLI giris noktasi (argparse + cikis kodu)."""

    def test_main_writes_files_by_default(self, mcss, css_dir, monkeypatch, capsys):
        _write_sample(css_dir)
        monkeypatch.setattr("sys.argv", ["minify_css.py"])

        assert mcss.main() == 0
        assert (css_dir / "style.min.css").exists()
        assert "[OK]" in capsys.readouterr().out

    def test_main_check_passes_when_fresh(self, mcss, css_dir, monkeypatch, capsys):
        _write_sample(css_dir)
        mcss.run(write=True)
        monkeypatch.setattr("sys.argv", ["minify_css.py", "--check"])

        assert mcss.main() == 0
        assert "[OK]" in capsys.readouterr().out

    def test_main_check_returns_one_when_stale(
        self, mcss, css_dir, monkeypatch, capsys
    ):
        _write_sample(css_dir)
        monkeypatch.setattr("sys.argv", ["minify_css.py", "--check"])

        assert mcss.main() == 1
        out = capsys.readouterr().out
        assert "hata" in out
        assert not (css_dir / "style.min.css").exists()


class TestCommittedAssets:
    """Depodaki gercek CSS hatti (CI'daki --check adiminin pytest karsiligi)."""

    def test_repo_min_css_matches_source(self, mcss):
        source = mcss.CSS_DIR / "style.css"
        dest = mcss.CSS_DIR / "style.min.css"

        assert dest.exists(), "style.min.css commit edilmeli (nginx bunu sunar)."
        fresh, _fresh_gz = mcss.render(source)
        assert (
            dest.read_text(encoding="utf-8") == fresh
        ), "style.min.css bayat — 'python scripts/minify_css.py' calistirin."
        # Gz baytlari zlib surumune gore farklilastigi icin (CI Python 3.12 /
        # local 3.14) byte-bayt eslesme degil, GICERLIK kontrolu yapilir.
        gz_path = mcss.gz_path_for(dest)
        assert gz_path.exists(), "style.min.css.gz commit edilmeli (nginx gzip_static)."
        repo_gz = gz_path.read_bytes()
        assert len(repo_gz) < len(
            fresh.encode("utf-8")
        ), "style.min.css.gz sikistirilmamis — 'python scripts/minify_css.py' calistirin."
        assert gzip.decompress(repo_gz) == fresh.encode(
            "utf-8"
        ), "style.min.css.gz bayat — 'python scripts/minify_css.py' calistirin."

    def test_min_css_is_smaller_than_source(self, mcss):
        source = mcss.CSS_DIR / "style.css"
        dest = mcss.CSS_DIR / "style.min.css"

        assert dest.stat().st_size < source.stat().st_size

    def test_templates_reference_minified_css(self):
        """Tum template'ler mevcut olan minified varligi referans etmeli."""
        min_css = PROJECT_ROOT / "frontend" / "static" / "css" / "style.min.css"
        pattern = re.compile(r"/static/css/([\w.-]+\.css)")

        assert min_css.exists()
        referenced = set()
        for template in sorted(TEMPLATES_DIR.glob("*.html")):
            for href in pattern.findall(template.read_text(encoding="utf-8")):
                referenced.add(href)
                assert (
                    href == "style.min.css"
                ), f"{template.name} minify edilmemis CSS'e isaret ediyor: {href}"
        assert referenced == {"style.min.css"}
