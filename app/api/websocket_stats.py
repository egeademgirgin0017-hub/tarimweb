"""
WebSocket Stats Endpoint - Bağlantı ve mesaj istatistikleri.
"""

from flask import Blueprint, jsonify

from app import limiter
from app.core.auth import token_required
from app.schemas.response import success_response, error_response
from app.services.websocket import ws_stats, get_farm_subscribers

ws_stats_bp = Blueprint("ws_stats", __name__, url_prefix="/api/ws")


@ws_stats_bp.route("/stats", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def get_websocket_stats():
    """WebSocket bağlantı istatistikleri."""
    from flask import g
    user = g.current_user
    
    stats = ws_stats.get_stats()
    
    # Sadece admin kullanıcıları tüm istatistikleri görebilir
    if user.get("role") != "admin":
        stats = {
            "active_connections": stats.get("active_connections", 0),
            "your_subscriptions": len(get_farm_subscribers(str(user.get("_id", "")))),
        }
    
    return success_response(data=stats)


@ws_stats_bp.route("/health", methods=["GET"])
@limiter.exempt
def websocket_health():
    """WebSocket sağlık durumu."""
    from app.services.websocket import socketio
    
    ws_ready = socketio.server is not None
    
    return success_response(
        data={
            "websocket": "active" if ws_ready else "inactive",
            "transport": "polling+websocket",
        }
    )
