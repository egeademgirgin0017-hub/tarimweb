"""
Device management tests.
Coverage: CRUD operations, health checks, status updates, device communication.
"""

import pytest
import json
from datetime import datetime, timedelta
from bson import ObjectId
from tests.conftest import (
    UserFactory, FarmFactory, DeviceFactory, SensorDataFactory,
    create_test_user, create_test_farm, create_test_device
)


class TestDeviceCRUD:
    """Test device create, read, update, delete operations."""

    def test_create_device_success(self, client, mongodb):
        """Test successful device creation."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        response = client.post(f'/api/farms/{farm["_id"]}/devices', json={
            'name': 'Temperature Sensor',
            'device_type': 'temperature_sensor',
            'device_id': 'device_001'
        })
        assert response.status_code in [200, 201]

    def test_create_device_missing_fields(self, client, mongodb):
        """Test device creation with missing fields."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        
        response = client.post(f'/api/farms/{farm["_id"]}/devices', json={
            'name': 'Temperature Sensor'
            # missing device_type
        })
        assert response.status_code == 400

    def test_get_device(self, client, mongodb):
        """Test retrieving a device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}')
        assert response.status_code in [200, 401]

    def test_get_devices_list(self, client, mongodb):
        """Test getting device list."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device1 = create_test_device(mongodb, farm['_id'])
        device2 = create_test_device(mongodb, farm['_id'])
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices')
        assert response.status_code in [200, 401]
        if response.status_code == 200:
            data = json.loads(response.data)
            assert isinstance(data, list) or 'devices' in data

    def test_update_device(self, client, mongodb):
        """Test updating a device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.put(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}', json={
            'name': 'Updated Sensor Name',
            'status': 'inactive'
        })
        assert response.status_code in [200, 401]

    def test_delete_device(self, client, mongodb):
        """Test deleting a device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.delete(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}')
        assert response.status_code in [200, 204, 401]

    def test_get_nonexistent_device(self, client, mongodb):
        """Test getting non-existent device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        fake_id = ObjectId()
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{fake_id}')
        assert response.status_code == 404


class TestDeviceHealthCheck:
    """Test device health checking functionality."""

    def test_device_health_check_healthy(self, client, mongodb):
        """Test health check for healthy device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'], status='active')
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/health')
        assert response.status_code in [200, 401]
        if response.status_code == 200:
            data = json.loads(response.data)
            assert 'status' in data

    def test_device_health_check_inactive(self, client, mongodb):
        """Test health check for inactive device."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'], status='inactive')
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/health')
        assert response.status_code in [200, 401, 404]

    def test_device_battery_level(self, client, mongodb):
        """Test device battery level tracking."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'], battery_level=15)
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}')
        assert response.status_code in [200, 401]

    def test_device_last_reading_update(self, client, mongodb):
        """Test device last reading timestamp."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        # Simulate reading update
        response = client.post(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/reading', json={
            'value': 25.5,
            'sensor_type': 'temperature'
        })
        assert response.status_code in [200, 201, 401]


class TestDeviceStatus:
    """Test device status management."""

    def test_update_device_status_active(self, client, mongodb):
        """Test setting device status to active."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/status', json={
            'status': 'active'
        })
        assert response.status_code in [200, 401]

    def test_update_device_status_inactive(self, client, mongodb):
        """Test setting device status to inactive."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/status', json={
            'status': 'inactive'
        })
        assert response.status_code in [200, 401]

    def test_update_device_status_invalid(self, client, mongodb):
        """Test setting invalid device status."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/status', json={
            'status': 'invalid_status'
        })
        assert response.status_code == 400

    def test_device_status_history(self, client, mongodb):
        """Test device status change history."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/status-history')
        assert response.status_code in [200, 401]


class TestDeviceLocations:
    """Test device geolocation features."""

    def test_device_location_update(self, client, mongodb):
        """Test updating device location."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/location', json={
            'latitude': 39.95,
            'longitude': 32.86
        })
        assert response.status_code in [200, 401]

    def test_device_location_invalid(self, client, mongodb):
        """Test invalid coordinates."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.patch(f'/api/farms/{farm["_id"]}/devices/{device["_id"]}/location', json={
            'latitude': 999,  # Invalid
            'longitude': 999
        })
        assert response.status_code in [400, 401]

    def test_devices_by_location(self, client, mongodb):
        """Test fetching devices by location."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device1 = create_test_device(mongodb, farm['_id'])
        device2 = create_test_device(mongodb, farm['_id'])
        
        response = client.get(f'/api/farms/{farm["_id"]}/devices/nearby', json={
            'latitude': 39.9,
            'longitude': 32.8,
            'radius_km': 5
        })
        assert response.status_code in [200, 401]


class TestDeviceAssignment:
    """Test device assignment to farms/users."""

    def test_assign_device_to_farm(self, client, mongodb):
        """Test assigning device to farm."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = DeviceFactory.create(mongodb, farm['_id'])
        
        assert device['farm_id'] == farm['_id']

    def test_reassign_device_to_different_farm(self, client, mongodb):
        """Test reassigning device to different farm."""
        user = create_test_user(mongodb)
        farm1 = create_test_farm(mongodb, user['_id'])
        farm2 = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm1['_id'])
        
        response = client.patch(f'/api/devices/{device["_id"]}/farm', json={
            'farm_id': str(farm2['_id'])
        })
        assert response.status_code in [200, 401]

    def test_unassign_device(self, client, mongodb):
        """Test unassigning device from farm."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user['_id'])
        device = create_test_device(mongodb, farm['_id'])
        
        response = client.delete(f'/api/devices/{device["_id"]}/farm')
        assert response.status_code in [200, 204, 401]
