"""
API Versioning - v1 ve v2 desteği
"""
from functools import wraps
from flask import request, jsonify, current_app


class APIVersion:
    """API versiyonlama sınıfı"""
    
    SUPPORTED_VERSIONS = ['v1', 'v2']
    DEFAULT_VERSION = 'v1'
    
    @staticmethod
    def get_version():
        """İstekten API versiyonunu al"""
        # Header'dan al: X-API-Version: v2
        version = request.headers.get('X-API-Version', '').lower()
        
        # Query param'dan al: ?api_version=v2
        if not version:
            version = request.args.get('api_version', '').lower()
        
        # URL prefix'ten al: /api/v2/...
        if not version:
            path = request.path
            for v in APIVersion.SUPPORTED_VERSIONS:
                if f'/api/{v}/' in path:
                    version = v
                    break
        
        return version if version in APIVersion.SUPPORTED_VERSIONS else APIVersion.DEFAULT_VERSION
    
    @staticmethod
    def versioned(f):
        """Versiyonlu endpoint decorator'ı"""
        @wraps(f)
        def decorated(*args, **kwargs):
            version = APIVersion.get_version()
            request.api_version = version
            
            # v2'de ek alanlar döndür
            if version == 'v2':
                request.include_metadata = True
                request.include_statistics = True
            
            return f(*args, **kwargs)
        return decorated


def version_response(data, version=None):
    """Versiyona göre yanıt formatla"""
    version = version or APIVersion.get_version()
    
    if version == 'v1':
        return data
    
    # v2: metadata ve statistics ekle
    if isinstance(data, dict):
        response = {
            'data': data,
            'meta': {
                'api_version': 'v2',
                'timestamp': __import__('datetime').datetime.now(__import__('datetime').UTC).isoformat(),
                'request_id': request.headers.get('X-Request-ID', '')
            }
        }
        
        # İstatistik ekle (eğer varsa)
        if hasattr(request, 'query_stats'):
            response['meta']['query_stats'] = request.query_stats
        
        return response
    
    return data
