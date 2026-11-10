"""TOPRAK - Items API"""

from flask import Blueprint, request, jsonify

items_bp = Blueprint("items", __name__, url_prefix="/api/v1/items")

# In-memory storage (production'da veritabanı kullanılmalı)
_items = []


@items_bp.route("", methods=["GET"])
def get_items():
    """Tüm items listesini döndürür."""
    return jsonify({
        "success": True,
        "items": _items,
        "count": len(_items)
    })


@items_bp.route("", methods=["POST"])
def add_item():
    """Yeni item ekler."""
    data = request.get_json(force=True) or {}

    if data is None or "name" not in data or not data["name"]:
        return jsonify({
            "success": False,
            "error": "Name field is required and cannot be empty"
        }), 400

    item = {
        "id": len(_items) + 1,
        "name": data.get("name", "")
    }
    _items.append(item)

    return jsonify({
        "success": True,
        "item": item
    }), 201