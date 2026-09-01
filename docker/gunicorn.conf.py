# TOPRAK - Gunicorn Configuration
import multiprocessing
import os

# Server socket
bind = "0.0.0.0:8000"
backlog = 2048

# Worker processes
workers = int(os.getenv("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1))
worker_class = "eventlet"
worker_connections = 1000
timeout = 120
keepalive = 5

# Logging
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info")
access_log_format = "%(h)s %(l)s %(u)s %(t)s \"%(r)s\" %(s)s %(b)s \"%(f)s\" \"%(a)s\""

# Process naming
proc_name = "toprak-api"

# Server mechanics
daemon = False
pidfile = None
umfd = 10240
tmp_upload_dir = None

# SSL (uncomment for HTTPS)
# keyfile = "/etc/ssl/private/toprak.key"
# certfile = "/etc/ssl/certs/toprak.crt"

# Security
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190
