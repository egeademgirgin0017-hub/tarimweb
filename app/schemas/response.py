"""
API Response Standardization - Tüm API yanıtları için tutarlı format.
"""

from flask import jsonify


def success_response(data=None, message="İşlem başarılı", status_code=200, meta=None):
    """Başarılı yanıt formatı."""
    response = {
        "success": True,
        "message": message,
        "data": data,
    }
    if meta:
        response["meta"] = meta
    return jsonify(response), status_code


def error_response(message="Bir hata oluştu", status_code=400, errors=None):
    """Hata yanıt formatı."""
    response = {
        "success": False,
        "message": message,
        # Frontend ve bazi istemciler `error` anahtarini okur; `message`
        # geriye donuk uyumluluk icin korunur.
        "error": message,
    }
    if errors:
        response["errors"] = errors
    return jsonify(response), status_code


def paginated_response(items, total, page, per_page, message="Veriler getirildi"):
    """Sayfalandırılmış yanıt formatı."""
    return (
        jsonify(
            {
                "success": True,
                "message": message,
                "data": items,
                "meta": {
                    "total": total,
                    "page": page,
                    "per_page": per_page,
                    "total_pages": (total + per_page - 1) // per_page,
                },
            }
        ),
        200,
    )
