import difflib
import os
import subprocess
import sys

REPO = r"C:\Users\egead\PycharmProjects\tarimplatform"
TMP = os.environ.get("TEMP", r"C:\Temp")


def run_compile(out, *inputs):
    cmd = [
        sys.executable,
        "-m",
        "uv",
        "pip",
        "compile",
        "--python-version",
        "3.12",
        "--python-platform",
        "linux",
        "--generate-hashes",
        "--output-file",
        out,
        *inputs,
    ]
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
    print("CMD:", " ".join(cmd[-3:]), "-> exit", r.returncode)
    if r.returncode != 0:
        print(r.stderr[-2000:])
    return r.returncode


def body(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()[2:]


def check(tracked, fresh, label):
    a = body(os.path.join(REPO, tracked))
    b = body(fresh)
    if a == b:
        print(label + "-ESIT (" + str(len(a)) + " satir)")
    else:
        print(label + "-FARKLI")
        for line in list(difflib.unified_diff(a, b))[:40]:
            print(line.rstrip())


fresh_main = os.path.join(TMP, "ci-requirements.lock")
fresh_dev = os.path.join(TMP, "ci-requirements-dev.lock")
rc1 = run_compile(
    fresh_main, os.path.join(REPO, "requirements.txt")
)
rc2 = run_compile(
    fresh_dev,
    os.path.join(REPO, "requirements.txt"),
    os.path.join(REPO, "requirements-dev.txt"),
)
if rc1 == 0:
    check("requirements.lock", fresh_main, "MAIN")
if rc2 == 0:
    check("requirements-dev.lock", fresh_dev, "DEV")
