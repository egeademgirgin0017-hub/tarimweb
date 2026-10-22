"""Geçici CI durum kontrolü (GitHub Actions API, private repo + git credential token)."""
import json
import subprocess
import sys
import urllib.request

cred = subprocess.run(
    ["git", "credential", "fill"],
    input="protocol=https\nhost=github.com\n\n",
    capture_output=True,
    text=True,
).stdout
token = next(
    (l.split("=", 1)[1] for l in cred.splitlines() if l.startswith("password=")),
    None,
)
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "ci-check",
    "Authorization": "Bearer " + (token or ""),
}


def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS)))


if len(sys.argv) > 1 and sys.argv[1] == "jobs":
    run_id = sys.argv[2].strip()
    jobs = get(
        f"https://api.github.com/repos/egeademgirgin0017-hub/tarimweb/actions/runs/{run_id}/jobs"
    )
    print("job-sayisi:", len(jobs["jobs"]))
    for job in jobs["jobs"]:
        print(job["name"], "|", job["status"], "|", job.get("conclusion"))
        for step in job["steps"]:
            if step.get("conclusion") not in (None, "success", "skipped"):
                print("   ADIM:", step["name"], "->", step["conclusion"])
    # Run detayı: başlık/olay
    run = get(
        f"https://api.github.com/repos/egeademgirgin0017-hub/tarimweb/actions/runs/{run_id}"
    )["run"]
    print(
        "run:",
        run["name"],
        "| event:",
        run["event"],
        "| status:",
        run["status"],
        "| conclusion:",
        run.get("conclusion"),
        "| attempt:",
        run.get("run_attempt"),
    )
else:
    data = get(
        "https://api.github.com/repos/egeademgirgin0017-hub/tarimweb/actions/runs?per_page=5"
    )
    for run in data["workflow_runs"]:
        print(
            run["id"],
            "|",
            run["name"][:40],
            "|",
            run["head_sha"][:7],
            "|",
            run["status"],
            "|",
            run.get("conclusion"),
        )
