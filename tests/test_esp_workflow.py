#!/usr/bin/env python3
import random
import time
from datetime import datetime

import requests

BASE_URL = "http://localhost:5000"
TEST_USER = {
    "name": "ESP Test",
    "email": "esp@test.com",
    "password": "test123456",
    "city": "Ankara",
}
TEST_DEVICE = {"device_name": "ESP32-S3", "location": "Test Tarla"}


class C:
    G = "\033[92m"
    R = "\033[91m"
    Y = "\033[93m"
    B = "\033[94m"
    X = "\033[0m"


def step(n, m):
    print(f"\n{C.B}[{n}]{C.X} {m}")


def ok(m):
    print(f"  {C.G}OK{C.X} {m}")


def err(m):
    print(f"  {C.R}ERR{C.X} {m}")


def warn(m):
    print(f"  {C.Y}WARN{C.X} {m}")


class Tester:
    def __init__(self):
        self.s = requests.Session()
        self.token = None
        self.dev_tok = None
        self.dev_id = None

    def t_health(self):
        step(1, "API Saglik")
        try:
            r = self.s.get(f"{BASE_URL}/health", timeout=5)
            if r.status_code == 200:
                d = r.json()
                print(f"  {d.get('status')} | {d.get('mongo')}")
                return d.get("mongo") == "connected"
            err(f"{r.status_code}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_reg_user(self):
        step(2, "Kullanici Kaydi")
        try:
            r = self.s.post(f"{BASE_URL}/api/users/register", json=TEST_USER)
            if r.status_code == 201:
                ok(f"ID:{r.json().get('user_id')}")
                return True
            elif r.status_code == 409:
                warn("Zaten var, login...")
                return self.t_login()
            err(f"{r.status_code} {r.text[:100]}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_login(self):
        step(3, "Giris")
        try:
            r = self.s.post(
                f"{BASE_URL}/api/authentication/login",
                json={"email": TEST_USER["email"], "password": TEST_USER["password"]},
            )
            if r.status_code == 200:
                d = r.json()
                self.token = d.get("token")
                ok(f"Token:{self.token[:25]}...")
                return True
            err(f"{r.status_code} {r.text[:100]}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_reg_dev(self):
        step(4, "Cihaz Kaydi")
        if not self.token:
            err("Once giris")
            return False
        h = {"Authorization": f"Bearer {self.token}"}
        try:
            r = self.s.post(
                f"{BASE_URL}/api/devices/register", json=TEST_DEVICE, headers=h
            )
            print(f"  Status: {r.status_code}")
            if r.status_code == 201:
                d = r.json()
                self.dev_id = d.get("device_id")
                self.dev_tok = d.get("device_token")
                ok(f"ID:{self.dev_id}")
                print(f"  Token:{self.dev_tok}")
                print(f"  {C.Y}Bu token ESP koduna yapistir!{C.X}")
                return True
            err(f"{r.status_code} {r.text[:150]}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_send_data(self):
        step(5, "Sensor Verisi Gonderme")
        if not self.dev_tok:
            err("Once cihaz kaydi")
            return False
        data = {
            "temperature": round(random.uniform(18, 32), 1),
            "humidity": round(random.uniform(40, 80), 1),
            "soil_moisture": round(random.uniform(20, 60), 1),
            "light": round(random.uniform(200, 900)),
        }
        print(f"  Veri: {data}")
        h = {"device-token": self.dev_tok}
        try:
            r = self.s.post(f"{BASE_URL}/api/sensors/data", json=data, headers=h)
            if r.status_code == 201:
                ok("Kaydedildi")
                return True
            err(f"{r.status_code} {r.text[:100]}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_send_multi(self, n=3):
        step(6, f"Coklu Veri ({n})")
        okc = 0
        for i in range(n):
            print(f"  [{i+1}/{n}] Gonderiliyor...")
            if self.t_send_data():
                okc += 1
            time.sleep(0.3)
        print(f"  Sonuc: {okc}/{n}")
        return okc == n

    def t_get_data(self):
        step(7, "Veri Sorgulama")
        if not self.token or not self.dev_id:
            err("Eksik bilgi")
            return False
        h = {"Authorization": f"Bearer {self.token}"}
        try:
            r = self.s.get(
                f"{BASE_URL}/api/sensors/data/{self.dev_id}",
                headers=h,
                params={"limit": 3},
            )
            if r.status_code == 200:
                d = r.json()
                ok(f"{d.get('count')} okuma")
                for rd in d.get("readings", [])[:3]:
                    print(
                        f"  T:{rd.get('temperature')}C H:{rd.get('humidity')}% S:{rd.get('soil_moisture')}%"
                    )
                return True
            err(f"{r.status_code}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_notifications(self):
        step(8, "Bildirimler")
        if not self.token:
            err("Once giris")
            return False
        h = {"Authorization": f"Bearer {self.token}"}
        try:
            r = self.s.get(f"{BASE_URL}/api/notifications", headers=h)
            if r.status_code == 200:
                d = r.json()
                ok(f"{d.get('count')} bildirim, {d.get('unread')} okunmamis")
                return True
            err(f"{r.status_code}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def t_summary(self):
        step(9, "Dashboard Ozeti")
        if not self.token:
            err("Once giris")
            return False
        h = {"Authorization": f"Bearer {self.token}"}
        try:
            r = self.s.get(f"{BASE_URL}/api/analytics/summary", headers=h)
            if r.status_code == 200:
                d = r.json()
                ok("Ozet alindi")
                print(
                    f"  Tarla:{d.get('farms')} Cihaz:{d.get('devices',{}).get('total')}"
                )
                print(
                    f"  Online:{d.get('devices',{}).get('online')} Ekim:{d.get('crops')}"
                )
                print(
                    f"  Vana:{d.get('valves',{}).get('active')} Okuma:{d.get('sensor_readings')}"
                )
                return True
            err(f"{r.status_code}")
            return False
        except Exception as e:
            err(str(e))
            return False

    def run_all(self):
        print("=" * 50)
        print(f"  ESP API Test | {BASE_URL} | {datetime.now().strftime('%H:%M:%S')}")
        print("=" * 50)
        tests = [
            ("Saglik", self.t_health),
            ("Kayit", self.t_reg_user),
            ("Giris", self.t_login),
            ("Cihaz", self.t_reg_dev),
            ("Tek veri", self.t_send_data),
            ("Coklu", lambda: self.t_send_multi(3)),
            ("Sorgu", self.t_get_data),
            ("Bildirim", self.t_notifications),
            ("Ozet", self.t_summary),
        ]
        res = []
        for name, fn in tests:
            try:
                res.append((name, fn()))
            except Exception as e:
                err(str(e))
                res.append((name, False))
        print("\n" + "=" * 50)
        print("  SONUC")
        print("=" * 50)
        p = sum(1 for _, r in res if r)
        for name, r in res:
            s = f"{C.G}OK{C.X}" if r else f"{C.R}FAIL{C.X}"
            print(f"  [{s}] {name}")
        print(f"  {p}/{len(res)} gecti")
        if p == len(res):
            print(f"{C.G}ESP cihazina hazir!{C.X}")
        else:
            print(f"{C.R}Hatalari kontrol et{C.X}")
        return p == len(res)


if __name__ == "__main__":
    Tester().run_all()
