"""Scoring rubric for the deterministic daily quality score."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

CATEGORY_LABELS = {
    "security": "Güvenlik",
    "quality": "Test & Kalite",
    "cicd": "CI/CD",
    "architecture": "Mimari",
    "resilience": "Dayanıklılık",
    "documentation": "Doküman",
    "supply_chain": "Tedarik zinciri",
    "hygiene": "Repo hijyeni",
}

WEIGHTS = {
    "security": 0.20,
    "quality": 0.20,
    "cicd": 0.10,
    "architecture": 0.10,
    "resilience": 0.15,
    "documentation": 0.10,
    "supply_chain": 0.10,
    "hygiene": 0.05,
}


def _bounded(value: float) -> float:
    return max(0.0, min(10.0, value))


def score_categories(metrics: Mapping[str, Any]) -> dict[str, float]:
    """Score eight categories from repository evidence.

    Thresholds mirror the 30/60/90-day targets. Missing evidence receives zero;
    no subjective self-assessment is accepted.
    """
    broad = int(metrics["broad_exceptions"])
    security = 4.0
    security += 3.0 if broad == 0 else max(0.0, 3.0 - broad / 20)
    security += 1.0 if metrics["secrets_baseline"] else 0
    security += 1.0 if metrics["tracked_env_files"] == 0 else 0
    security += 0.5 if metrics["bandit_gate"] else 0
    security += 0.5 if int(metrics["jwt_external_calls"]) == 0 else 0
    security = _bounded(security)

    pass_rate = float(metrics["pass_rate"])
    quality = 0.0
    quality += min(1.0, float(metrics["line"]) / 75) * 4
    quality += min(1.0, float(metrics["branch"]) / 65) * 3
    quality += min(1.0, pass_rate / 100) * 2
    quality += min(1.0, int(metrics["tests"]) / 1160) * 1
    quality = _bounded(quality)

    cicd = 0.0
    cicd += 10 * float(metrics["action_pin_ratio"])
    cicd += 1.0 if metrics["format_gate"] else 0
    cicd += 1.0 if metrics["lint_gate"] else 0
    cicd += 1.0 if metrics["dependency_gate"] else 0
    cicd += 1.0 if metrics["coverage_gate"] else 0
    cicd += 1.0 if metrics["deploy_gate"] else 0
    cicd = min(10.0, cicd)

    route_kb = float(metrics["largest_route_kb"])
    route_score = (
        5.0
        if route_kb <= 18
        else 4.0 if route_kb <= 25 else 3.0 if route_kb <= 29 else 2.0
    )
    architecture = route_score
    architecture += min(2.0, int(metrics["service_layers"]))
    architecture += 1.0 if int(metrics["dockerfile_count"]) <= 2 else 0
    architecture += 1.0 if int(metrics["entrypoint_count"]) == 1 else 0
    architecture += 1.0 if int(metrics["route_architecture_tests"]) >= 3 else 0
    architecture = _bounded(architecture)

    resilience = 0.0
    resilience += 4.0 if broad == 0 else max(0.0, 4.0 - broad / 30)
    resilience += 2.0 if metrics["health_checks"] else 0
    resilience += 2.0 if int(metrics["resilience_tests"]) >= 3 else 0
    resilience += 1.0 if metrics["deploy_gate"] else 0
    resilience += 1.0 if int(metrics["tests"]) >= 1100 else 0
    resilience = _bounded(resilience)

    documentation = 0.0
    documentation += 4.0 if metrics["key_docs"] else 0
    documentation += 2.0 if metrics["readme_metrics"] else 0
    documentation += 2.0 if metrics["changelog_metrics"] else 0
    documentation += min(2.0, int(metrics["adr_sections"]) / 2)
    documentation = _bounded(documentation)

    supply_chain = 0.0
    supply_chain += 4.0 * float(metrics["action_pin_ratio"])
    supply_chain += 2.0 if metrics["sbom"] else 0
    supply_chain += 2.0 if metrics["provenance"] else 0
    supply_chain += 1.0 if metrics["dependabot"] else 0
    supply_chain += 1.0 if metrics["lock_files"] else 0
    supply_chain = _bounded(supply_chain)

    hygiene = 0.0
    hygiene += 2.0 if metrics["tracked_env_files"] == 0 else 0
    hygiene += 1.0 if not metrics["legacy_files"] else 0
    hygiene += 1.0 if not metrics["isort_config"] else 0
    hygiene += 1.0 if metrics["changelog_metrics"] else 0
    hygiene += 1.0 if metrics["project_metadata"] else 0
    hygiene = _bounded(hygiene)

    return {
        "security": round(security, 1),
        "quality": round(quality, 1),
        "cicd": round(cicd, 1),
        "architecture": round(architecture, 1),
        "resilience": round(resilience, 1),
        "documentation": round(documentation, 1),
        "supply_chain": round(supply_chain, 1),
        "hygiene": round(hygiene, 1),
    }


def overall_score(scores: Mapping[str, float]) -> float:
    return round(sum(scores[key] * WEIGHTS[key] for key in WEIGHTS), 1)
