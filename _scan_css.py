import re, glob, collections, sys

# 1) CSS syntax saglamasi: {} dengesi
css = open('frontend/static/css/style.css', encoding='utf-8').read()
depth = 0
line = 1
for i, ch in enumerate(css):
    if ch == '\n':
        line += 1
    if ch == '{':
        depth += 1
    elif ch == '}':
        depth -= 1
        if depth < 0:
            print(f'ERROR: Fazla "}}" yaklasik satir {line}')
            sys.exit(1)
if depth != 0:
    print(f'ERROR: Acik kalan "{{" sayisi: {depth}')
    sys.exit(1)
print(f'CSS sentaks OK. {len(css.splitlines())} satir, {len(css)} karakter')

# 2) Template class kapsam analizi
c = collections.Counter()
for f in glob.glob('frontend/templates/*.html'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.findall(r'class=["\']([^"\']*)["\']', t):
        for cls in m.split():
            if cls and not cls.startswith('${'):
                c[cls] += 1
css_classes = set(re.findall(r'\.([a-zA-Z][a-zA-Z0-9_-]*)', css))
still_missing = []
for k, v in sorted(c.items(), key=lambda x: -x[1]):
    if k not in css_classes and not k.startswith('${') and k not in ('?',):
        still_missing.append((k, v))
print()
print(f'=== HALEN CSS\'DE OLMAYAN KULLANILAN CLASS LAR ({len(still_missing)}) ===')
for k, v in still_missing:
    print(f'{v:4d}  {k}')
import re, glob, collections

c = collections.Counter()
for f in glob.glob('frontend/templates/*.html'):
    t = open(f, encoding='utf-8', errors='ignore').read()
    for m in re.findall(r'class=["\']([^"\']*)["\']', t):
        for cls in m.split():
            c[cls] += 1

css = open('frontend/static/css/style.css', encoding='utf-8').read()
css_classes = set(re.findall(r'\.([a-zA-Z][a-zA-Z0-9_-]*)', css))

print('=== TEMPLATE CLASS KULLANIMI (ilk 260) ===')
for k, v in sorted(c.items(), key=lambda x: -x[1])[:260]:
    flag = '  <-- CSS YOK!' if k not in css_classes else ''
    print(f'{v:4d}  {k}{flag}')

missing = [k for k, v in c.items() if k not in css_classes and not re.match(r'^(btn|badge|d-|flex|align-|justify-|gap-|p-|m-|mt-|mb-|w-|h-|text-|shadow-|rounded|sensor-|device-|valve-|weather-|farm-|card|modal-|toast-|loading-|stat-)', k)]
print()
print('=== MUHTEMEL EKSIK CUSTOM CLASS LAR ===')
for k in sorted(missing):
    print(k)