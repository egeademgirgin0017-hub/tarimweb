"""
API Changelog Servisi
======================
Değişiklik günlüğü.
"""

from flask import Blueprint
from flask import jsonify

changelog_bp = Blueprint("changelog", __name__, url_prefix="/api/changelog")


@changelog_bp.route("", methods=["GET"])
def get_changelog():
    """Değişiklik günlüğü."""
    changelog = [
        {
            "version": "3.0.0",
            "date": "2026-09-11",
            "changes": [
                "AI/ML entegrasyonu",
                "IoT cihaz yönetimi",
                "Sulama optimizasyonu",
                "Karanlık mod desteği",
                "WebSocket gerçek zamanlı veri",
                "Comprehensive test suite",
            ],
        },
        {
            "version": "2.0.0",
            "date": "2026-08-15",
            "changes": [
                "Flask 3.1 yükseltmesi",
                "MongoDB entegrasyonu",
                "JWT kimlik doğrulama",
            ],
        },
        {
            "version": "1.0.0",
            "date": "2026-07-01",
            "changes": [
                "İlk sürüm",
                "Temel çiftlik yönetimi",
            ],
        },
    ]

    return jsonify({"changelog": changelog}), 200
