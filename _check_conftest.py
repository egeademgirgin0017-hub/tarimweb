"""Gecici kontrol: testlerin conftest'ten import ettigi isimler vs conftest'te tanimli isimler."""

import ast
import pathlib
import re

cur = pathlib.Path("tests/conftest.py").read_text(encoding="utf-8")
names_in_conftest = set(re.findall(r"^(?:def|class)\s+(\w+)", cur, re.M))

missing = {}
for p in sorted(pathlib.Path("tests").glob("*.py")):
    if p.name == "conftest.py":
        continue
    tree = ast.parse(p.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in (
            "tests.conftest",
            "conftest",
        ):
            for a in node.names:
                if a.name not in names_in_conftest:
                    missing.setdefault(a.name, []).append(p.name)

print("MISSING FROM CONFTEST:")
for k, v in sorted(missing.items()):
    print(" ", k, "<-", ", ".join(sorted(set(v))))
print("DONE")
