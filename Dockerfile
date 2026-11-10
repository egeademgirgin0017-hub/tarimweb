# =============================================================================
# Tarım Platformu - Dockerfile (prod ile hizalı)
# Multi-stage build; giriş noktası: gunicorn + wsgi:app
# =============================================================================

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY requirements.lock .

RUN pip install --no-cache-dir --require-hashes -r requirements.lock

# =============================================================================
FROM python:3.12-slim AS production

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_ENV=production

WORKDIR /app

COPY --from=builder /usr/local /usr/local

COPY app/ ./app/
COPY frontend/ ./frontend/
COPY mobile/ ./mobile/
COPY ai/ ./ai/
COPY scripts/ ./scripts/
COPY wsgi.py .
COPY docker/gunicorn.conf.py ./docker/

RUN groupadd -r appuser && useradd -r -g appuser appuser \
    && chown -R appuser:appuser /app \
    && chmod -R 750 /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["gunicorn", "-c", "docker/gunicorn.conf.py", "wsgi:app"]
