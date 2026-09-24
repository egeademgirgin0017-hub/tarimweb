"""Tests for the deterministic daily quality score."""

import json
from pathlib import Path

import yaml

from scripts.quality_score import DAILY_END
from scripts.quality_score import DAILY_START
from scripts.quality_score import broad_exception_count
from scripts.quality_score import update_daily_section
from scripts.quality_score_model import WEIGHTS
from scripts.quality_score_model import overall_score
from scripts.quality_score_model import score_categories

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "daily-score.yml"


def _metrics(**overrides):
    metrics = {
        "broad_exceptions": 0,
        "secrets_baseline": True,
        "tracked_env_files": 0,
        "line": 73.6,
        "branch": 55.6,
        "pass_rate": 99.13,
        "tests": 1145,
        "action_pin_ratio": 1.0,
        "format_gate": True,
        "lint_gate": True,
        "dependency_gate": True,
        "coverage_gate": True,
        "deploy_gate": True,
        "largest_route_kb": 13.2,
        "service_layers": 3,
        "dockerfile_count": 2,
        "entrypoint_count": 1,
        "route_architecture_tests": 3,
        "health_checks": True,
        "resilience_tests": 3,
        "key_docs": True,
        "readme_metrics": True,
        "changelog_metrics": True,
        "adr_sections": 7,
        "sbom": True,
        "provenance": True,
        "dependabot": True,
        "lock_files": True,
        "project_metadata": True,
        "legacy_files": False,
        "isort_config": False,
        "bandit_gate": True,
        "jwt_external_calls": 0,
    }
    metrics.update(overrides)
    return metrics


def test_broad_exception_count_finds_nested_handlers(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "ai").mkdir()
    (tmp_path / "app" / "sample.py").write_text(
        "try:\n pass\nexcept Exception:\n pass\n"
        "try:\n pass\nexcept (ValueError, Exception):\n pass\n"
        "try:\n pass\nexcept ValueError:\n pass\n",
        encoding="utf-8",
    )
    assert broad_exception_count(tmp_path) == 2


def test_scores_are_bounded_and_weighted():
    scores = score_categories(_metrics())
    assert set(scores) == set(WEIGHTS)
    assert all(0 <= value <= 10 for value in scores.values())
    assert overall_score(scores) == round(
        sum(scores[key] * WEIGHTS[key] for key in WEIGHTS), 1
    )


def test_missing_evidence_lowers_score():
    complete = overall_score(score_categories(_metrics()))
    incomplete = overall_score(
        score_categories(
            _metrics(
                secrets_baseline=False,
                tracked_env_files=2,
                key_docs=False,
                readme_metrics=False,
                changelog_metrics=False,
            )
        )
    )
    assert incomplete < complete


def test_daily_update_is_idempotent_and_keeps_newest_first():
    content = (
        f"# Test\n\n{DAILY_START}\n| Tarih |\n|---|\n"
        f"| 2026-01-01 | 1,0 |\n{DAILY_END}\n"
    )
    metrics = _metrics()
    metrics["passes"] = 1135
    scores = score_categories(metrics)
    first = update_daily_section(
        content, "2026-09-24", scores, overall_score(scores), metrics
    )
    second = update_daily_section(
        first, "2026-09-24", scores, overall_score(scores), metrics
    )
    assert second == first
    assert second.count("| 2026-09-24 |") == 1
    assert second.index("| 2026-09-24 |") < second.index("| 2026-01-01 |")


def test_daily_workflow_is_scheduled_and_does_not_trigger_ci():
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML 1.1 parses the YAML 1.2 `on` key as boolean True.
    triggers = workflow.get("on", workflow.get(True))
    assert triggers["schedule"] == [{"cron": "17 6 * * *"}]
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "if: always()" in text
    assert "[skip ci]" in text
    assert "--cov-branch" in text
    assert json.dumps(workflow)  # workflow is serializable and structurally valid
