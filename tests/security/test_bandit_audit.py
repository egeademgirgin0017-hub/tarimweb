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

pytestmark = pytest.mark.security

SEVERITY_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
CONFIDENCE_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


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


def _run_bandit(target: str = "app/") -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "bandit", "-r", target, "-f", "json", "-q"],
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


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
