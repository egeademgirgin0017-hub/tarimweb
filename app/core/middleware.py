"""
Request Logging Middleware - Tüm istekleri loglar.

Correlation ID her istekte otomatik oluşturulur (veya X-Correlation-ID header'dan okunur).
Tüm log mesajları bu ID ile ilişkilendirilir — distributed trace için temel.
"""

import logging
import time
import uuid

from flask import g
from flask import jsonify
from flask import request

from app.services.feature_flags import feature_flags

logger = logging.getLogger(__name__)


def init_middleware(app):
    """Middleware'leri Flask app'e kaydet."""

    @app.before_request
    def before_request():
        """İstek başlangıcında zamanı ve correlation ID kaydet."""
        g.start_time = time.time()
        # Mevcut correlation ID'yi header'dan oku, yoksa oluştur
        g.correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))

        # ── Özellik kill-switch (Faz 2) ──────────────────────────────
        # Bir alt sistem yönetici tarafından (veya otomatik) kapatıldıysa
        # istek BURADA kesilir. Amaç: hatalı bir bileşen yüzünden tüm
        # platformun durması yerine yalnız o bileşenin devre dışı kalması.
        # Kontrol/sağlık yolları ve kritik bileşenler engellenmez
        # (bkz. feature_flags.ALWAYS_ALLOWED_PREFIXES).
        blocked = feature_flags.blocking_feature_for_path(request.path)
        if blocked:
            logger.warning(
                "Kapali ozellik nedeniyle istek reddedildi: %s %s (feature=%s)",
                request.method,
                request.path,
                blocked,
            )
            return (
                jsonify(
                    {
                        "error": (
                            "Bu özellik geçici olarak devre dışı bırakıldı. "
                            "Sistemin geri kalanı çalışmaya devam ediyor."
                        ),
                        "code": "feature_disabled",
                        "feature": blocked,
                    }
                ),
                503,
                {"Retry-After": "60"},
            )

    @app.after_request
    def after_request(response):
        """İstek sonunda logla + correlation ID header ekle."""
        duration = time.time() - g.get("start_time", time.time())

        # Response'a correlation ID ekle (client'ın sorumluluk alması için)
        response.headers["X-Correlation-ID"] = g.correlation_id

        # Skip health check endpoints (çok fazla log oluyor)
        if request.path in ("/health", "/health/detailed", "/metrics"):
            return response

        log_data = {
            "method": request.method,
            "path": request.path,
            "status": response.status_code,
            "duration_ms": round(duration * 1000, 2),
            "ip": request.remote_addr,
            "user_agent": request.headers.get("User-Agent", "")[:100],
            "correlation_id": g.correlation_id,
        }

        # Yavaş istekleri uyar (500ms üzeri)
        if duration > 0.5:
            logger.warning(
                "Slow request: %(method)s %(path)s took %(duration_ms)sms [cid=%(correlation_id)s]",
                log_data,
            )
        else:
            logger.info(
                "%(method)s %(path)s -> %(status)s (%(duration_ms)sms) [cid=%(correlation_id)s]",
                log_data,
            )

        return response


# ── Correlation ID context variable (thread-safe context var) ───────────────
# Uygulama genelinde log mesajlarına otomatik eklenecek correlation ID.
# logging.Filter ile Formatter'a enjekte edilir.

from contextvars import ContextVar  # noqa: E402

correlation_context: ContextVar[str] = ContextVar("correlation_id", default="")


class CorrelationIdFilter(logging.Filter):
    """Her log record'a correlation_id ekler (context var'dan)."""

    def filter(self, record):
        record.correlation_id = correlation_context.get("")
        return True
