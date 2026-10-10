# TOPRAK ESP32-S3 Firmware

## Amacı

ESP32-S3 tabanlı tarım arazisi sensör düğümünün yazılımları.

Görevler:
- DHT11: sıcaklık / nem
- Toprak nemi (ADC1_CHANNEL_0 / GPIO1)
- Işık (LDR / ADC1_CHANNEL_4 / GPIO5)
- JSON gövde oluşturma
- `/api/sensors/data` adresine `POST`
- `device-token` ile kimlik doğrulama
- LED durum gösterimi
- Derin uyku modu (config `CONFIG_TOPRAK_DEEP_SLEEP` aktifse)

## İçerikler

- `main/toprak_firmware.c` – ana uygulama
- `main/CMakeLists.txt` – derleme yapılandırması

Sensörler ve bağlantı kartları aşağıda belirtilmiştir:

| Düğüm | Pin | Kullanım |
|---|---|---|
| DHT11 | GPIO4 | sıcaklık / nem |
| Toprak nemi ADC | GPIO1 (ADC1_CHANNEL_0) | toprak nemi |
| Işık ADC | GPIO5 (ADC1_CHANNEL_4) | ışık düzeyi |
| LED | GPIO2 | durum işareti |

## Derleme (ESP-IDF 5.x)

```bash
cd esp32-s3/esp/toprak_firmware
idf.py build
idf.py -p COMx flash monitor
```

## Yapılandırma

`sdkconfig` dosyası veya menü configure kullanarak:

```bash
idf.py menuconfig
```

Önemli seçenekler:

- `CONFIG_TOPRAK_WIFI_SSID` – WiFi SSID
- `CONFIG_TOPRAK_WIFI_PASSWORD` – WiFi parolası
- `CONFIG_TOPRAK_DEVICE_TOKEN` – cihaz token
- `CONFIG_TOPRAK_API_URL` – sunucu URL
- `CONFIG_TOPRAK_READ_INTERVAL_MS` – okuma aralığı (ms)
- `CONFIG_TOPRAK_DEEP_SLEEP` – derin uyku modu

## Notlar

- Gerçek cihaz tarafında `device-token` ve `device_id` güvenliği korumalıdır.
- HTTP istekleri TLS ile yapmak önerilir.
- Kritik alarm senaryolarında yerel kuyruk ve frekanslanmış bildirimler kullanılmalıdır.
