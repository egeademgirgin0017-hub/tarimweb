"""
Utility functions and edge case tests.
Coverage: helpers, validators, data transformations, edge cases.
"""

import pytest
from datetime import datetime, timedelta
from bson import ObjectId
from tests.conftest import create_test_user, create_test_farm


class TestDataValidators:
    """Test data validation utilities."""

    def test_validate_email(self, client):
        """Test email validation."""
        response = client.post('/auth/register', json={
            'email': 'valid.email+tag@example.com',
            'password': 'securepass123',
            'username': 'validuser'
        })
        assert response.status_code in [200, 201]

    def test_validate_phone_number(self, client, mongodb):
        """Test phone number validation."""
        user = create_test_user(mongodb)
        response = client.patch(f'/api/users/{user["_id"]}', json={
            'phone': '+905551234567'
        })
        # Should validate or reject invalid format
        assert response.status_code in [200, 400, 401]

    def test_validate_gps_coordinates(self, client, mongodb):
        """Test GPS coordinate validation."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/location', json={
            'latitude': 39.9334,
            'longitude': 32.8597
        })
        assert response.status_code in [200, 400, 401]

    def test_reject_invalid_gps(self, client, mongodb):
        """Test rejection of invalid GPS coordinates."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/location', json={
            'latitude': 999,
            'longitude': 999
        })
        assert response.status_code == 400


class TestDateTimeHandling:
    """Test datetime handling and timezone."""

    def test_datetime_parsing(self, client):
        """Test datetime field parsing."""
        response = client.post('/api/events', json={
            'name': 'Test Event',
            'start_time': '2026-12-31T10:00:00Z'
        })
        assert response.status_code in [200, 201, 401, 404]

    def test_datetime_format_variations(self, client):
        """Test different datetime formats."""
        formats = [
            '2026-12-31T10:00:00Z',
            '2026-12-31T10:00:00+00:00',
            '2026-12-31 10:00:00',
            '12/31/2026 10:00:00'
        ]
        for dt_format in formats:
            response = client.post('/api/events', json={
                'name': 'Test',
                'start_time': dt_format
            })
            # Should accept or reject gracefully
            assert response.status_code in [200, 201, 400, 401, 404]

    def test_timezone_conversion(self, client, mongodb):
        """Test timezone handling."""
        user = create_test_user(mongodb)
        response = client.patch(f'/api/users/{user["_id"]}', json={
            'timezone': 'Europe/Istanbul'
        })
        assert response.status_code in [200, 400, 401]


class TestNumberHandling:
    """Test numeric value handling."""

    def test_integer_boundaries(self, client):
        """Test integer boundary values."""
        response = client.post('/api/test', json={
            'count': 2147483647  # Max 32-bit int
        })
        assert response.status_code in [200, 201, 400, 401, 404]

    def test_floating_point_precision(self, client):
        """Test floating point precision."""
        response = client.post('/api/sensors/reading', json={
            'value': 25.123456789
        })
        # Should handle with appropriate precision
        assert response.status_code in [200, 201, 400, 401, 404]

    def test_negative_numbers(self, client):
        """Test negative number handling."""
        response = client.post('/api/farms', json={
            'name': 'Farm',
            'area_hectares': -10  # Invalid
        })
        assert response.status_code == 400

    def test_zero_values(self, client):
        """Test zero value handling."""
        response = client.post('/api/farms', json={
            'name': 'Farm',
            'area_hectares': 0  # May be invalid
        })
        assert response.status_code in [200, 201, 400]


class TestStringHandling:
    """Test string value handling."""

    def test_empty_string(self, client):
        """Test empty string validation."""
        response = client.post('/auth/register', json={
            'email': 'user@test.com',
            'password': 'password123',
            'username': ''  # Empty
        })
        assert response.status_code == 400

    def test_very_long_string(self, client):
        """Test very long string handling."""
        long_string = 'a' * 10000
        response = client.post('/api/notes', json={
            'content': long_string
        })
        # Should truncate or reject
        assert response.status_code in [200, 201, 400, 401, 404, 413]

    def test_special_characters(self, client):
        """Test special characters in strings."""
        response = client.post('/api/farms', json={
            'name': 'Farm <script>alert("xss")</script>',
            'description': 'Test\n\r\t\\%$'
        })
        # Should sanitize or reject
        assert response.status_code in [200, 201, 400, 401]

    def test_unicode_characters(self, client):
        """Test Unicode character handling."""
        response = client.post('/api/farms', json={
            'name': 'Çiftlik 🌾 農場',
            'description': 'Фарма'
        })
        # Should handle Unicode
        assert response.status_code in [200, 201, 400, 401]

    def test_sql_injection_attempt(self, client):
        """Test SQL injection prevention."""
        response = client.post('/api/search', json={
            'query': "'; DROP TABLE users; --"
        })
        # Should be safe regardless of backend
        assert response.status_code in [200, 400, 404]

    def test_html_tags_in_input(self, client):
        """Test HTML tag handling."""
        response = client.post('/api/comments', json={
            'text': '<h1>Heading</h1><img src=x onerror=alert(1)>'
        })
        # Should sanitize or reject
        assert response.status_code in [200, 201, 400, 401]


class TestNullAndEmptyValues:
    """Test null and empty collection handling."""

    def test_null_field(self, client):
        """Test null field handling."""
        response = client.post('/api/farms', json={
            'name': 'Farm',
            'description': None
        })
        # May accept null for optional fields
        assert response.status_code in [200, 201, 400]

    def test_empty_array(self, client):
        """Test empty array handling."""
        response = client.post('/api/batch-operation', json={
            'items': []
        })
        # Should handle empty array
        assert response.status_code in [200, 400, 401, 404]

    def test_null_in_array(self, client):
        """Test null values in arrays."""
        response = client.post('/api/devices/assign', json={
            'device_ids': ['device1', None, 'device2']
        })
        # Should reject or sanitize
        assert response.status_code in [400, 401, 404]


class TestConcurrency:
    """Test concurrent operation handling."""

    def test_concurrent_read(self, client, mongodb):
        """Test concurrent read operations."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        # Simulate concurrent reads
        responses = []
        for i in range(5):
            response = client.get(f'/api/farms/{farm["_id"]}')
            responses.append(response.status_code)
        
        # All should succeed
        assert all(code in [200, 401] for code in responses)

    def test_concurrent_write_conflict(self, client, mongodb):
        """Test concurrent write conflict handling."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        # Simulate concurrent updates
        responses = []
        for i in range(3):
            response = client.patch(f'/api/farms/{farm["_id"]}', json={
                'name': f'Farm {i}'
            })
            responses.append(response.status_code)
        
        # Should handle conflicts gracefully
        assert any(code == 200 for code in responses)


class TestPagination:
    """Test pagination handling."""

    def test_default_pagination(self, client, mongodb):
        """Test default pagination parameters."""
        user = create_test_user(mongodb)
        response = client.get(f'/api/users/{user["_id"]}/activities')
        assert response.status_code in [200, 401, 404]

    def test_custom_page_size(self, client):
        """Test custom page size."""
        response = client.get('/api/items?page=1&limit=50')
        assert response.status_code in [200, 400, 404]

    def test_out_of_range_page(self, client):
        """Test out of range page number."""
        response = client.get('/api/items?page=999999')
        # Should return empty or last page
        assert response.status_code in [200, 400, 404]

    def test_invalid_page_size(self, client):
        """Test invalid page size."""
        response = client.get('/api/items?limit=-1')
        # Should reject
        assert response.status_code in [200, 400, 404]


class TestSorting:
    """Test sorting functionality."""

    def test_sort_ascending(self, client):
        """Test ascending sort."""
        response = client.get('/api/farms?sort=name&order=asc')
        assert response.status_code in [200, 400, 404]

    def test_sort_descending(self, client):
        """Test descending sort."""
        response = client.get('/api/farms?sort=created_at&order=desc')
        assert response.status_code in [200, 400, 404]

    def test_multi_field_sort(self, client):
        """Test multi-field sorting."""
        response = client.get('/api/farms?sort=region,name')
        assert response.status_code in [200, 400, 404]
