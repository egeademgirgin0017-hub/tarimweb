import pytest

def test_health_endpoint():
    """Sistem sağlık kontrolü test"""
    from app import create_app
    
    app = create_app()
    with app.test_client() as client:
        response = client.get('/api/system/health')
        assert response.status_code == 200
        data = response.get_json()
        assert 'status' in data

def test_status_endpoint():
    """Status endpoint test"""
    from app import create_app
    
    app = create_app()
    with app.test_client() as client:
        response = client.get('/status')
        assert response.status_code == 200
        data = response.get_json()
        assert data['status'] == 'ok'

def test_api_root():
    """API kök endpoint test"""
    from app import create_app
    
    app = create_app()
    with app.test_client() as client:
        response = client.get('/api/')
        assert response.status_code == 200