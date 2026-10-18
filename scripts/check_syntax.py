#!/usr/bin/env python3
"""Project syntax check script."""

import os

project_root = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

syntax_errors = []
other_errors = []
total_count = 0

for root, dirs, files in os.walk(project_root):
    if "venv" in root or ".git" in root or "__pycache__" in root:
        continue
    for f in files:
        if f.endswith(".py"):
            total_count += 1
            full_path = os.path.join(root, f)
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as fp:
                    content = fp.read()
                compile(content, full_path, "exec")
            except SyntaxError as e:
                syntax_errors.append((full_path, str(e)))
            except Exception as e:
                other_errors.append((full_path, str(e)))

print(f"Toplam Python dosyası: {total_count}")
print(f"Syntax hatalı: {len(syntax_errors)}")
for path, err in syntax_errors[:30]:
    print(f"  HATA: {path}: {err}")
if not syntax_errors:
    print("  [OK] Hiç syntax hatası yok")
