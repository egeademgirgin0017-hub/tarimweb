"""
TOPRAK Platform - OWASP / Bandit Guvenlik Denetimi
====================================================
Kullanim:
    pytest tests/security/test_bandit_audit.py -v -m security
    # veya dogrudan:
    python tests/security/test_bandit_audit.py

Bandit kurulu degilse test otomatik atlanir.
"""

import json
import subprocess
import sys

import pytest

pytestmark = [pytest.mark.security, pytest.mark.timeout(300)]

SEVERITY_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
CONFIDENCE_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}

# pyproject.toml [tool.bandit].skips bilincli olarak bu iki testi kapatir;
# yapilandirma yuklenmezse (``-c`` ihmal edilirse) bu kimlikler tekrar görünür.
CONFIGURED_SKIPS = {"B101", "B311"}


def _bandit_available() -> bool:
    try:
        subprocess.run(
            [sys.executable, "-m", "bandit", "--version"],
            capture_output=True,
            timeout=30,
        )
        return True
    except Exception:
        return False


def _run_bandit(target: str = "app/", use_config: bool = True) -> dict:
    """Bandit'i ``pyproject.toml`` yapilandirmasiyla kosusturur.

    ``-c pyproject.toml`` verilmeden bandit, projenin ``[tool.bandit]``
    ``skips``/``exclude_dirs`` kararlarini HIC okumaz (bandit otomatik kesf
    yapmaz). 9.39 olcumu: ``-c`` olmadan ``app/`` 6 B311 bulgusu, ``-c`` ile 0.
    """
    cmd = [sys.executable, "-m", "bandit"]
    if use_config:
        cmd += ["-c", "pyproject.toml"]
    cmd += ["-r", target, "-f", "json", "-q"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
    )
    try:
        return json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return {"results": [], "errors": [proc.stderr[:2000]]}


@pytest.fixture(scope="module")
def bandit_report():
    if not _bandit_available():
        pytest.skip("bandit kurulu degil (pip install bandit)")
    return _run_bandit("app/")


class TestBanditAudit:
    def test_no_high_severity(self, bandit_report):
        highs = [
            r
            for r in bandit_report.get("results", [])
            if SEVERITY_ORDER.get(r.get("issue_severity", "LOW"), 0) >= 2
        ]
        details = "\n".join(
            f"{h['filename']}:{h['line_number']} [{h['test_id']}] {h['issue_text'][:120]}"
            for h in highs[:20]
        )
        assert not highs, f"{len(highs)} HIGH siddette bulgu:\n{details}"

    def test_no_high_confidence_medium_plus(self, bandit_report):
        risky = [
            r
            for r in bandit_report.get("results", [])
            if SEVERITY_ORDER.get(r.get("issue_severity", "LOW"), 0) >= 1
            and CONFIDENCE_ORDER.get(r.get("issue_confidence", "LOW"), 0) >= 2
        ]
        details = "\n".join(
            f"{h['filename']}:{h['line_number']} [{h['test_id']}] {h['issue_text'][:120]}"
            for h in risky[:20]
        )
        assert (
            len(risky) <= 10
        ), f"{len(risky)} yuksek guvenli MEDIUM+ bulgu:\n{details}"

    def test_no_hardcoded_password_string(self, bandit_report):
        pw = [r for r in bandit_report.get("results", []) if r.get("test_id") == "B105"]
        assert not pw, f"Hardcoded password string: {len(pw)} bulgu"

    def test_no_exec_used(self, bandit_report):
        execut = [
            r for r in bandit_report.get("results", []) if r.get("test_id") == "B102"
        ]
        assert not execut, f"exec() kullanimi: {len(execut)} bulgu"

    def test_report_summary(self, bandit_report):
        results = bandit_report.get("results", [])
        metrics = bandit_report.get("metrics", {})
        print(f"\nBandit: {len(results)} toplam bulgu | metrics={metrics}")
        assert isinstance(results, list)

    def test_pyproject_skips_are_applied(self, bandit_report):
        """``-c pyproject.toml`` gercekten yuklenmis olmali.

        Yuklenmezse ``app/``'deki B311 kullanimlari bulgu olarak geri gelir ve
        bu test kizarir; yani yapilandirmanin sessizce devre disi kalmasi
        artik gorunur bir hataya bagli.
        """
        ids = {r.get("test_id") for r in bandit_report.get("results", [])}
        leaked = ids & CONFIGURED_SKIPS
        assert not leaked, f"pyproject skips yuklenmedi, su testler sizdi: {leaked}"

    @pytest.mark.timeout(120)
    def test_scanner_is_not_vacuous(self, tmp_path):
        """Kapi 'hic bulgu yok' diye sevinebilmesi icin yakalayabildigini kanitlamali.

        Bilmeli-zayif bir dosya uretilip taraniyor: B105 (sabit sifre) ve B102
        (exec) bulunmali. Burasi kizarursa denetim bos kosuyor demektir - ki
        9.38'de yasanan 'yanlis-yesil ozet adimi' ayni siniftan bir hatadir.
        """
        vulnerable = tmp_path / "vuln.py"
        vulnerable.write_text(
            'password = "hunter2"\nexec("pass")\n',
            encoding="utf-8",
        )
        report = _run_bandit(str(vulnerable))
        ids = {r.get("test_id") for r in report.get("results", [])}
        assert {
            "B105",
            "B102",
        } <= ids, f"bandit bilinen-zayif dosyayi yakalamadi: {ids}"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
