# ═══ ai/routes.py ═══
# Central AI Routes for TOPRAK Platformu
# Tüm AI blueprint'lar tek yerde kaydedilir

from flask import Blueprint

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

# ── Chat endpoint'ini kaydet ──
from ai.api.chat import chat_bp

ai_bp.register_blueprint(chat_bp, url_prefix="/chat")

# ── Dashboard endpoint'i (isteğe bağlı) ──
try:
    from ai.api.dashboard import dashboard_bp as ai_dashboard_bp

    ai_bp.register_blueprint(ai_dashboard_bp, url_prefix="/dashboard")
except (ImportError, AttributeError) as exc:
    import logging

    logging.getLogger(__name__).warning("AI Dashboard blueprint kaydedilemedi: %s", exc)

# ── Verim Tahmini endpoint'i (isteğe bağlı) ──
try:
    from ai.api.yield_prediction import yield_prediction_bp as ai_yield_bp

    ai_bp.register_blueprint(ai_yield_bp, url_prefix="/yield-prediction")
except (ImportError, AttributeError) as exc:
    import logging

    logging.getLogger(__name__).warning(
        "AI Yield Prediction blueprint kaydedilemedi: %s", exc
    )

# ── AI Bildirim Merkezi endpoint'i (isteğe bağlı) ──
try:
    from ai.api.notifications import notifications_bp as ai_notifications_bp

    ai_bp.register_blueprint(ai_notifications_bp, url_prefix="/notifications")
except (ImportError, AttributeError) as exc:
    import logging

    logging.getLogger(__name__).warning(
        "AI Bildirim Merkezi blueprint kaydedilemedi: %s", exc
    )

__all__ = ["ai_bp"]
