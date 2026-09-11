"""
Arama Rotaları
==============
"""

from flask import Blueprint, request, jsonify
from app.search.schemas import SearchQuerySchema

search_bp = Blueprint('search', __name__, url_prefix='/api/search')

search_schema = SearchQuerySchema()


@search_bp.route('', methods=['GET'])
def search():
    """Genel arama."""
    args = request.args.to_dict()
    # Listeleri düzelt
    if 'type' in args:
        args['type'] = args.get('type', 'all')
    
    errors = search_schema.validate(args)
    if errors:
        return jsonify({"error": "Validasyon hatası", "details": errors}), 400
    
    # Arama sonuçları (örnek)
    results = {
        "query": args.get('q', ''),
        "results": [],
        "total": 0,
        "limit": int(args.get('limit', 20)),
        "offset": int(args.get('offset', 0)),
        "took_ms": 0
    }
    
    return jsonify(results)


@search_bp.route('/suggestions', methods=['GET'])
def suggestions():
    """Arama önerileri."""
    q = request.args.get('q', '')
    
    suggestions = []
    if q:
        suggestions = [
            {"text": f"{q} cihazları", "type": "device"},
            {"text": f"{q} çiftlikleri", "type": "farm"},
            {"text": f"{q} sensörleri", "type": "sensor"}
        ]
    
    return jsonify({"suggestions": suggestions})


@search_bp.route('/recent', methods=['GET'])
def recent_searches():
    """Son aramalar."""
    return jsonify({"searches": []})
