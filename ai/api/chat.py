from flask import Blueprint, request, jsonify
from ai import get_ai_service

# Blueprint - Diğer AI blueprint'larıyla aynı pattern
chat_bp = Blueprint('ai_chat', __name__, url_prefix='/api/ai/chat')


@chat_bp.route('/', methods=['POST'])
def ai_chat():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'JSON body gerekli'}), 400
    
    query_type = data.get('type', 'general')
    user_query = data.get('query', '')
    
    if not user_query:
        return jsonify({'error': 'Sorgu (query) gerekli'}), 400
    
    # AI servisini al
    ai_service = get_ai_service()
    
    try:
        # Sorguyu işle
        result = ai_service.process_query(query_type, user_query)
        
        return jsonify({
            'success': True,
            'type': query_type,
            'query': user_query,
            'result': result
        })
    except (ConnectionError, TimeoutError) as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500