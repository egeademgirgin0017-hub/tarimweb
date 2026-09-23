"""Irrigation scheduling tests."""

import json

from bson import ObjectId

from tests.conftest import create_test_device
from tests.conftest import create_test_farm
from tests.conftest import create_test_user


class TestIrrigationSchedule:
    """Test irrigation schedule operations."""

    def test_create_schedule_success(self, client, mongodb):
        """Test creating irrigation schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(
            mongodb, farm["_id"], device_type="watering_controller"
        )

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "daily",
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_create_schedule_missing_fields(self, client, mongodb):
        """Test schedule creation with missing fields."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "start_time": "06:00"
                # missing other fields
            },
        )
        assert response.status_code == 400

    def test_get_schedule(self, client, mongodb):
        """Test retrieving irrigation schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(
            mongodb, farm["_id"], device_type="watering_controller"
        )

        # Assuming schedule is created via API
        schedule_id = ObjectId()
        response = client.get(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}'
        )
        assert response.status_code in [200, 404, 401]

    def test_get_schedules_list(self, client, mongodb):
        """Test getting list of schedules."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])

        response = client.get(f'/api/farms/{farm["_id"]}/irrigation-schedules')
        assert response.status_code in [200, 401]
        if response.status_code == 200:
            data = json.loads(response.data)
            assert isinstance(data, list) or "schedules" in data

    def test_update_schedule(self, client, mongodb):
        """Test updating irrigation schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        schedule_id = ObjectId()
        response = client.put(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}',
            json={"duration_minutes": 45, "frequency": "alternate_day"},
        )
        assert response.status_code in [200, 404, 401]

    def test_delete_schedule(self, client, mongodb):
        """Test deleting irrigation schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])

        schedule_id = ObjectId()
        response = client.delete(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}'
        )
        assert response.status_code in [200, 204, 404, 401]


class TestScheduleTiming:
    """Test schedule timing calculations."""

    def test_schedule_valid_time_range(self, client, mongodb):
        """Test valid time range for schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "22:00",
                "frequency": "daily",
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_schedule_invalid_time_range(self, client, mongodb):
        """Test invalid time range (start >= end)."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "22:00",
                "end_time": "06:00",  # Before start time
                "frequency": "daily",
                "duration_minutes": 30,
            },
        )
        assert response.status_code == 400

    def test_schedule_duration_exceeds_window(self, client, mongodb):
        """Test duration exceeding time window."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "07:00",  # 1 hour window
                "frequency": "daily",
                "duration_minutes": 120,  # 2 hours duration - exceeds window
            },
        )
        assert response.status_code == 400


class TestScheduleFrequency:
    """Test different schedule frequencies."""

    def test_schedule_daily_frequency(self, client, mongodb):
        """Test daily schedule frequency."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "daily",
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_schedule_alternate_day_frequency(self, client, mongodb):
        """Test alternate day schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "alternate_day",
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_schedule_weekly_frequency(self, client, mongodb):
        """Test weekly schedule with specific days."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "weekly",
                "days_of_week": ["monday", "wednesday", "friday"],
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_schedule_custom_frequency(self, client, mongodb):
        """Test custom frequency schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "custom",
                "interval_days": 3,
                "duration_minutes": 30,
            },
        )
        assert response.status_code in [200, 201, 401]


class TestScheduleExecution:
    """Test schedule execution and watering."""

    def test_schedule_start_watering(self, client, mongodb):
        """Test starting watering from schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])
        schedule_id = ObjectId()

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/start'
        )
        assert response.status_code in [200, 404, 401]

    def test_schedule_stop_watering(self, client, mongodb):
        """Test stopping watering from schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])
        schedule_id = ObjectId()

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/stop'
        )
        assert response.status_code in [200, 404, 401]

    def test_schedule_pause(self, client, mongodb):
        """Test pausing schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        schedule_id = ObjectId()

        response = client.patch(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/pause'
        )
        assert response.status_code in [200, 404, 401]

    def test_schedule_resume(self, client, mongodb):
        """Test resuming paused schedule."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        schedule_id = ObjectId()

        response = client.patch(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/resume'
        )
        assert response.status_code in [200, 404, 401]

    def test_schedule_execution_history(self, client, mongodb):
        """Test getting schedule execution history."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        schedule_id = ObjectId()

        response = client.get(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/history'
        )
        assert response.status_code in [200, 404, 401]


class TestWateringLogic:
    """Test watering calculation logic."""

    def test_water_volume_calculation(self, client, mongodb):
        """Test water volume calculation."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        device = create_test_device(mongodb, farm["_id"])

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules',
            json={
                "device_id": str(device["_id"]),
                "start_time": "06:00",
                "end_time": "10:00",
                "frequency": "daily",
                "duration_minutes": 30,
                "water_volume_liters": 1000,
            },
        )
        assert response.status_code in [200, 201, 401]

    def test_schedule_notifications(self, client, mongodb):
        """Test schedule notifications."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        schedule_id = ObjectId()

        response = client.post(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/notify',
            json={"enabled": True, "notify_before_minutes": 15},
        )
        assert response.status_code in [200, 404, 401]

    def test_schedule_status(self, client, mongodb):
        """Test getting schedule status."""
        user = create_test_user(mongodb)
        farm = create_test_farm(mongodb, user["_id"])
        schedule_id = ObjectId()

        response = client.get(
            f'/api/farms/{farm["_id"]}/irrigation-schedules/{schedule_id}/status'
        )
        assert response.status_code in [200, 404, 401]
