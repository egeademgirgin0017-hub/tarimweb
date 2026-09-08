"""Endpoint ve modül kontrol scripti."""

import sys

sys.path.insert(0, ".")

from app import create_app

app = create_app()

print("=" * 60)
print("TOPRAK PLATFORM - PROJE DURUM RAPORU")
print("=" * 60)

# Blueprint'ler
print("\n[BLUEPRINTLER] - {} adet".format(len(app.blueprints)))
for bp_name in sorted(app.blueprints.keys()):
    print("  - {}".format(bp_name))

# Endpoint'ler
rules = list(app.url_map.iter_rules())
print("\n[ENDPOINTLER] - {} adet".format(len(rules)))

# Blueprint'a göre grupla
bp_endpoints = {}
for rule in rules:
    parts = rule.endpoint.split(".")
    if len(parts) > 1:
        bp = parts[0]
        if bp not in bp_endpoints:
            bp_endpoints[bp] = []
        methods = ",".join(rule.methods - {"HEAD", "OPTIONS"})
        bp_endpoints[bp].append("{} {}".format(methods, rule.rule))

print("\n[ENDPOINT DETAYLARI]")
for bp, eps in sorted(bp_endpoints.items()):
    print("\n  {} ({} endpoint):".format(bp, len(eps)))
    for ep in eps[:5]:
        print("    {}".format(ep))
    if len(eps) > 5:
        print("    ... ve {} daha".format(len(eps) - 5))

# Eksik modüller kontrol
print("\n[KONTROL]")
expected_modules = [
    "authentication",
    "users",
    "farms",
    "fields",
    "crops",
    "sensors",
    "irrigation",
    "weather",
    "devices",
    "iot",
    "notifications",
    "analytics",
    "reports",
    "images",
    "search",
    "compare",
    "map",
    "export",
    "push",
    "automation",
    "admin",
    "excel_export",
]

existing = [bp.lower() for bp in app.blueprints.keys()]
missing = [m for m in expected_modules if m not in existing]

if missing:
    print("\n  Eksik moduller: {}".format(", ".join(missing)))
else:
    print("\n  Tum moduller mevcut!")

print("\n" + "=" * 60)
print("Durum: AKTIF")
print("=" * 60)
