# TOPRAK — Flask API konteyner imajı (ÜRETİM)
# Gunicorn + eventlet worker'lar ile çoklu kullanıcı desteği
FROM python:3.12-slim

WORKDIR /app

# Bağımlılıkları önce kopyala (layer cache'i korur)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Uygulama kodunu kopyala
COPY app ./app
COPY frontend ./frontend
COPY mobile ./mobile
COPY wsgi.py .
COPY docker/gunicorn.conf.py ./gunicorn.conf.py

# Gizli değerler (SECRET_KEY vb.) konteynere GİRMEZ —
# çalışma anında ortam değişkeni / docker-compose.prod.yml ile verilir.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Non-root kullanıcı ile çalıştır (güvenlik)
RUN useradd --create-home toprak \
    && chown -R toprak:toprak /app
USER toprak

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=4)" || exit 1

CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi:app"]