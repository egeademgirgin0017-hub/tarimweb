"""
Load testing script using Locust
Run with: locust -f tests/load_test.py --host=http://localhost:8000
"""

import random

from locust import HttpUser
from locust import between
from locust import task


class TarimPlatformUser(HttpUser):
    """Simulates typical user behavior on the platform"""

    wait_time = between(1, 5)

    def on_start(self):
        """Login and get token"""
        self.token = None
        self.user_id = None
        self.farm_ids = []
        self.field_ids = []
        self.device_ids = []

        # Register or login
        email = f"loadtest_{self.user_id}@test.com"
        password = "TestPass123!"

        # Try to register
        response = self.client.post(
            "/api/authentication/register",
            json={
                "email": email,
                "password": password,
                "name": f"Load Test User {self.user_id}",
            },
        )

        # Login
        response = self.client.post(
            "/api/authentication/login",
            json={
                "email": email,
                "password": password,
            },
        )

        if response.status_code == 200:
            data = response.json()
            self.token = data.get("token")
            self.headers = {"Authorization": f"Bearer {self.token}"}

    @task(5)
    def get_dashboard_data(self):
        """Fetch dashboard data (most common action)"""
        if self.token:
            self.client.get("/api/users/me", headers=self.headers)
            self.client.get("/api/farms", headers=self.headers)
            self.client.get("/api/devices", headers=self.headers)

    @task(3)
    def get_fields(self):
        """Fetch fields for a farm"""
        if self.token and self.farm_ids:
            farm_id = random.choice(self.farm_ids)
            self.client.get(f"/api/fields?farm_id={farm_id}", headers=self.headers)

    @task(3)
    def get_sensor_data(self):
        """Fetch sensor readings"""
        if self.token and self.device_ids:
            device_id = random.choice(self.device_ids)
            self.client.get(
                f"/api/sensors/readings?device_id={device_id}&hours=24",
                headers=self.headers,
            )

    @task(2)
    def get_weather(self):
        """Fetch weather data"""
        if self.token:
            cities = ["Istanbul", "Ankara", "Izmir", "Antalya", "Bursa"]
            city = random.choice(cities)
            self.client.get(f"/api/weather?city={city}", headers=self.headers)

    @task(2)
    def get_notifications(self):
        """Fetch notifications"""
        if self.token:
            self.client.get("/api/notifications", headers=self.headers)

    @task(1)
    def get_analytics(self):
        """Fetch analytics data"""
        if self.token:
            self.client.get(
                "/api/analytics/summary?days=30",
                headers=self.headers,
            )

    @task(1)
    def get_irrigation_schedule(self):
        """Fetch irrigation schedule"""
        if self.token and self.field_ids:
            field_id = random.choice(self.field_ids)
            self.client.get(
                f"/api/irrigation/schedule?field_id={field_id}",
                headers=self.headers,
            )

    @task(1)
    def get_device_heartbeat(self):
        """Check device status"""
        if self.token and self.device_ids:
            device_id = random.choice(self.device_ids)
            self.client.get(
                f"/api/devices/{device_id}/status",
                headers=self.headers,
            )


class AdminUser(HttpUser):
    """Simulates admin panel usage"""

    wait_time = between(2, 10)
    weight = 1  # 1 admin for every 10 regular users

    def on_start(self):
        response = self.client.post(
            "/api/authentication/login",
            json={
                "email": "admin@test.com",
                "password": "AdminPass123!",
            },
        )
        if response.status_code == 200:
            self.token = response.json().get("token")
            self.headers = {"Authorization": f"Bearer {self.token}"}

    @task(3)
    def admin_dashboard(self):
        """Fetch admin dashboard data"""
        if self.token:
            self.client.get("/api/admin/stats", headers=self.headers)
            self.client.get("/api/admin/users", headers=self.headers)

    @task(2)
    def admin_monitoring(self):
        """Check system monitoring"""
        if self.token:
            self.client.get("/api/admin/health", headers=self.headers)
            self.client.get("/api/admin/metrics", headers=self.headers)

    @task(1)
    def admin_logs(self):
        """Fetch system logs"""
        if self.token:
            self.client.get("/api/admin/logs?limit=100", headers=self.headers)


# Custom events for reporting
from locust import events


@events.request.add_listener
def on_request(request_type, name, response_time, response_length, **kwargs):
    """Track slow requests"""
    if response_time > 5000:
        print(f"SLOW REQUEST: {request_type} {name} took {response_time}ms")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Print summary when test ends"""
    print("\n=== Load Test Summary ===")
    print(f"Total requests: {environment.stats.total.num_requests}")
    print(f"Failed requests: {environment.stats.total.num_failures}")
    print(f"Average response time: {environment.stats.total.avg_response_time:.2f}ms")
    print(
        f"95th percentile: {environment.stats.total.get_response_time_percentile(0.95):.2f}ms"
    )
