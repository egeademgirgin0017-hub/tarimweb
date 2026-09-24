"""CI supply-chain contract: immutable actions and image attestations."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
SHA_ACTION = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}(?:\s+#.*)?$")
MUTABLE_ACTION = re.compile(r"^[\w.-]+/[\w.-]+@(?!\w{40}(?:\s|#|$))[^#\s]+\s*(?:#.*)?$")


def _uses_lines():
    return [
        line.split("uses:", 1)[1].strip()
        for workflow in WORKFLOWS
        for line in workflow.read_text(encoding="utf-8").splitlines()
        if "uses:" in line
    ]


def test_all_github_actions_are_commit_sha_pinned():
    uses = _uses_lines()
    assert uses
    unpinned = [ref for ref in uses if not SHA_ACTION.fullmatch(ref)]
    assert not unpinned, f"Mutable GitHub Action referansları: {unpinned}"


def test_build_publishes_sbom_and_provenance():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    build = workflow.split("      - name: Build and push Docker image", 1)[1]
    build = build.split("  deploy-staging:", 1)[0]
    assert re.search(r"^\s+sbom:\s+true\s*$", build, re.M)
    assert re.search(r"^\s+provenance:\s+true\s*$", build, re.M)
