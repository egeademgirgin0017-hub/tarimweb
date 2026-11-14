from __future__ import annotations

import logging

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import PyMongoError

from ai import get_ai_service
from ai.services.assistant_tools import ToolError
from ai.services.chat_assistant import AssistantService
from ai.services.chat_history import clear_messages
from ai.services.chat_history import consume_purge_confirmation
from ai.services.chat_history import create_purge_confirmation
from ai.services.chat_history import list_messages
from ai.services.chat_history import save_message
from app import limiter
from app.core.security import user_auth_required

logger = logging.getLogger(__name__)

# Blueprint - Diğer AI blueprint'larıyla aynı pattern
chat_bp = Blueprint('ai_chat', __name__, url_prefix='/api/ai/chat')

_assistant = AssistantService()

_GENERIC_ERROR = (
    "AI asistani su anda yanit veremiyor (yapilandirma veya baglanti sorunu "
    "olabilir). Lutfen daha sonra tekrar deneyin."
)


def _payload():
    return request.get_json(silent=True) or {}


def _safe_save(user_id, role, content, tool=None):
    """Gecmis yazimi basarisiz olsa da sohbet yanitini bozma."""
    try:
        save_message(user_id, role, content, tool=tool)
    except (ToolError, PyMongoError) as exc:
        logger.warning("AI sohbet gecmisi yazilamadi: %s", type(exc).__name__)


def _legacy_chat(data):
    """Eski `/api/ai/chat/` davranisini korur (query type sozlesmesi)."""
    query_type = data.get("type", "general")
    user_query = data.get("query", "")

    if not user_query:
        return jsonify({"error": "Sorgu (query) gerekli"}), 400

    ai_service = get_ai_service(query_type)
    if ai_service is None:
        return jsonify({"error": "Desteklenmeyen sorgu tipi"}), 400

    try:
        result = ai_service.process_query(query_type, user_query)
        return jsonify(
            {
                "success": True,
                "type": query_type,
                "query": user_query,
                "result": result,
            }
        )
    except (ConnectionError, TimeoutError) as e:
        return jsonify({"success": False, "error": str(e)}), 500


@chat_bp.route('/', methods=['POST'])
@user_auth_required
@limiter.limit("30 per minute")
def ai_chat():
    data = _payload()
    if not data:
        return jsonify({'error': 'JSON body gerekli'}), 400

    # Eski istemciler `type` gonderiyorsa eski sozlesme korunur.
    query_type = data.get("type")
    if query_type is not None and query_type not in ("assistant", "chatbot"):
        return _legacy_chat(data)

    message = data.get("query", data.get("message", ""))
    tool = data.get("tool")
    params = data.get("params") or {}

    if tool is None and (not isinstance(message, str) or not message.strip()):
        return jsonify({"error": "Mesaj (query) gerekli"}), 400
    if not isinstance(message, str):
        return jsonify({"error": "Mesaj metin olmalidir"}), 400
    if len(message) > 2000:
        return jsonify({"error": "Mesaj en fazla 2000 karakter olabilir"}), 400
    if tool is not None and not isinstance(tool, str):
        return jsonify({"error": "tool metin olmalidir"}), 400
    if not isinstance(params, dict):
        return jsonify({"error": "params nesne olmalidir"}), 400

    try:
        result = _assistant.respond(
            request.user,
            message.strip(),
            tool=tool,
            params=params,
        )
    except ToolError as exc:
        return jsonify({"success": False, "error": str(exc)}), exc.status
    except PyMongoError as exc:
        logger.warning("AI chat veritabani hatasi: %s", exc)
        return jsonify({"success": False, "error": _GENERIC_ERROR}), 503

    user_id = str(request.user_id)
    if message.strip():
        _safe_save(user_id, "user", message)
    _safe_save(user_id, "assistant", result.get("reply"), result.get("tool"))

    return jsonify({"success": True, "type": "assistant", **result}), 200


@chat_bp.route('/confirm', methods=['POST'])
@user_auth_required
@limiter.limit("20 per minute")
def ai_chat_confirm():
    data = _payload()
    token = data.get("confirmation_token", data.get("token"))

    try:
        result = _assistant.execute_confirmed(request.user, token)
    except ToolError as exc:
        return jsonify({"success": False, "error": str(exc)}), exc.status
    except PyMongoError as exc:
        logger.warning("AI onay veritabani hatasi: %s", exc)
        return jsonify({"success": False, "error": _GENERIC_ERROR}), 503

    _safe_save(str(request.user_id), "assistant", result.get("reply"), result.get("tool"))
    return jsonify({"success": True, **result}), 200


@chat_bp.route('/history', methods=['GET'])
@user_auth_required
@limiter.limit("60 per minute")
def ai_chat_history():
    """Yalnizca oturum sahibinin son sohbet mesajlarini dondurur."""
    limit = request.args.get("limit", 50, type=int)
    if limit is None:
        limit = 50
    try:
        messages = list_messages(str(request.user_id), limit)
    except ToolError as exc:
        return jsonify({"success": False, "error": str(exc)}), exc.status
    except PyMongoError as exc:
        logger.warning("AI gecmis okuma hatasi: %s", exc)
        return jsonify({"success": False, "error": _GENERIC_ERROR}), 503
    return jsonify({"success": True, "messages": messages}), 200


@chat_bp.route('/history', methods=['DELETE'])
@user_auth_required
@limiter.limit("10 per minute")
def ai_chat_history_clear():
    """Iki adimli onaydan sonra yalnizca kullanicinin gecmisini siler."""
    data = _payload()
    token = data.get("confirmation_token", data.get("token"))
    user_id = str(request.user_id)

    try:
        if not token:
            token = create_purge_confirmation(user_id)
            summary = (
                "Tum sohbet gecmisiniz kalici olarak silinecek. "
                "Bu islem geri alinamaz."
            )
            return (
                jsonify(
                    {
                        "success": False,
                        "requires_confirmation": True,
                        "reply": (
                            "Sohbet gecmisi silinecek ve onayiniz gerekiyor: "
                            + summary
                        ),
                        "confirmation": {
                            "token": token,
                            "tool": "clear_chat_history",
                            "summary": summary,
                            "params": {},
                        },
                    }
                ),
                200,
            )
        consume_purge_confirmation(user_id, token)
        deleted = clear_messages(user_id)
    except ToolError as exc:
        return jsonify({"success": False, "error": str(exc)}), exc.status
    except PyMongoError as exc:
        logger.warning("AI gecmis silme hatasi: %s", exc)
        return jsonify({"success": False, "error": _GENERIC_ERROR}), 503

    return (
        jsonify(
            {
                "success": True,
                "deleted": deleted,
                "reply": f"Sohbet gecmisi temizlendi ({deleted} kayit).",
            }
        ),
        200,
    )
