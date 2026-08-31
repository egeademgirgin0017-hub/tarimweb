# ------------------------------------------------------------------
# TOPRAK — Gunicorn üretim yapılandırması (eventlet + WebSocket)
# Kullanım: gunicorn -c docker/gunicorn.conf.py wsgi:app
# ------------------------------------------------------------------
import multiprocessing
import os

bind = "0.0.0.0:" + os.getenv("PORT", "5000")

# eventlet → binlerce eşzamanlı WebSocket bağlantısı tek worker'da
# çalışabilir; Redis mesaj kuyruğu ile çoklu worker ölçeklenir.
worker_class = "eventlet"

# 4 vCPU ARM (Oracle Always Free) için varsayılan: cpu*2+1
workers = int(os.getenv("GUNICORN_WORKERS", str(multiprocessing.cpu_count() * 2 + 1)))

worker_connections = int(os.getenv("GUNICORN_WORKER_CONNECTIONS", "1000"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
keepalive = 5
graceful_timeout = 30

# Loglar stdout/stderr'a → docker logs ile izlenir
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")

# Uzun ömürlü worker'lar bellek sızıntısına karşı periyodik yeniden başlasın
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "10000"))
max_requests_jitter = int(os.getenv("GUNICORN_MAX_REQUESTS_JITTER", "500"))

