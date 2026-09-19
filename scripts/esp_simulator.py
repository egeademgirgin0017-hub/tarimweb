"""
ESP32 Simülatörü
================
Gerçek cihaz olmadan sensör verisi akıtan test scripti.
Flask sunucusuna POST /api/iot/data endpoint'ine sahte sensör verisi gönderir.

Kullanım:
    python scripts/esp_simulator.py --device-id sim-001 --interval 5 --server http://localhost:8090
"""

from __future__ import annotations

import argparse
import json
import random
import time
import urllib.error
import urllib.request


def generate_sensor_reading() -> dict:
    """Sahte sensör verisi üretir."""
    return {
        "temperature": round(random.uniform(15.0, 35.0), 1),
        "humidity": round(random.uniform(30.0, 80.0), 1),
        "soil_moisture": round(random.uniform(20.0, 70.0), 1),
        "light": round(random.uniform(200.0, 1000.0), 0),
        "battery": round(random.uniform(3.2, 4.2), 2),
    }


def send_data(server: str, device_id: str, token: str, data: dict) -> bool:
    """Sensör verisini Flask sunucusuna gönderir."""
    payload = json.dumps(
        {
            "device_id": device_id,
            "token": token,
            "readings": [data],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{server}/api/iot/data",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError) as e:
        print(f"  [HATA] Veri gönderilemedi: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="ESP32 Simülatörü")
    parser.add_argument("--device-id", default="sim-001", help="Cihaz kimliği")
    parser.add_argument("--token", default="sim-token", help="Cihaz token'ı")
    parser.add_argument("--server", default="http://localhost:8090", help="Sunucu adresi")
    parser.add_argument("--interval", type=float, default=5.0, help="Gönderim aralığı (saniye)")
    parser.add_argument("--count", type=int, default=0, help="Gönderim sayısı (0=sınırsız)")
    args = parser.parse_args()

    print(f"ESP32 Simülatörü başlatıldı")
    print(f"  Cihaz: {args.device_id}")
    print(f"  Sunucu: {args.server}")
    print(f"  Aralık: {args.interval}s")
    print(f"  Çıkmak için Ctrl+C")

    sent = 0
    try:
        while args.count == 0 or sent < args.count:
            data = generate_sensor_reading()
            ts = time.strftime("%H:%M:%S")
            print(f"[{ts}] Gönderiliyor: {data}")
            ok = send_data(args.server, args.device_id, args.token, data)
            if ok:
                sent += 1
                print(f"  ✓ Başarılı ({sent} toplam)")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print(f"\nDurduruldu. Toplam {sent} veri gönderildi.")


if __name__ == "__main__":
    main()
