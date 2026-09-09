import requests

B = 'http://localhost:8090'
H = {'ngrok-skip-browser-warning': 'true'}

pages = [
    '/admin/login',
    '/admin',
    '/admin/dashboard',
    '/admin/users',
    '/admin/farms',
    '/admin/devices',
    '/admin/analytics',
    '/admin/backup',
    '/admin/logout',
    '/health',
]

for p in pages:
    try:
        r = requests.get(B + p, headers=H, timeout=15, allow_redirects=False)
        loc = r.headers.get('Location', '')
        print(f'{p:25s} -> {r.status_code} {loc}')
    except Exception as e:
        print(f'{p:25s} -> HATA: {e}')
