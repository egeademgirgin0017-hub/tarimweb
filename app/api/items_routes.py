"""TOPRAK - Items API"""

import threading

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required

items_bp = Blueprint("items", __name__, url_prefix="/api/v1/items")

# In-memory storage (production'da veritabanı kullanılmalı)
_items: list[dict] = []
_items_lock = threading.Lock()
_next_item_id = 1


@items_bp.route("", methods=["GET"])
@user_auth_required
def get_items():
    """Tüm items listesini döndürür."""
    with _items_lock:
        items = list(_items)
    return jsonify({"success": True, "items": items, "count": len(items)})


@items_bp.route("", methods=["POST"])
@user_auth_required
def add_item():
    """Yeni item ekler."""
    global _next_item_id

    data = request.get_json(silent=True) or {}

    if data is None or "name" not in data or not data["name"]:
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Name field is required and cannot be empty",
                }
            ),
            400,
        )

    with _items_lock:
        if len(_items) >= 1000:
            return (
                jsonify({"success": False, "error": "Item limiti (1000) asildi"}),
                429,
            )

        item = {"id": _next_item_id, "name": data.get("name", "")}
        _next_item_id += 1
        _items.append(item)

    return jsonify({"success": True, "item": item}), 201
