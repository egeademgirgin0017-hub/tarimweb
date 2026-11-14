"""
Gunicorn configuration for production
"""

import os

# Server socket
# Port kontratı: ÜRETİMDE 8000 (nginx upstream api:8000, docker-compose GUNICORN_BIND=0.0.0.0:8000,
# Dockerfile EXPOSE 8000 — hepsi aynı olmalı). YEREL GELİŞTİRME için varsayılan 8090
# (tek entry-point: gunicorn -c docker/gunicorn.conf.py wsgi:app), prod'de compose env ile override edilir.
bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
backlog = 2048

# Worker processes
# NOT: Flask-SocketIO event'leri worker'lar arasi paylasilamaz
# (message_queue tanimli degil) -> worker sayisi 1 kalmali,
# yatay olceklenme threads ile yapilir.
workers = int(os.getenv("GUNICORN_WORKERS", "1"))
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "gthread")
worker_connections = int(os.getenv("GUNICORN_WORKER_CONNECTIONS", "1000"))
threads = int(os.getenv("GUNICORN_THREADS", "16"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# Logging
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Process naming
proc_name = "tarimplatform"

# Server mechanics
# NOT: preload, SocketIO server state'inin fork oncesi init edilmesine
# yol actigi icin kapali tutulur.
preload_app = False
reload = os.getenv("GUNICORN_RELOAD", "false").lower() == "true"

# SSL (handled by Nginx, but configurable here)
forwarded_allow_ips = "*"
secure_scheme_headers = {
    "X-FORWARDED-PROTOCOL": "ssl",
    "X-FORWARDED-PROTO": "https",
    "X-FORWARDED-SSL": "on",
}

# Limit request line and field size for security
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190


# Server hooks
def on_starting(server):
    """Called just before the master process is initialized."""
    pass


def on_reload(server):
    """Called when receiving a SIGHUP signal."""
    pass


def when_ready(server):
    """Called just after the server is started."""
    pass


def worker_int(worker):
    """Called when a worker receives a SIGINT or SIGQUIT."""
    pass


def worker_abort(worker):
    """Called when a worker receives a SIGABRT."""
    pass


def on_exit(server):
    """Called just before exiting Gunicorn."""
    pass


def post_fork(server, worker):
    """Called just after a worker has been forked."""
    server.log.info("Worker spawned (pid: %s)", worker.pid)


def pre_exec(server):
    """Called just before a new master process is forked."""
    server.log.info("Forked child, re-executing.")


def pre_request(worker, req):
    """Called just before a worker processes the request."""
    worker.log.debug("%s %s", req.method, req.uri)


def post_request(worker, req, environ, resp):
    """Called after a worker processes the request."""
    pass
