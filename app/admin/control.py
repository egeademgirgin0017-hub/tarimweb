"""Admin: Sistem Kontrol Merkezi API'si (/api/admin/control/*).

Özellik bayraklarını (kill-switch) listeler, açar/kapatır ve güvenli
modu yönetir. Tüm uçlar SADECE "yönetici" (en üst rol) yetkisi ister —
sıradan admin bile erişemez — ve her değişiklik denetim kaydına
(audit_logs) yazılır.

Bu uçlar `feature_flags.ALWAYS_ALLOWED_PREFIXES` sayesinde kill-switch
tarafından ASLA kapatılmaz — aksi halde yönetici kendini dışarıda
bırakıp sistemi bir daha açamazdı.
"""

import logging
from datetime import datetime
from datetime import timedelta

from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from app.admin import admin_bp
from app.admin.helpers import _require_yonetici
from app.core.security import user_auth_required
from app.database import db
from app.services.audit import AuditLogger
from app.services.feature_flags import feature_flags
from app.utilities import to_json_safe

logger = logging.getLogger(__name__)

LOG_ACTIONS = ("feature_flag.toggle", "feature_flag.safe_mode")


def _actor_id(user_id):
    """Denetim kaydı için yönetici kimliği (str)."""
    return str(user_id) if user_id else None


def _audit(action, user_id, details):
    """Denetim kaydı yaz; loglama hatası işlemi BOZMASIN."""
    try:
        AuditLogger.log(
            action=action,
            user_id=_actor_id(user_id),
            resource_type="feature_flag",
            resource_id=details.get("key"),
            details=details,
        )
    except (PyMongoError, AttributeError, TypeError, RuntimeError, ValueError) as exc:
        # Audit yan etkisi asla isteği düşürmemeli; geniş
        # `except Exception` bu projede yasak (bkz.
        # tests/test_error_boundaries.py).
        logger.warning("feature_flag denetim kaydi yazilamadi: %s", exc)


@admin_bp.route("/control/features", methods=["GET"])
@user_auth_required
def control_features():
    """Tüm özellik bayraklarını ve güvenli mod durumunu döndür."""
    if not _require_yonetici(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    features = feature_flags.describe()
    return jsonify(
        {
            "features": features,
            "safe_mode": feature_flags.safe_mode(),
            "stats": {
                "total": len(features),
                "enabled": sum(1 for f in features if f["enabled"]),
                "disabled": sum(1 for f in features if not f["enabled"]),
                "broken": sum(1 for f in features if f["broken"]),
            },
        }
    )


@admin_bp.route("/control/features/<key>", methods=["POST"])
@user_auth_required
def control_feature_set(key):
    """Tek bir bayrağı aç/kapat. Gövde: {"enabled": bool, "reason": str}."""
    if not _require_yonetici(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    body = request.get_json(silent=True) or {}
    if "enabled" not in body:
        return jsonify({"error": "'enabled' alanı zorunlu"}), 400

    reason = str(body.get("reason") or "")[:500]
    try:
        state = feature_flags.set_enabled(
            key,
            bool(body["enabled"]),
            reason=reason,
            actor=_actor_id(request.user_id),
        )
    except KeyError:
        return jsonify({"error": f"Bilinmeyen özellik: {key}"}), 404
    except ValueError as exc:
        # Kritik bileşenler kapatılamaz.
        return jsonify({"error": str(exc)}), 400

    _audit(
        "feature_flag.toggle",
        request.user_id,
        {"key": key, "enabled": bool(body["enabled"]), "reason": reason},
    )
    return jsonify(
        {
            "key": key,
            "enabled": bool(state.get("enabled", True)),
            "message": (
                "Özellik açıldı" if state.get("enabled") else "Özellik kapatıldı"
            ),
        }
    )


@admin_bp.route("/control/safe-mode", methods=["POST"])
@user_auth_required
def control_safe_mode():
    """Güvenli modu aç/kapat. Gövde: {"enabled": bool}."""
    if not _require_yonetici(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    body = request.get_json(silent=True) or {}
    if "enabled" not in body:
        return jsonify({"error": "'enabled' alanı zorunlu"}), 400

    sonuc = feature_flags.set_safe_mode(
        bool(body["enabled"]),
        actor=_actor_id(request.user_id),
    )
    _audit(
        "feature_flag.safe_mode",
        request.user_id,
        {"enabled": bool(body["enabled"]), "affected": len(sonuc["affected"])},
    )
    return jsonify(
        {
            "safe_mode": sonuc["safe_mode"],
            "affected": sonuc["affected"],
            "message": (
                "Güvenli mod açıldı; kritik olmayan bileşenler kapatıldı"
                if sonuc["safe_mode"]
                else "Güvenli mod kapatıldı; bileşenler yeniden açıldı"
            ),
        }
    )


@admin_bp.route("/control/log", methods=["GET"])
@user_auth_required
def control_log():
    """Son özellik değişikliklerini döndür (denetim kayıtlarından)."""
    if not _require_yonetici(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    try:
        limit = int(request.args.get("limit", 20))
    except (TypeError, ValueError):
        limit = 20
    limit = max(1, min(limit, 200))

    since = datetime.now() - timedelta(days=30)
    kayitlar = list(
        db.audit_logs.find(
            {"action": {"$in": list(LOG_ACTIONS)}, "timestamp": {"$gte": since}}
        )
        .sort("timestamp", -1)
        .limit(limit)
    )

    entries = []
    for kayit in kayitlar:
        detay = kayit.get("details") or {}
        ts = kayit.get("timestamp")
        entries.append(
            {
                "t": ts.strftime("%Y-%m-%d %H:%M") if isinstance(ts, datetime) else "",
                "key": detay.get("key")
                or (
                    "__safe_mode__" if "safe_mode" in str(kayit.get("action")) else "-"
                ),
                "action": kayit.get("action"),
                "enabled": detay.get("enabled"),
                "reason": detay.get("reason")
                or (
                    f"{detay.get('affected', 0)} bileşen etkilendi"
                    if "affected" in detay
                    else ""
                ),
                "by": str(kayit.get("user_id") or ""),
            }
        )
    return jsonify({"entries": to_json_safe(entries)})
