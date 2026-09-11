"""
Utilities Routes
================
Genel yardımcı endpoint'ler.
"""

from flask import Blueprint, jsonify, request
from datetime import datetime

utilities_bp = Blueprint("utilities", __name__, url_prefix="/api/utils")


@utilities_bp.route("/time", methods=["GET"])
def server_time():
    """Sunucu zamanını döndür."""
    return jsonify({
        "utc": datetime.utcnow().isoformat(),
        "timestamp": datetime.utcnow().timestamp()
    })


@utilities_bp.route("/health/detailed", methods=["GET"])
def detailed_health():
    """Detaylı sistem durumu."""
    import psutil
    
    return jsonify({
        "cpu_percent": psutil.cpu_percent(),
        "memory_percent": psutil.virtual_memory().percent,
        "disk_percent": psutil.disk_usage('/').percent,
        "boot_time": datetime.fromtimestamp(psutil.boot_time()).isoformat()
    })


@utilities_bp.route("/echo", methods=["POST"])
def echo():
    """Test endpoint'i - gelen veriyi geri döndür."""
    data = request.get_json()
    return jsonify({
        "echo": data,
        "timestamp": datetime.utcnow().isoformat()
    })
