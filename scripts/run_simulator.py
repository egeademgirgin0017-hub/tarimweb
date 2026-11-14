#!/usr/bin/env python3
"""
TOPRAK - Sensor Simulator Runner
================================
Flask sunucusunu ve sensör simülatörünü aynı anda başlatır.
Gerçek cihaz olmadan dashboard'daki canlı WebSocket akışını test etmek için kullanılır.

Kullanım:
    python scripts/run_simulator.py

Endpoint'ler:
    POST http://localhost:8090/api/simulator/start      - Simülasyonu başlat
    POST http://localhost:8090/api/simulator/stop       - Simülasyonu durdur
    POST http://localhost:8090/api/simulator/trigger-alert - Test aları tetikle
    GET  http://localhost:8090/api/simulator/status      - Durumu sorgula
    GET  http://localhost:8090/dashboard                  - Dashboard arayüzü
"""

import os
import signal
import subprocess
import sys
import time

import requests

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PORT = 8090
SERVER_URL = f"http://localhost:{SERVER_PORT}"

server_process = None


def start_server():
    """Flask sunucusunu başlat."""
    global server_process
    print("[*] Flask sunucusu başlatılıyor: http://localhost:8090 ...")
    server_process = subprocess.Popen(
        [sys.executable, os.path.join(PROJECT_ROOT, "start_server.py")],
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    # Sunucunun hazır olmasını bekle
    for _ in range(30):
        try:
            r = requests.get(f"{SERVER_URL}/health", timeout=1)
            if r.status_code == 200:
                print("[+] Flask sunucusu hazır.")
                return True
        except Exception:
            pass
        time.sleep(1)

    print("[!] Flask sunucusu başlatılamadı.")
    return False


def start_simulator(interval=5, device_id="sim-device-001"):
    """Sensör simülatörünü başlat."""
    print(
        f"[*] Sensör simülatörü başlatılıyor (cihaz: {device_id}, aralık: {interval}s) ..."
    )
    try:
        r = requests.post(
            f"{SERVER_URL}/api/simulator/start",
            json={"device_id": device_id, "interval_seconds": interval},
            timeout=5,
        )
        if r.status_code in (200, 201):
            print("[+] Simülatör çalışıyor.")
            return True
        else:
            print(f"[!] Simülatör başlatılamadı: {r.status_code} {r.text}")
            return False
    except Exception as e:
        print(f"[!] Simülatör başlatma hatası: {e}")
        return False


def stop_simulator():
    """Sensör simülatörünü durdur."""
    try:
        r = requests.post(f"{SERVER_URL}/api/simulator/stop", timeout=5)
        if r.status_code == 200:
            data = r.json()
            print(
                f"[+] Simülatör durduruldu. Gönderilen okuma: {data.get('readings_sent', 0)}, Alarm: {data.get('alerts_sent', 0)}"
            )
    except Exception as e:
        print(f"[!] Simülatör durdurma hatası: {e}")


def trigger_alert(
    device_id="sim-device-001", severity="high", message="Simülatör test aları"
):
    """Test alarmı tetikle."""
    try:
        r = requests.post(
            f"{SERVER_URL}/api/simulator/trigger-alert",
            json={
                "device_id": device_id,
                "event_type": "manual_test",
                "severity": severity,
                "message": message,
            },
            timeout=5,
        )
        if r.status_code in (200, 201):
            print(f"[+] Test aları tetiklendi: {message}")
        else:
            print(f"[!] Alarm tetiklenemedi: {r.status_code}")
    except Exception as e:
        print(f"[!] Alarm hatası: {e}")


def get_status():
    """Simülatör durumunu yazdır."""
    try:
        r = requests.get(f"{SERVER_URL}/api/simulator/status", timeout=5)
        if r.status_code == 200:
            data = r.json()
            print("\n=== Simülatör Durumu ===")
            print(f"Çalışma durumu: {'AKTİF' if data.get('running') else 'DURDU'}")
            print(f"Cihaz: {data.get('device_id')}")
            print(f"Aralık: {data.get('interval_seconds')} saniye")
            print(f"Gönderilen okuma: {data.get('readings_sent', 0)}")
            print(f"Gönderilen alarm: {data.get('alerts_sent', 0)}")
            print(f"Başlangıç: {data.get('started_at', '-')}")
            print("=======================\n")
    except Exception as e:
        print(f"[!] Durum sorgulama hatası: {e}")


def cleanup(signum=None, frame=None):
    """Çıkışta temizleme yap."""
    print("\n[!] Kapatma sinyali alındı, temizleme yapılıyor...")
    stop_simulator()
    if server_process:
        server_process.terminate()
        server_process.wait(timeout=5)
    print("[+] Kapatma tamamlandı.")
    sys.exit(0)


def print_menu():
    """Kullanıcı menüsünü yazdır."""
    print("\n" + "=" * 50)
    print("TOPRAK Sensor Simülatör Kontrol Paneli")
    print("=" * 50)
    print("1. Simülatör durumunu görüntüle")
    print("2. Test alarmı tetikle")
    print("3. Simülatörü durdur")
    print("4. Dashboard'u tarayıcıda aç")
    print("5. Çıkış")
    print("=" * 50)


def main():
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print("=" * 50)
    print("TOPRAK - Tarımsal IoT Simülatör Başlatıcısı")
    print("=" * 50)

    if not start_server():
        print("[!] Sunucu başlatılamadı, çıkılıyor.")
        sys.exit(1)

    # Simülatörü otomatik başlat
    start_simulator()

    print("\n[+] Sistem hazır!")
    print(f"    Dashboard: {SERVER_URL}/dashboard")
    print(f"    API Docs:  {SERVER_URL}/apispec")
    print(f"    Simülatör API: {SERVER_URL}/api/simulator/")

    while True:
        print_menu()
        choice = input("Seçiminiz (1-5): ").strip()

        if choice == "1":
            get_status()
        elif choice == "2":
            dev = (
                input("Cihaz ID (varsayılan: sim-device-001): ").strip()
                or "sim-device-001"
            )
            sev = (
                input("Şiddet (low/medium/high/critical, varsayılan: high): ").strip()
                or "high"
            )
            msg = (
                input("Alarm mesajı (varsayılan: Simülatör test aları): ").strip()
                or "Simülatör test aları"
            )
            trigger_alert(device_id=dev, severity=sev, message=msg)
        elif choice == "3":
            stop_simulator()
        elif choice == "4":
            import webbrowser

            webbrowser.open(f"{SERVER_URL}/dashboard")
            print("[+] Dashboard tarayıcıda açıldı.")
        elif choice == "5":
            cleanup()
        else:
            print("[!] Geçersiz seçim, tekrar deneyin.")


if __name__ == "__main__":
    main()
