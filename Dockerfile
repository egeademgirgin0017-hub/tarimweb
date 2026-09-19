# TOPRAK Tarım Platformu — Production Image
# ==========================================
# Build:  docker build -t toprak-api .
# Run:    docker compose up -d

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Sadece requirements kopyalanır → layer cache ile yeniden build hızlanır
COPY requirements.txt .

# NOT: pip hatasi build'i BASARISIZ birakmali (maskelenmemeli)
RUN pip install --no-cache-dir -r requirements.txt

# Uygulama kodu
COPY app ./app
COPY frontend ./frontend
COPY mobile ./mobile
# ai/ ZORUNLU: app/routes.py ai.api.dashboard blueprint'ini import eder.
# Eksikse import try/except içinde sessizce başarısız olur ve AI endpoint'leri
# kayıt edilmez (404). Bkz. docker/Dockerfile.prod ile parite.
COPY ai ./ai
COPY run_server.py .
COPY wsgi.py .
COPY docker/gunicorn.conf.py .

# Root olarak çalıştırma
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8090

# WebSocket desteği için socketio.run (run_server.py içinde)
# gunicorn eventlet worker'a geçiş: FLASK_RUN_GUNICORN=true
# Gunicorn (gthread worker + single worker for Flask-SocketIO compatibility)
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]

