import time

import serial

ser = serial.Serial("COM5", 115200, timeout=1)
print("ESP32 serial monitor basladi (60 saniye)...")
start = time.time()
while time.time() - start < 60:
    if ser.in_waiting:
        data = ser.read(ser.in_waiting).decode("utf-8", errors="ignore")
        print(data, end="")
    time.sleep(0.1)
ser.close()
print("\nMonitor sonlandi.")
