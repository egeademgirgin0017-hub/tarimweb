"""TOPRAK — WSGI giriş noktası (üretim sunucusu için).

Gunicorn ile kullanım:
    gunicorn -c docker/gunicorn.conf.py wsgi:app

Not: Flask-SocketIO, Gunicorn'ın eventlet worker'ı ile birlikte çalışır;
WebSocket bağlantıları otomatik olarak yönetilir.
"""

from app import create_app

app = create_app()

# Gunicorn için WSGI callable
application = app
