"""CI test-ozet adiminin (junit okuyucu) davranis testleri — 9.37.

Kok neden: ozet adimi junit kok dugumunden ``tests``/``failures`` okuyordu.
pytest'in gercek cikti kok'u ``<testsuites>`` sarmalayicisidir ve bu nitelikleri
TASIMAZ; sonuc t=0/f=0 -> adim "TOPLAM 0" basip exit 0 veriyordu (yanlis-yesil).
Sentetik ``<testsuite>`` fixtures'i bu hatayi yakalamamisti. Bu testler adimin
kaynagini ci.yml'den okuyup gercek biyimde fixtures'a karsit calistirir, boylece
biyim degisikligi burada kirmiziya doner.
"""

import re
import subprocess
import sys
import textwrap
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CI = REPO / ".github" / "workflows" / "ci.yml"

_BLOCK = re.search(
    r"python - <<'PY'\n(.*?)\n\s*PY\n", CI.read_text(encoding="utf-8"), re.S
)


def _run_summary(tmp_path: Path, junit_xml: str) -> subprocess.CompletedProcess:
    """Run the ci.yml summary step verbatim in tmp_path containing pytest-junit.xml."""
    assert _BLOCK is not None, "ci.yml icinde heredoc 'PY' ozet blogu bulunamadi"
    script = textwrap.dedent(_BLOCK.group(1))
    (tmp_path / "pytest-junit.xml").write_text(junit_xml, encoding="utf-8")
    target = tmp_path / "_summary_step.py"
    target.write_text(script, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(target)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )


GREEN = (
    '<testsuites><testsuite name="pytest" tests="4" failures="0" '
    'errors="0" skipped="1"><testcase classname="a.T" name="ok"/>'
    '<testcase classname="a.T" name="ok2"/>'
    '<testcase classname="a.T" name="ok3"/>'
    '<testcase classname="a.T" name="sk"><skipped/></testcase>'
    "</testsuite></testsuites>"
)

ZERO = "<testsuites></testsuites>"


def test_summary_reads_real_testsuites_wrapper(tmp_path):
    """pytest'in gercek koku <testsuites> iken sayilar dogru okunmali."""
    proc = _run_summary(tmp_path, GREEN)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "TOPLAM 4" in proc.stdout
    assert "gecen 3" in proc.stdout
    assert "SKIP 1" in proc.stdout
    assert "a.T :: sk" in proc.stdout


def test_summary_fails_workflow_on_failure(tmp_path):
    """Basarisiz test varsa adim kirmizi cikmali (if: always() maskelememeli)."""
    failing = (
        '<testsuites><testsuite name="pytest" tests="2" failures="1" '
        'errors="0" skipped="0"><testcase classname="a.T" name="ok"/>'
        '<testcase classname="a.T" name="boom"><failure message="x">bad</failure>'
        "</testcase></testsuite></testsuites>"
    )
    proc = _run_summary(tmp_path, failing)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "FAILED 1" in proc.stdout
    assert "BASARISIZ a.T :: boom" in proc.stdout


def test_summary_rejects_zero_test_junit(tmp_path):
    """0 test = junit uretilmemis/okunamamis; asla yesil rapora donmemeli."""
    proc = _run_summary(tmp_path, ZERO)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "0 test" in proc.stdout


def test_summary_aggregates_multiple_testsuites(tmp_path):
    """Birden fazla ic testsuite varsa sayilar toplanmali."""
    multi = (
        "<testsuites>"
        '<testsuite name="a" tests="2" failures="1" errors="0" skipped="0"/>'
        '<testsuite name="b" tests="3" failures="0" errors="1" skipped="1"/>'
        "</testsuites>"
    )
    proc = _run_summary(tmp_path, multi)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "TOPLAM 5" in proc.stdout
    assert "FAILED 1" in proc.stdout
    assert "ERROR 1" in proc.stdout
    assert "SKIP 1" in proc.stdout
