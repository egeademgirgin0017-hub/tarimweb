# ==========================================
# TOPRAK Tarım Platformu — Production Image
# Multi-stage build ile optimize edilmiştir
# Hedef: ~500MB (legacy 1.2GB → optimize)
# ==========================================

# ---- Stage 1: Builder ----
FROM python:3.14-slim@sha256:caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2 AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Hash-pinned lock kopyala → supply-chain butunlugu (--require-hashes)
COPY requirements.lock .


# Bağımlılıkları builder stage'de sistem genelinde kur (USER appuser ile uyumlu;
# --user kurulumu /root/.local'a gider ve appuser okuyamaz -> gunicorn Permission denied)
# --require-hashes: sadece lock'taki sha256'larla dogrulanmis dosyalar kurulur
RUN pip install --no-cache-dir --require-hashes -r requirements.lock

# ---- Stage 2: Runtime (Minimal) ----
FROM python:3.14-slim@sha256:caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Builder stage'den sistem geneli site-packages + bin'ı kopyala
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Sadece production gerekli dosyaları kopyala
COPY app ./app
COPY run_server.py .
COPY wsgi.py .
COPY docker/gunicorn.conf.py .
COPY scripts ./scripts

# Frontend static dosyaları (CSS/JS build output) + Jinja template'ler
# (template'ler yoksa dashboard/login 500 TemplateNotFound verir)
COPY frontend/static ./frontend/static
COPY frontend/templates ./frontend/templates
# Mobil PWA (/mobile) ve AI dashboard modulu ai_dashboard_bp icin gerekli
COPY mobile ./mobile
COPY ai ./ai

# Kullanıcı oluştur (güvenlik — root değil)
RUN useradd --create-home appuser && chown -R appuser:appuser /app \
    && chmod -R 750 /app

USER appuser

# Health check endpoint (port 8000)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')" || exit 1

EXPOSE 8000

# Gunicorn ile production mode
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]
