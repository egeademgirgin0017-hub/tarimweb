# ESP32-S3-DevKitC-1 Tarim Platform Sensor Client

ESP32-S3-DevKitC-1-N32R16V icin Tarim Platform sensor istemcisi.

## Donanım Baglantilari

| Sensor | GPIO | ADC Kanal | Aciklama |
|--------|------|-----------|----------|
| Toprak Nem | GPIO1 | ADC1_CH0 | Kapasitif toprak nem sensoru |
| Isik (LDR) | GPIO2 | ADC1_CH1 | LDR veya BH1750 |
| DHT22 | GPIO3 | - | Sicaklik/nem (opsiyonel) |
| LED | GPIO46 | - | Dahili LED (durum) |

## Kurulum

1. ESP-IDF v5.x kurun: https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/get-started/
2. Bu dizine gidin:
   ```bash
   cd esp32-s3
   ```
3. Hedef ayarlayin:
   ```bash
   idf.py set-target esp32s3
   ```
4. Yapilandirin:
   ```bash
   idf.py menuconfig
   ```
   - WiFi sifresini guncelleyin
   - API IP adresini guncelleyin
   - Device token ekleyin
5. Derleyin ve yukleyin:
   ```bash
   idf.py build flash monitor
   ```

## Yapilandirma

`src/main.c` dosyasindaki sabitleri duzenleyin:

```c
#define WIFI_SSID "WiFi_Adiniz"
#define WIFI_PASS "WiFi_Sifreniz"
#define API_BASE "http://192.168.1.100:5000"  // Bilgisayar IP
#define DEVICE_TOKEN "token_buraya"
```

## Device Token Almak Icin

Once Python test scriptini calistirin:

```bash
python test_esp_workflow.py
```

Terminal ciktisinda `Token:...` gorunur. Bu degeri `DEVICE_TOKEN` yapistirin.

## Calisma Akisi

1. ESP32 baslatilir -> WiFi baglanir
2. ADC kalibrasyonu yapilir
3. Her 30 saniyede sensorleri okur
4. JSON formatinda API'ye POST gonderir
5. Basariliysa LED 200ms yanar

## Sorun Giderme

- **WiFi baglanamadi**: SSID/sifre kontrol edin
- **HTTP 401**: Device token yanlis
- **HTTP 0**: API calismiyor veya IP yanlis
- **ADC degerleri garip**: Vref kalibrasyonu kontrol edin
