#!/usr/bin/env python3
"""Fix encoding issues in test files."""

import pathlib

p = pathlib.Path("tests/test_core_flow.py")
content = p.read_bytes()
# Remove BOM
content = content.replace(b"\xef\xbb\xbf", b"")
text = content.decode("utf-8")
# Replace CRLF with LF
text = text.replace("\r\n", "\n")
# Write back
p.write_text(text, encoding="utf-8")
print("Dosya temizlendi. Boyut:", len(text), "bayt")

# Check for any remaining BOM
remaining_bom = text.count("\ufeff")
print("Kalan BOM:", remaining_bom)
if remaining_bom > 0:
    text = text.replace("\ufeff", "")
    p.write_text(text, encoding="utf-8")
    print("BOM kaldırıldı. Yeni boyut:", len(text), "bayt")

# Verify syntax
import py_compile

try:
    py_compile.compile(str(p), doraise=True)
    print("Syntax OK")
except py_compile.PyCompileError as e:
    print("Syntax error:", e)
