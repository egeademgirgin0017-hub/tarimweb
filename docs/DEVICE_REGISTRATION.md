# Cihaz Kayıt Sistemi - Dokümantasyon

## Sistem Genel Bakış

```
┌─────────────┐     Heartbeat      ┌──────────────┐
│  ESP32-S3   │ ─────────────────> │   Backend    │
│   Cihaz     │                    │   Server     │
└─────────────┘                    └──────┬───────┘
                                          │
                                          ▼
                                   ┌──────────────┐
                                   │  Admin Panel │
                                   │  Cihazlar    │
                                   └──────────────┘
```

## Akış

### 1. ESP32 İlk Çalıştırma (Otomatik Kayıt)
1. ESP32 açıldığında WiFi'ya bağlanır
2. `/api/iot/heartbeat` endpoint'ine POST isteği gönderir
3. Backend'de `_ensure_device_registered()` fonksiyonu çalışır:
   - `db.devices` koleksiyonunda cihaz yoksa **otomatik kayıt** oluşturulur
   - `authorized = False` olarak işaretlenir
4. Cihaz **yetkisiz** olarak işaretlenir — veri gönderemez

### 2. Admin Onayı
1. Admin paneline giriş yapılır
2. "Cihazlar" sekmesi açılır
3. "Bekleyen Cihazlar" listesinde yeni cihaz görünür
4. Admin "Onayla" butonuna tıklar
5. `authorized = True`, `authorized_at` zamanı kaydedilir

### 3. Yetkili Cihaz
1. Cihaz tekrar heartbeat gönderir
2. Backend yetkiyi onaylar
3. Artık veri gönderebilir

## Admin Panel API'leri

| Method | Endpoint | Açıklama |
|--------|----------|----------|
| GET | `/api/admin/devices` | Tüm cihazları listele |
| POST | `/api/admin/devices` | Yeni cihaz kaydı (admin) |
| DELETE | `/api/admin/devices/<id>` | Cihaz sil |
| PATCH | `/api/admin/devices/<id>/authorize` | Yetkilendir/yetkisizleştir |
| GET | `/api/admin/devices/pending` | Bekleyen cihazlar |
| GET | `/api/admin/devices/stats` | İstatistikler |

## ESP32 Bağlantı Bilgileri

### Endpoint'ler

| Amaç | URL | Method |
|------|-----|--------|
| Heartbeat | `https://<server>/api/iot/heartbeat` | POST |
| Sensör Verisi | `https://<server>/api/iot/data` | POST |
| Komut Alma | `https://<server>/api/iot/commands` | GET |

### Heartbeat İsteği (JSON)
```json
{
    "device_id": "ESP32-ABCD1234",
    "device_type": "esp32-s3",
    "firmware_version": "1.0.0"
}
```

### Sensör Verisi İsteği (JSON)
```json
{
    "device_id": "ESP32-ABCD1234",
    "readings": [
        {"type": "temperature", "value": 25.4, "unit": "°C"},
        {"type": "humidity", "value": 65.2, "unit": "%"},
        {"type": "soil_moisture", "value": 42.0, "unit": "%"}
    ]
}
```

## Cihaz Kayıt Formu (Admin Alanı)

Admin panelden manuel kayıt için gereken bilgiler:

| Alan | Açıklama | Örnek |
|------|----------|-------|
| Cihaz Adı | Görünen isim | "Tarla A Sensörü" |
| Device Unique ID | ESP32'nin benzersiz kimliği | "ESP32-ABCD1234" |
| Cihaz Tipi | Donanım tipi | esp32-s3 |
| Lokasyon | Fiziksel konum | "Tarla A, Saha 1" |

### device_id Nasıl Belirlenir?
- ESP32'nin MAC adresi kullanılabilir
- Veya `ESP32-` prefix'i + son 8 hex karakter
- Örn: `ESP32-4A5B6C7D`
- Kod içinde: `WiFi.macAddress()` ile alınır

## Cihaz Yetkilendirme

```json
// Yetkilendir
{"action": "authorize"}

// Yetkisizleştir
{"action": "unauthorize"}
```

## Cihaz Silme

- Admin panelinden "Sil" butonu ile
- Veya API: `DELETE /api/admin/devices/<device_id>`
- İlişkili sensör verileri de silinir (`metadata.device_id` ile eşleşen)

## Veritabanı Şeması (db.devices)

```json
{
    "device_id": "ESP32-ABCD1234",
    "device_name": "Tarla A Sensörü",
    "device_token": "hex64karakter...",
    "user_id": null,
    "farm_id": null,
    "location": "Tarla A, Saha 1",
    "status": "online",
    "authorized": true,
    "registered_by": "admin_user_id",
    "authorized_at": "2025-01-15T10:30:00",
    "last_seen": "2025-01-15T12:45:00",
    "last_ip": "192.168.1.100",
    "firmware_version": "1.0.0",
    "created_at": "2025-01-15T10:00:00"
}
```
