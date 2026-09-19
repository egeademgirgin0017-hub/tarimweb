import os
import subprocess

r = subprocess.run(
    [
        os.path.join(".venv", "Scripts", "python.exe"),
        "-m",
        "flake8",
        "app",
        "tests",
        "scripts",
        "--select=E9,F811,F821,F401,E999",
    ],
    capture_output=True,
    text=True,
)
print("STDOUT:", r.stdout)
print("STDERR:", r.stderr)
print("EXIT:", r.returncode)
