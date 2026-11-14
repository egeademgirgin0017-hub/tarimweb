"""
Rigoröz hava durumu sistemi testleri.
Tüm komponentlerin doğruluğunu ve yanıt verme yetisini doğrular.
"""

import json
import sys
from pathlib import Path

from app import create_app


class WeatherSystemTest:
    def __init__(self):
        self.app = create_app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.passed = 0
        self.failed = 0
        self.errors = []

    def _assert(self, condition, message):
        if condition:
            self.passed += 1
            print(f"  [PASS] {message}")
        else:
            self.failed += 1
            self.errors.append(message)
            print(f"  [FAIL] {message}")

    def run_all(self):
        print("=" * 60)
        print("HAVA DURUMU SİSTEMİ - RIGORÖZ TESTLER")
        print("=" * 60)

        self._test_01_turkish_cities_module()
        self._test_02_collect_single_city()
        self._test_03_mongodb_storage()
        self._test_04_jsonl_backup()
        self._test_05_api_endpoints()
        self._test_06_scheduler_jobs()
        self._test_07_edge_cases()
        self._test_08_data_accuracy_ranges()

        print("=" * 60)
        print(f"SONUÇ: {self.passed} başarı, {self.failed} hata")
        if self.errors:
            print("\nHatalar:")
            for e in self.errors:
                print(f"  - {e}")
        print("=" * 60)
        return self.failed == 0

    # ── Test 1: Turkish cities module ──
    def _test_01_turkish_cities_module(self):
        print("\n[1/8] Turkish Cities Modülü")
        from app.weather.turkish_cities import get_all_cities
        from app.weather.turkish_cities import get_city_coords

        cities = get_all_cities()
        self._assert(len(cities) >= 15, f"En az 15 il bulunmalı, gerçek: {len(cities)}")

        istanbul = get_city_coords("istanbul")
        self._assert(istanbul is not None, "İstanbul koordinatları bulunabilir")
        self._assert(
            istanbul is not None
            and 40.9 < istanbul["lat"] < 41.2
            and 28.9 < istanbul["lon"] < 29.1,
            "İstanbul koordinatları doğru aralıkta",
        )

        ankara = get_city_coords("ankara")
        self._assert(
            ankara is not None
            and 39.8 < ankara["lat"] < 40.1
            and 32.7 < ankara["lon"] < 33.0,
            "Ankara koordinatları doğru aralıkta",
        )

        invalid = get_city_coords("bogus_city_12345")
        self._assert(invalid is None, "Geçersiz şehir None döner")

    # ── Test 2: Collect single city ──
    def _test_02_collect_single_city(self):
        print("\n[2/8] Tek Şehir Veri Toplama")
        from app.services.weather_collector import collect_weather_for_city

        for city_key in ["istanbul", "ankara", "izmir"]:
            result = collect_weather_for_city(city_key, fresh=True)
            self._assert(
                result.get("success") is True,
                f"{city_key} toplama başarılı",
            )
            self._assert(
                "temperature" in result,
                f"{city_key} yanıtında temperature alanı var",
            )
            self._assert(
                isinstance(result.get("temperature"), (int, float)),
                f"{city_key} temperature sayısal",
            )
            self._assert(
                -10 < result.get("temperature", 999) < 45,
                f"{city_key} sıcaklık mantıklı aralıkta (-10..45°C)",
            )

    # ── Test 3: MongoDB storage ──
    def _test_03_mongodb_storage(self):
        print("\n[3/8] MongoDB Depolama")
        from app.database import db_instance
        from app.services.weather_collector import get_weather_history_from_db

        collection_count = db_instance.db.weather_history.count_documents({})
        self._assert(
            collection_count >= 3,
            f"MongoDB'de en az 3 kayıt var, gerçek: {collection_count}",
        )

        history = get_weather_history_from_db(city_key="istanbul", days=1)
        self._assert(len(history) >= 1, "İstanbul için en az 1 geçmiş kayıt var")

        if history:
            record = history[0]
            required_fields = [
                "city",
                "city_key",
                "temperature",
                "humidity",
                "date",
                "timestamp",
            ]
            for field in required_fields:
                self._assert(field in record, f"Kayıtta '{field}' alanı var")

    # ── Test 4: JSONL backup ──
    def _test_04_jsonl_backup(self):
        print("\n[4/8] JSONL Yedek Dosyası")
        jsonl_path = Path("backups/weather_daily.jsonl")
        self._assert(jsonl_path.exists(), "weather_daily.jsonl dosyası mevcut")

        if jsonl_path.exists():
            lines = jsonl_path.read_text(encoding="utf-8").strip().split("\n")
            self._assert(
                len(lines) >= 3, f"JSONL'de en az 3 satır var, gerçek: {len(lines)}"
            )

            for i, line in enumerate(lines):
                try:
                    record = json.loads(line)
                    self._assert(
                        "city" in record and "temperature" in record,
                        f"Satır {i+1} geçerli JSON ve gerekli alanlar içeriyor",
                    )
                except json.JSONDecodeError:
                    self._assert(False, f"Satır {i+1} geçerli JSON değil")

    def _auth_headers(self):
        """Test kullanıcısı ile JWT token alıp header döndürür."""
        client = self.app.test_client()
        # Önce kayıt olmaya çalış (zaten varsa login)
        client.post(
            "/api/authentication/login",
            json={"email": "test@tarim.com", "password": "Test1234!"},
        )
        resp = client.post(
            "/api/authentication/login",
            json={"email": "test@tarim.com", "password": "Test1234!"},
        )
        if resp.status_code == 200:
            data = resp.get_json()
            token = data.get("access_token") or data.get("token")
            if token:
                return {"Authorization": f"Bearer {token}"}
        # Kullanıcı yoksa kayıt et
        client.post(
            "/api/authentication/register",
            json={
                "email": "test@tarim.com",
                "password": "Test1234!",
                "name": "Test Kullanıcı",
            },
        )
        resp = client.post(
            "/api/authentication/login",
            json={"email": "test@tarim.com", "password": "Test1234!"},
        )
        if resp.status_code == 200:
            data = resp.get_json()
            token = data.get("access_token") or data.get("token")
            if token:
                return {"Authorization": f"Bearer {token}"}
        return None

    # ── Test 5: API endpoints ──
    def _test_05_api_endpoints(self):
        print("\n[5/8] API Uç Noktaları")
        client = self.app.test_client()
        auth = self._auth_headers()

        # Şehir listesi (auth gerektirir)
        resp = client.get("/api/weather/cities", headers=auth or {})
        self._assert(
            resp.status_code in (200, 401), f"/cities yanıt verir ({resp.status_code})"
        )

        if auth:
            # Eksik parametre -> 400 (auth geçti)
            resp = client.get("/api/weather/current", headers=auth)
            self._assert(
                resp.status_code == 400,
                f"/current eksik parametre -> 400 ({resp.status_code})",
            )

            # Geçersiz şehir toplayıcı -> 404 (auth geçti)
            resp = client.post("/api/weather/collect/bogus_city", headers=auth)
            self._assert(
                resp.status_code == 404,
                f"/collect/bogus_city -> 404 ({resp.status_code})",
            )

            # History days validation -> 400 (auth geçti)
            resp = client.get("/api/weather/history?days=0", headers=auth)
            self._assert(
                resp.status_code == 400, f"/history days=0 -> 400 ({resp.status_code})"
            )
        else:
            # Auth yoksa hepsi 401 dönmeli (middleware çalışıyor demek)
            resp = client.get("/api/weather/current")
            self._assert(
                resp.status_code == 401,
                f"/current auth olmadan -> 401 ({resp.status_code})",
            )
            resp = client.post("/api/weather/collect/bogus_city")
            self._assert(
                resp.status_code == 401,
                f"/collect/bogus_city auth olmadan -> 401 ({resp.status_code})",
            )
            resp = client.get("/api/weather/history?days=0")
            self._assert(
                resp.status_code == 401,
                f"/history days=0 auth olmadan -> 401 ({resp.status_code})",
            )

        # History endpoint
        resp = client.get(
            "/api/weather/history?city_key=istanbul&days=1", headers=auth or {}
        )
        self._assert(
            resp.status_code in (200, 401), f"/history yanıt verir ({resp.status_code})"
        )

    # ── Test 6: Scheduler ──
    def _test_06_scheduler_jobs(self):
        print("\n[6/8] Scheduler İşleri")
        scheduler = self.app.extensions.get("scheduler")
        if scheduler:
            job_ids = [job.id for job in scheduler.get_jobs()]
            self._assert(
                "daily_weather_collection" in job_ids,
                "Scheduler'da 'daily_weather_collection' işi kayıtlı",
            )
            self._assert(
                "weather_cache" in job_ids,
                "Scheduler'da 'weather_cache' işi kayıtlı",
            )
        else:
            self._assert(False, "Scheduler eklentisi aktif değil")

    # ── Test 7: Edge cases ──
    def _test_07_edge_cases(self):
        print("\n[7/8] Kenar Durumları (Edge Cases)")
        from app.services.weather_collector import collect_weather_for_city

        # Çok uzun şehir anahtarı
        result = collect_weather_for_city("a" * 100, fresh=True)
        self._assert(
            result.get("success") is False, "Çok uzun şehir anahtarı başarısız olur"
        )

        # Boş string
        result = collect_weather_for_city("", fresh=True)
        self._assert(
            result.get("success") is False, "Boş şehir anahtarı başarısız olur"
        )

    # ── Test 8: Data accuracy ranges (Türkiye Kasım) ──
    def _test_08_data_accuracy_ranges(self):
        print("\n[8/8] Veri Doğruluğu Aralıkları (Türkiye, Kasım)")
        from app.services.weather_collector import get_weather_history_from_db

        history = get_weather_history_from_db(days=1)
        if not history:
            self._assert(False, "Aralık testi için veri yok")
            return

        for record in history:
            temp = record.get("temperature")
            humidity = record.get("humidity")
            city = record.get("city", "Bilinmiyor")

            # Türkiye Kasım ortalama: -5 °C ile 25 °C arasında olmalı
            self._assert(
                temp is None or (-5 <= temp <= 25),
                f"{city} sıcaklık ({temp}°C) Kasım aralığında (-5..25)",
            )

            # Nem: %20 - %100
            self._assert(
                humidity is None or (20 <= humidity <= 100),
                f"{city} nem (%{humidity}) geçerli aralıkta (%20..%100)",
            )


if __name__ == "__main__":
    tester = WeatherSystemTest()
    success = tester.run_all()
    sys.exit(0 if success else 1)
