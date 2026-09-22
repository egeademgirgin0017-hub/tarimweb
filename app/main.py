import logging
import os

from app import create_app
from app.services.websocket import socketio

logger = logging.getLogger(__name__)

app = create_app()

if __name__ == "__main__":
    import sys

    # --port <N> ya da --port=<N> şeklinde komut satırı argümanını destekle (varsayılan: 5000)
    port = 5000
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

    logger.info("TOPRAK sunucu baslatiliyor: http://0.0.0.0:%s", port)
    # Debug modu yalnızca FLASK_DEBUG ile acilir (uretimde asla aktif olmamali).
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    socketio.run(
        app,
        debug=debug,
        host="0.0.0.0",  # nosec B104
        # gerekce: B104 - container icinde bilincli olarak tum arayuzlere bind
        port=port,
        allow_unsafe_werkzeug=debug,
    )
