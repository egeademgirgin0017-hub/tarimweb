"""
TOPRAK Platform - Load Testing with Locust
============================================
Usage: locust -f tests/load/locustfile.py --host http://localhost:8000
Web UI: http://localhost:8089
"""

import random

from locust import HttpUser
from locust import between
from locust import events
from locust import task

# Test data
TEST_USERS = [
    {"email": "loadtest1@test.com", "password": "Test1234!"},
    {"email": "loadtest2@test.com", "password": "Test1234!"},
    {"email": "loadtest3@test.com", "password": "Test1234!"},
]

CITIES = ["Istanbul", "Ankara", "Izmir", "Bursa", "Antalya", "Konya", "Adana"]


class TarimPlatformUser(HttpUser):
    """Simulates a typical user session on the Tarım Platform."""

    wait_time = between(1, 5)  # Wait 1-5 seconds between tasks
    weight = 10  # This user type is 10x more common

    def on_start(self):
        """Login and get token when user starts."""
        self.token = None
        self.user_id = None
        self.farms = []
        self.devices = []

        # Try to login
        user = random.choice(TEST_USERS)
        response = self.client.post(
            "/api/authentication/login", json=user, name="/api/authentication/login"
        )

        if response.status_code == 200:
            data = response.json()
            self.token = data.get("token")
            self.user_id = data.get("id")

    def get_headers(self):
        """Get authorization headers."""
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        return {}

    @task(5)
    def view_dashboard(self):
        """View dashboard - most common action."""
        self.client.get(
            "/api/users/dashboard",
            headers=self.get_headers(),
            name="/api/users/dashboard",
        )

    @task(3)
    def list_farms(self):
        """List user's farms."""
        response = self.client.get(
            "/api/farms/", headers=self.get_headers(), name="/api/farms/"
        )

        if response.status_code == 200:
            self.farms = response.json().get("farms", [])

    @task(3)
    def list_devices(self):
        """List user's devices."""
        response = self.client.get(
            "/api/devices/", headers=self.get_headers(), name="/api/devices/"
        )

        if response.status_code == 200:
            self.devices = response.json().get("devices", [])

    @task(2)
    def get_sensor_readings(self):
        """Get sensor readings for a random device."""
        if self.devices:
            device = random.choice(self.devices)
            device_id = device.get("id", device.get("_id"))

            self.client.get(
                f"/api/sensors/readings?device_id={device_id}&limit=50",
                headers=self.get_headers(),
                name="/api/sensors/readings",
            )

    @task(2)
    def get_weather(self):
        """Get weather data (koordinat + sehir bazli + tahmin + sulama onerisi)."""
        lat = round(random.uniform(36.0, 42.0), 4)
        lon = round(random.uniform(26.0, 45.0), 4)
        self.client.get(
            f"/api/weather/current?lat={lat}&lon={lon}",
            headers=self.get_headers(),
            name="/api/weather/current",
        )
        city = random.choice(CITIES)
        self.client.get(
            f"/api/weather/current-by-city?city={city}",
            headers=self.get_headers(),
            name="/api/weather/current-by-city",
        )
        self.client.get(
            f"/api/weather/forecast?lat={lat}&lon={lon}&days=3",
            headers=self.get_headers(),
            name="/api/weather/forecast",
        )
        self.client.get(
            f"/api/weather/forecast-by-city?city={city}&days=3",
            headers=self.get_headers(),
            name="/api/weather/forecast-by-city",
        )
        self.client.get(
            f"/api/weather/irrigation-advice?lat={lat}&lon={lon}",
            headers=self.get_headers(),
            name="/api/weather/irrigation-advice",
        )

    @task(1)
    def create_farm(self):
        """Create a new farm."""
        farm_data = {
            "name": f"Load Test Farm {random.randint(1, 10000)}",
            "city": random.choice(CITIES),
            "area": random.uniform(10, 500),
            "description": "Created by load test",
        }

        self.client.post(
            "/api/farms/",
            json=farm_data,
            headers=self.get_headers(),
            name="/api/farms/ [POST]",
        )

    @task(1)
    def get_notifications(self):
        """Get user notifications."""
        self.client.get(
            "/api/notifications/",
            headers=self.get_headers(),
            name="/api/notifications/",
        )

    @task(1)
    def get_analytics(self):
        """Get analytics data."""
        self.client.get(
            "/api/analytics/summary",
            headers=self.get_headers(),
            name="/api/analytics/summary",
        )

    @task(1)
    def search(self):
        """Search functionality."""
        query = random.choice(["tarla", "sulama", "sensor", "cihaz", "ekim"])
        self.client.get(
            f"/api/search?q={query}", headers=self.get_headers(), name="/api/search"
        )


class AnonymousUser(HttpUser):
    """Simulates anonymous users hitting public endpoints."""

    wait_time = between(0.5, 2)
    weight = 1  # Less common than authenticated users

    @task(5)
    def health_check(self):
        """Health check endpoint."""
        self.client.get("/health", name="/health")

    @task(3)
    def static_files(self):
        """Request static files."""
        static_files = [
            "/static/css/main.css",
            "/static/js/app.js",
            "/static/images/logo.png",
        ]
        self.client.get(random.choice(static_files), name="/static/")

    @task(1)
    def login_page(self):
        """View login page."""
        self.client.get("/", name="/")

    @task(1)
    def register_page(self):
        """View register page."""
        self.client.get("/register", name="/register")


# Custom event hooks
@events.request.add_listener
def on_request(request_type, name, response_time, response_length, response, **kwargs):
    """Log slow requests."""
    if response_time > 5000:  # > 5 seconds
        print(f"SLOW REQUEST: {request_type} {name} took {response_time}ms")


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Setup before test starts."""
    print("=" * 50)
    print("LOAD TEST STARTING")
    print("=" * 50)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Cleanup after test stops."""
    print("=" * 50)
    print("LOAD TEST COMPLETED")
    print("=" * 50)

    # Print stats
    stats = environment.runner.stats

    print(f"\nTotal Requests: {stats.total.num_requests}")
    print(f"Failed Requests: {stats.total.num_failures}")
    print(f"Average Response Time: {stats.total.avg_response_time:.2f}ms")
    print(f"95th Percentile: {stats.total.get_response_time_percentile(0.95):.2f}ms")
    print(f"99th Percentile: {stats.total.get_response_time_percentile(0.99):.2f}ms")
    print(f"Requests/sec: {stats.total.total_rps:.2f}")
