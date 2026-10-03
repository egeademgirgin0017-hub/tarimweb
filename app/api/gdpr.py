"""
GDPR Compliance - Veri indirme, hesap silme, gizlilik hakları.
"""

import logging
from datetime import UTC
from datetime import datetime

from bson import ObjectId
from flask import Blueprint
from flask import current_app
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app import limiter
from app.core.auth import token_required
from app.database import db
from app.schemas.response import error_response
from app.schemas.response import success_response

logger = logging.getLogger(__name__)

gdpr_bp = Blueprint("gdpr", __name__, url_prefix="/api/gdpr")


@gdpr_bp.route("/export", methods=["GET"])
@token_required
@limiter.limit("3 per day")
def export_user_data():
    """Kullanıcı tüm verilerini dışa aktar (GDPR - Veri taşınabilirliği)."""
    from flask import g

    user = g.current_user
    user_id = ObjectId(user["_id"])
    user_id_str = str(user_id)
    export_limit = int(request.args.get("limit", 5000))

    def _dump(
        coll, query, limit=None, strip_fields=("device_token", "device_token_hash")
    ):
        out = []
        cursor = coll.find(query)
        if limit:
            cursor = cursor.limit(limit)
        for doc in cursor:
            doc["_id"] = str(doc["_id"])
            for f in strip_fields:
                doc.pop(f, None)
            out.append(doc)
        return out

    export_data = {
        "export_info": {
            "exported_at": datetime.now(UTC).isoformat(),
            "format_version": "1.1",
            "truncated": {},
        },
        "user_profile": {
            "name": user.get("name"),
            "email": user.get("email"),
            "role": user.get("role"),
            "created_at": str(user.get("created_at", "")),
            "preferences": user.get("preferences", {}),
        },
        "farms": _dump(db.farms, {"user_id": user_id}, export_limit),
        "devices": _dump(db.devices, {"user_id": user_id}, export_limit),
        "sensor_readings": _dump(
            db.sensor_readings, {"metadata.user_id": user_id_str}, export_limit
        ),
        "sensor_data": _dump(db.sensor_data, {"user_id": user_id_str}, export_limit),
        "notifications": _dump(db.notifications, {"user_id": user_id}, export_limit),
        "irrigation_logs": _dump(
            db.irrigation_logs, {"user_id": user_id}, export_limit
        ),
        "irrigation_schedules": _dump(
            db.irrigation_schedules, {"user_id": user_id}, export_limit
        ),
        "reports": _dump(db.reports, {"user_id": user_id}, export_limit),
        "images": _dump(db.images, {"user_id": user_id}, export_limit),
    }
    # Kesilme bilgisi: limit dolduysa kullanıcı eksik veri aldığını bilsin
    for key in ("sensor_readings", "notifications", "reports", "images"):
        export_data["export_info"]["truncated"][key] = (
            len(export_data[key]) >= export_limit
        )

    return jsonify(export_data)


@gdpr_bp.route("/delete-account", methods=["DELETE"])
@token_required
@limiter.limit("1 per day")
def delete_account():
    """Hesabı ve tüm verileri kalıcı olarak sil (GDPR - Unutma hakkı)."""
    from flask import g

    user = g.current_user
    user_id = ObjectId(user["_id"])

    # Doğrulama için şifre/tekrar auth iste
    data = request.get_json(silent=True) or {}
    confirmation = data.get("confirmation", "")

    if confirmation != "DELETE_MY_ACCOUNT":
        return error_response(
            "Onay gerekiyor. {'confirmation': 'DELETE_MY_ACCOUNT'} gönderin.",
            400,
        )

    # Tüm verileri sil (kullanıcıya ait her koleksiyon — artık veri bırakma)
    user_id_str = str(user_id)
    collections_to_clean = [
        ("farms", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("devices", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("fields", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("crops", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("irrigation", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("irrigation_logs", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("irrigation_schedules", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("irrigation_commands", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("notifications", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("sensor_readings", [{"metadata.user_id": user_id_str}]),
        ("sensor_data", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("audit_logs", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("api_logs", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("device_logs", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("device_commands", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("push_subscriptions", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("images", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("reports", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("search_history", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("weather_cache", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("ml_predictions", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("ai_predictions", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("sessions", [{"user_id": user_id}, {"user_id": user_id_str}]),
        ("email_tokens", [{"user_id": user_id_str}]),
        ("heartbeats", [{"user_id": user_id}, {"user_id": user_id_str}]),
    ]

    deleted_counts = {}
    for collection_name, queries in collections_to_clean:
        total = 0
        for query in queries:
            try:
                result = db[collection_name].delete_many(query)
                total += result.deleted_count
            except PyMongoError as e:
                logger.warning("GDPR silme hatasi (%s): %s", collection_name, e)
                continue
        deleted_counts[collection_name] = total

    # Kullanıcıyı sil
    db.users.delete_one({"_id": user_id})

    return success_response(
        message="Hesabınız ve tüm verileriniz kalıcı olarak silindi.",
        data={"deleted_records": deleted_counts},
    )


@gdpr_bp.route("/privacy-policy", methods=["GET"])
@limiter.exempt
def privacy_policy():
    """Gizlilik politikası."""
    return success_response(
        data={
            "version": "1.0",
            "last_updated": "2026-09-09",
            "data_collected": [
                "Ad, e-posta (kimlik doğrulama)",
                "Çiftlik ve tarla verileri",
                "Sensör okumaları (IoT cihazlardan)",
                "Kullanım logları (güvenlik için)",
            ],
            "data_usage": [
                "Hizmet sunumu",
                "Tarım analizi ve tahmin",
                "Bildirim gönderme",
            ],
            "your_rights": [
                "Veri indirme (/api/gdpr/export)",
                "Hesap silme (/api/gdpr/delete-account)",
                "Veri düzeltme (PUT /api/users/me)",
            ],
            # KVKK/GDPR: veri sorumlusunun iletisim adresi aciklanmak
            # zorundadir. Bos birakildiginda "KVKK iletisim adresi zorunlu"
            # sartini kullanan kullanicilar belgelenemiyordu.
            "contact_email": current_app.config.get(
                "ALERT_EMAIL", "egeademgirgin0017@gmail.com"
            ),
        }
    )
