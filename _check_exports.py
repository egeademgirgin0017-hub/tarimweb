"""Gecici analiz: testlerin conftest'ten import ettigi TUM isimler + kullandigi fixture'lar."""

import ast
import pathlib
import re

needed = {}  # isim -> dosyalar
fixtures_used = {}  # fixture adi -> dosyalar
FIXTURE_CANDIDATES = {
    "app",
    "client",
    "runner",
    "mongodb",
    "redis_client",
    "auth_headers_fixture",
    "cleanup_db",
    "cleanup_redis",
}

for p in sorted(pathlib.Path("tests").glob("*.py")):
    if p.name == "conftest.py":
        continue
    src = p.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        print(f"SYNTAX ERROR in {p.name}: {exc}")
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in (
            "tests.conftest",
            "conftest",
        ):
            for a in node.names:
                needed.setdefault(a.name, []).append(p.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for arg in node.args.args + node.args.kwonlyargs:
                if arg.arg in FIXTURE_CANDIDATES:
                    fixtures_used.setdefault(arg.arg, set()).add(p.name)

print("== CONFTEST'ten IMPORT EDILEN ISIMLER ==")
for k, v in sorted(needed.items()):
    print(f"  {k:32s} <- {len(set(v))} dosya")

print()
print("== KULLANILAN FIXTURE'LAR ==")
for k, v in sorted(fixtures_used.items()):
    print(f"  {k:24s} <- {len(v)} dosya: {', '.join(sorted(v)[:5])}")

print()
print("== tests/conftest.py (MEVCUT) tanimli isimler ==")
cur = pathlib.Path("tests/conftest.py").read_text(encoding="utf-8")
cur_names = set(re.findall(r"^(?:def|class)\s+(\w+)", cur, re.M))
print(" ", sorted(cur_names))
print()
print("== MEVCUT CONFTEST'TE EKSIK OLANLAR ==")
missing = sorted(set(needed) - cur_names)
print(" ", missing if missing else "YOK (hepsi mevcut)")
