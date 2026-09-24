"""
Push yardımcı fonksiyonları (Web Push / VAPID).
==============================================

`_payload_from` ve `_send_one` buradan import edilir; hem push route'ları
hem de IoT anomali bildirim servisi tarafından kullanılır. Ayrı modülde
tutulması, blueprint döngüsü olmadan bu helper'ların testlerde kolayca
mock edilebilmesini sağlar.
"""

import importlib
import logging
from datetime import UTC
from datetime import datetime
from types import ModuleType

from flask import current_app
from pymongo.errors import PyMongoError

from app.database import db


class _PyWebPushUnavailableError(Exception):
    """Fallback tip; yalnizca pywebpush kurulu degilken kullanilir."""


_pywebpush: ModuleType | None
try:  # Modül seviyesinde import: testlerde mock edilebilir.
    _pywebpush = importlib.import_module("pywebpush")
except ImportError:  # pragma: no cover - paket yoksa servis degrade olur
    _pywebpush = None

if _pywebpush is None:
    webpush = None
    _web_push_error: type[Exception] = _PyWebPushUnavailableError
else:
    webpush = _pywebpush.webpush
    _web_push_error = _pywebpush.WebPushException


logger = logging.getLogger("app.push.utils")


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
    except _web_push_error as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            # Abonelik geçersiz — temizle.
            try:
                db.push_subscriptions.delete_one({"_id": sub_doc.get("_id")})
                logger.info("Geçersiz abonelik temizlendi: %s", endpoint[:60])
            except PyMongoError as cleanup_exc:
                logger.error("Geçersiz abonelik temizlenemedi: %s", cleanup_exc)
        else:
            logger.error("Push hatası (%s): %s", endpoint[:60], exc)
        return False
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        logger.error("Push hatası (%s): %s", endpoint[:60], exc)
        return False
