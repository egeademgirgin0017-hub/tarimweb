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

if __name__ == "__main__":
    # Yerel geliştirme (gunicorn gerekmez; Windows dahil): python wsgi.py
    # Port FLASK_PORT env ile değişir (varsayılan 8090 — gunicorn.conf.py ile aynı kontrat).
    import os

    from app.services.websocket import socketio

    port = int(os.getenv("FLASK_PORT", "8090"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    print(f"TOPRAK sunucu baslatiliyor: http://0.0.0.0:{port} (WebSocket aktif)")
    socketio.run(
        app,
        host="0.0.0.0",  # nosec B104
        # gerekce: B104 - yerel gelistirmede tum arayuzlere bilincli bind (LAN testi)
        port=port,
        debug=debug,
        allow_unsafe_werkzeug=True,  # yerel dev sunucusu (localhost) calisabilsin
    )
