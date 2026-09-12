"""
Push Bildirim Servisi (Web Push / VAPID)
=========================================
pywebpush tabanlı gerçek Web Push gönderimi.

Abonelikler `push_subscriptions` koleksiyonunda saklanır:
    { user_id, endpoint, keys: {p256dh, auth}, updated_at }

Gönderim akışı:
    1. Kullanıcının tüm abonelikleri listelenir.
    2. Her aboneliğe `webpush()` ile payload gönderilir.
    3. 404/410 ( Gone / InvalidSubscription ) yanıtlarında
       abonelik otomatik temizlenir.
"""

import logging
from datetime import UTC, datetime

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request

from app.core.security import user_auth_required
from app.database import db

try:  # Modül seviyesinde import: testlerde mock edilebilir.
    from pywebpush import WebPushException, webpush
except ImportError:  # pragma: no cover - paket yoksa servis degrade olur
    webpush = None
    WebPushException = Exception

logger = logging.getLogger("app.push.service")

push_service_bp = Blueprint("push_service", __name__, url_prefix="/api/push/service")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _payload_from(data: dict) -> str | None:
    """Gelen istekten JSON payload üret (title/body/url)."""
    if not data:
        return None
    import json as _json

    payload = {
        "title": data.get("title", "TOPRAK"),
        "body": data.get("body") or data.get("message", ""),
        "url": data.get("url", "/dashboard"),
        "ts": _now().isoformat(),
    }
    return _json.dumps(payload, ensure_ascii=False)


def _send_one(sub_doc: dict, payload: str | None) -> bool:
    """Tek aboneliğe gönder; başarısızsa aboneliği temizle."""
    if webpush is None:
        logger.warning("pywebpush kurulu değil, push atlanıyor")
        return False

    endpoint = sub_doc.get("endpoint", "")
    try:
        webpush(
            subscription_info={
                "endpoint": endpoint,
                "keys": sub_doc.get("keys", {}),
            },
            data=payload or "{}",
            vapid_private_key=current_app.config.get("VAPID_PRIVATE_KEY", ""),
            vapid_claims={
                "sub": current_app.config.get(
                    "VAPID_SUBJECT", "mailto:info@toprak.example"
                )
            },
        )
        return True
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            # Abonelik geçersiz — temizle.
            db.push_subscriptions.delete_one({"_id": sub_doc.get("_id")})
            logger.info("Geçersiz abonelik temizlendi: %s", endpoint[:60])
        else:
            logger.error("Push hatası (%s): %s", endpoint[:60], exc)
        return False
    except Exception:
        logger.exception("Beklenmeyen push hatası: %s", endpoint[:60])
        return False


@push_service_bp.route("/subscribe", methods=["POST"])
@user_auth_required
def subscribe():
    """Push bildirim aboneliği kaydet (endpoint + keys)."""
    data = request.get_json(silent=True) or {}
    if isinstance(data.get("subscription"), dict):
        data = data["subscription"]

    if not data or not data.get("endpoint"):
        return jsonify({"error": "endpoint gerekli"}), 400

    db.push_subscriptions.update_one(
        {"endpoint": data["endpoint"]},
        {
            "$set": {
                "user_id": ObjectId(request.user_id),
                "endpoint": data["endpoint"],
                "keys": data.get("keys", {}),
                "updated_at": _now(),
            },
            "$setOnInsert": {"created_at": _now()},
        },
        upsert=True,
    )
    return jsonify({"message": "Abonelik kaydedildi"}), 201


@push_service_bp.route("/unsubscribe", methods=["POST"])
@user_auth_required
def unsubscribe():
    """Push bildirim aboneliğini iptal et."""
    data = request.get_json(silent=True) or {}
    endpoint = data.get("endpoint", "")
    if not endpoint:
        return jsonify({"error": "endpoint gerekli"}), 400

    db.push_subscriptions.delete_one(
        {"user_id": ObjectId(request.user_id), "endpoint": endpoint}
    )
    return jsonify({"message": "Abonelik iptal edildi"}), 200


@push_service_bp.route("/send", methods=["POST"])
@user_auth_required
def send_push():
    """Giriş yapmış kullanıcıya Web Push gönder."""
    data = request.get_json(silent=True) or {}
    if not data.get("body") and not data.get("message"):
        return jsonify({"error": "body veya message gerekli"}), 400

    subscriptions = list(
        db.push_subscriptions.find({"user_id": ObjectId(request.user_id)})
    )
    if not subscriptions:
        return jsonify({"error": "Abonelik bulunamadı"}), 404

    payload = _payload_from(data)
    sent = sum(1 for sub in subscriptions if _send_one(sub, payload))

    return (
        jsonify({"message": f"{sent}/{len(subscriptions)} bildirim gönderildi"})
        if sent
        else (jsonify({"error": "Hiçbir bildirim gönderilemedi"}), 502)
    )


@push_service_bp.route("/vapid-public-key", methods=["GET"])
@user_auth_required
def get_vapid_public_key():
    """VAPID public key (frontend subscribe için)."""
    return jsonify({"publicKey": current_app.config.get("VAPID_PUBLIC_KEY", "")}), 200
