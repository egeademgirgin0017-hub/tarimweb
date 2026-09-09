"""
Request Logging Middleware - Tüm istekleri loglar.
"""

import logging
import time
from flask import request, g

logger = logging.getLogger(__name__)


def init_middleware(app):
    """Middleware'leri Flask app'e kaydet."""
    
    @app.before_request
    def before_request():
        """İstek başlangıcında zamanı kaydet."""
        g.start_time = time.time()
    
    @app.after_request
    def after_request(response):
        """İstek sonunda logla."""
        duration = time.time() - g.get("start_time", time.time())
        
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
        }
        
        # Yavaş isikleri uyar (500ms üzeri)
        if duration > 0.5:
            logger.warning("Slow request: %(method)s %(path)s took %(duration_ms)sms", log_data)
        else:
            logger.info("%(method)s %(path)s -> %(status)s (%(duration_ms)sms)", log_data)
        
        return response
