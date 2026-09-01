#!/usr/bin/env python
"""Check and fix the notifications.py file."""

filepath = "app/services/notifications.py"

with open(filepath, "r", encoding="utf-8") as f:
    lines = f.readlines()

print("Current state around lines 175-215:")
for i, line in enumerate(lines[174:215], start=175):
    print(f"{i}: {repr(line)}")
