"""TOPRAK - Items API"""

from flask import Blueprint, request, jsonify

from app.core.security import user_auth_required

items_bp = Blueprint("items", __name__, url_prefix="/api/v1/items")

# In-memory storage (production'da veritabanı kullanılmalı)
_items = []


@items_bp.route("", methods=["GET"])
@user_auth_required
def get_items():
    """Tüm items listesini döndürür."""
    return jsonify({
        "success": True,
        "items": _items,
        "count": len(_items)
    })


@items_bp.route("", methods=["POST"])
@user_auth_required
def add_item():
    """Yeni item ekler."""
    data = request.get_json(silent=True) or {}

    if data is None or "name" not in data or not data["name"]:
        return jsonify({
            "success": False,
            "error": "Name field is required and cannot be empty"
        }), 400

    if len(_items) >= 1000:
        return jsonify({
            "success": False,
            "error": "Item limiti (1000) asildi"
        }), 429

    item = {
        "id": len(_items) + 1,
        "name": data.get("name", "")
    }
    _items.append(item)

    return jsonify({
        "success": True,
        "item": item
    }), 201