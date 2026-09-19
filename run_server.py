"""
TOPRAK - Server Entry Point
Flask + SocketIO (WebSocket) sunucusunu başlatır.

Kullanim:
    python run_server.py                # varsayilan port 8090 (FLASK_PORT)
    python run_server.py --port 5000    # ozel port
"""

import os
import sys

from app import create_app
from app.services.websocket import socketio

app = create_app()

if __name__ == "__main__":
    # --port <N> ya da --port=<N> destekle; FLASK_PORT env ile de ayarlanabilir
    port = int(os.getenv("FLASK_PORT", "8090"))
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--port" and i + 1 < len(args):
            try:
                port = int(args[i + 1])
            except ValueError:
                pass
        elif arg.startswith("--port="):
            try:
                port = int(arg.split("=", 1)[1])
            except ValueError:
                pass

    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    host = os.getenv("FLASK_HOST", "0.0.0.0")

    print(f"TOPRAK sunucu baslatiliyor: http://{host}:{port} (WebSocket aktif)")
    # WebSocket destegi icin socketio.run kullan (app.run DEGIL!)
    socketio.run(
        app,
        host=host,
        port=port,
        debug=debug,
        allow_unsafe_werkzeug=True,
    )
