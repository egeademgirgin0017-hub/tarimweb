"""Deterministic daily quality score for TOPRAK.

The score is an evidence snapshot, not the official monthly independent audit.
It updates only the marked daily-score history in GUNLUK_KONTROL.md.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

try:
    from scripts.quality_score_model import CATEGORY_LABELS as _CL  # type: ignore[no-redef]
    from scripts.quality_score_model import overall_score as _os  # type: ignore[no-redef]
    from scripts.quality_score_model import score_categories as _sc  # type: ignore[no-redef]
except ModuleNotFoundError:  # Direct ``python scripts/quality_score.py`` execution.
    from quality_score_model import CATEGORY_LABELS as _CL  # type: ignore[no-redef]
    from quality_score_model import overall_score as _os  # type: ignore[no-redef]
    from quality_score_model import score_categories as _sc  # type: ignore[no-redef]

CATEGORY_LABELS = _CL
overall_score = _os
score_categories = _sc

DAILY_START = "<!-- DAILY_QUALITY_SCORE_START -->"
DAILY_END = "<!-- DAILY_QUALITY_SCORE_END -->"
ACTION_REF = re.compile(r"^\s*-\s*uses:\s*(\S+)", re.MULTILINE)
THIRD_PARTY_ACTION = re.compile(r"^([\w.-]+/[\w.-]+)@(.+)$")
COMMIT_SHA = re.compile(r"^[0-9a-f]{40}$")
MAX_HISTORY_DAYS = 90


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _python_files(root: Path) -> list[Path]:
    return [
        path
        for directory in (root / "app", root / "ai")
        for path in directory.rglob("*.py")
    ]


def broad_exception_count(root: Path) -> int:
    """Count bare, Exception, BaseException, and tuple-nested broad catches."""
    count = 0
    for path in _python_files(root):
        tree = ast.parse(_read(path), filename=str(path))
        for handler in (
            node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)
        ):
            if _is_broad_exception(handler.type):
                count += 1
    return count


def _is_broad_exception(node: ast.expr | None) -> bool:
    if (
        node is None
        or isinstance(node, ast.Name)
        and node.id in {"Exception", "BaseException"}
    ):
        return True
    if isinstance(node, ast.Tuple):
        return any(_is_broad_exception(element) for element in node.elts)
    return False


def _git_tracked_files(root: Path) -> set[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def _action_pin_ratio(workflow_text: str) -> float:
    refs = ACTION_REF.findall(workflow_text)
    if not refs:
        return 0.0
    pinned = 0
    for ref in refs:
        match = THIRD_PARTY_ACTION.fullmatch(ref)
        if match and COMMIT_SHA.fullmatch(match.group(2)):
            pinned += 1
    return pinned / len(refs)


def _junit_counts(path: Path) -> dict[str, int]:
    import xml.etree.ElementTree as ET

    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in suites:
        for key in counts:
            counts[key] += int(suite.attrib.get(key, 0))
    return counts


def _coverage_totals(path: Path) -> dict[str, float]:
    totals = json.loads(_read(path))["totals"]
    statements = int(totals["num_statements"])
    branches = int(totals["num_branches"])
    return {
        "line": 100 * int(totals["covered_lines"]) / max(statements, 1),
        "branch": (
            100 * int(totals["covered_branches"]) / max(branches, 1)
            if branches
            else 100.0
        ),
    }


def repository_metrics(
    root: Path, coverage_path: Path, junit_path: Path
) -> dict[str, Any]:
    workflows = "\n".join(
        _read(path) for path in sorted((root / ".github" / "workflows").glob("*.yml"))
    )
    ci = _read(root / ".github" / "workflows" / "ci.yml")
    tracked = _git_tracked_files(root)
    env_files = {
        name
        for name in tracked
        if Path(name).name == ".env"
        or (
            Path(name).name.startswith(".env.")
            and not Path(name).name.endswith(".example")
        )
    }
    route_files = list((root / "app").rglob("routes.py"))
    largest_route_kb = (
        max((path.stat().st_size for path in route_files), default=0) / 1024
    )
    dockerfiles = [
        path
        for path in root.rglob("Dockerfile*")
        if ".git" not in path.parts and "__pycache__" not in path.parts
    ]
    coverage = _coverage_totals(coverage_path)
    junit = _junit_counts(junit_path)
    test_total = max(junit["tests"], 1)
    passed = max(test_total - junit["failures"] - junit["errors"] - junit["skipped"], 0)
    action_ratio = _action_pin_ratio(workflows)
    auth_architecture_tests = list((root / "tests").glob("*architecture.py"))
    resilience_tests = [
        path
        for path in (root / "tests").iterdir()
        if path.is_file()
        and any(
            token in path.stem for token in ("monitor", "scheduler", "error_boundary")
        )
    ]

    metrics: dict[str, Any] = {
        **coverage,
        **junit,
        "pass_rate": 100 * passed / test_total,
        "broad_exceptions": broad_exception_count(root),
        "tracked_env_files": len(env_files),
        "secrets_baseline": (root / ".secrets.baseline").exists(),
        "action_pin_ratio": action_ratio,
        "format_gate": "black" in ci and "isort" in ci and "Format check" in ci,
        "lint_gate": "flake8" in ci,
        "bandit_gate": "bandit" in ci,
        "dependency_gate": "pip_audit" in ci and "Trivy" in ci,
        "coverage_gate": "cov-fail-under=70" in ci,
        "deploy_gate": "SMOKE FAILED" in ci and "ROLLBACK" in ci,
        "largest_route_kb": largest_route_kb,
        "route_architecture_tests": len(auth_architecture_tests),
        "dockerfile_count": len(dockerfiles),
        "entrypoint_count": int((root / "wsgi.py").exists())
        + int((root / "run_server.py").exists())
        + int((root / "app" / "main.py").exists()),
        "service_layers": sum(
            (root / "app" / module / "service.py").exists()
            for module in ("authentication", "devices", "irrigation")
        ),
        "health_checks": (root / "app" / "monitoring" / "routes.py").exists()
        and (root / "app" / "services" / "monitoring.py").exists(),
        "resilience_tests": len(resilience_tests),
        "key_docs": all(
            (root / path).exists()
            for path in (
                "README.md",
                "CHANGELOG.md",
                "GUNLUK_KONTROL.md",
                "docs/ADR.md",
                "docs/DEPLOYMENT.md",
                "docs/PROJECT_REPORT.md",
            )
        ),
        "readme_metrics": "GUNLUK_KONTROL.md" in _read(root / "README.md")
        and bool(re.search(r"branch \*\*%\d+,\d+\*\*", _read(root / "README.md"))),
        "changelog_metrics": bool(
            re.search(
                r"\d+\.\d+ test / \d+\.\d+ geçer / \d+ skip / 0 başarısız",
                _read(root / "CHANGELOG.md"),
            )
        ),
        "adr_sections": _read(root / "docs" / "ADR.md").count("\n## "),
        "sbom": bool(re.search(r"^\s*sbom:\s*true\s*$", ci, re.MULTILINE)),
        "provenance": bool(re.search(r"^\s*provenance:\s*true\s*$", ci, re.MULTILINE)),
        "dependabot": (root / ".github" / "dependabot.yml").exists(),
        "lock_files": (root / "requirements.lock").exists()
        and (root / "requirements-dev.lock").exists(),
        "project_metadata": "[project]" in _read(root / "pyproject.toml"),
        "legacy_files": any(
            path.exists()
            for path in (
                root / "Dockerfile",
                root / "docker" / "Dockerfile",
                root / "run_server.py",
                root / "app" / "main.py",
            )
        ),
        "isort_config": (root / ".isort.cfg").exists(),
        "jwt_external_calls": (
            len(
                re.findall(
                    r"jwt\.(?:encode|decode)\s*\(",
                    "\n".join(
                        _read(path)
                        for path in _python_files(root)
                        if path != root / "app" / "core" / "security.py"
                    ),
                )
            )
        ),
    }
    return metrics


def _score_row(
    run_day: str,
    scores: dict[str, float],
    overall: float,
    metrics: dict[str, Any],
) -> str:
    values = [
        run_day,
        *(f"{scores[key]:.1f}".replace(".", ",") for key in CATEGORY_LABELS),
        f"{overall:.1f}".replace(".", ","),
        f"{int(metrics['tests'])}/{int(metrics['passes'])}",
        f"{float(metrics['line']):.1f}".replace(".", ","),
        f"{float(metrics['branch']):.1f}".replace(".", ","),
        str(metrics["broad_exceptions"]),
    ]
    return f"| {' | '.join(values)} |"


def update_daily_section(
    content: str,
    run_day: str,
    scores: dict[str, float],
    overall: float,
    metrics: dict[str, Any],
) -> str:
    """Insert or replace one day's row inside stable Markdown markers."""
    if DAILY_START not in content or DAILY_END not in content:
        raise ValueError("GUNLUK_KONTROL.md daily score markers are missing")
    before, remainder = content.split(DAILY_START, 1)
    _, after = remainder.split(DAILY_END, 1)
    existing_rows = [
        line
        for line in before.splitlines() + remainder.splitlines() + after.splitlines()
        if re.match(r"^\| 20\d{2}-\d{2}-\d{2} \|", line)
    ]
    current_row = _score_row(run_day, scores, overall, metrics)
    rows = [row for row in existing_rows if not row.startswith(f"| {run_day} |")]
    rows.insert(0, current_row)
    rows = rows[:MAX_HISTORY_DAYS]
    block = "\n".join(
        (
            DAILY_START,
            "| Tarih | Güv. | Test | CI/CD | Mimari | Day. | Dok. | TZ | Hij. | Genel | Geçen/Toplam | Satır % | Branch % | Broad |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            *rows,
            DAILY_END,
        )
    )
    return f"{before}{block}{after}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parent.parent
    )
    parser.add_argument("--coverage-json", type=Path, required=True)
    parser.add_argument("--junit-xml", type=Path, required=True)
    parser.add_argument("--date", dest="run_day", default=date.today().isoformat())
    args = parser.parse_args()

    root = args.root.resolve()
    metrics = repository_metrics(root, args.coverage_json, args.junit_xml)
    passes = max(
        int(metrics["tests"])
        - int(metrics["failures"])
        - int(metrics["errors"])
        - int(metrics["skipped"]),
        0,
    )
    metrics["passes"] = passes
    scores = score_categories(metrics)
    overall = overall_score(scores)
    control_path = root / "GUNLUK_KONTROL.md"
    updated = update_daily_section(
        control_path.read_text(encoding="utf-8"),
        args.run_day,
        scores,
        overall,
        metrics,
    )
    if updated != control_path.read_text(encoding="utf-8"):
        control_path.write_text(updated, encoding="utf-8")

    result = {
        "date": args.run_day,
        "overall": overall,
        "categories": scores,
        "metrics": {
            key: metrics[key]
            for key in (
                "tests",
                "passes",
                "skipped",
                "line",
                "branch",
                "broad_exceptions",
                "largest_route_kb",
                "action_pin_ratio",
            )
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
