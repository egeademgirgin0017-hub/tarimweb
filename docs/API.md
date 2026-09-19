# API Dokümantasyonu

## Kimlik Doğrulama (app/authentication)

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/api/authentication/login` | POST | Giriş yap |
| `/api/users/register` | POST | Kayıt ol |
| `/api/authentication/refresh` | POST | Access token yenile |
| `/api/authentication/2fa/setup` | POST | 2FA kurulumu |
| `/api/authentication/2fa/verify` | POST | 2FA doğrula |

## Cihazlar

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/api/devices` | GET | Cihaz listesi |
| `/api/devices/<id>` | GET | Cihaz detayı |
| `/api/devices/<id>/config` | PUT | Cihaz ayarı güncelle |

## Sensörler

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/api/sensors` | GET | Sensör listesi |
| `/api/sensors/data` | POST | Sensör verisi gönder |
| `/api/sensors/<id>/history` | GET | Geçmiş veriler |

## Sulama

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/api/irrigation` | GET | Sulama durumu |
| `/api/irrigation/start` | POST | Sulama başlat |
| `/api/irrigation/stop` | POST | Sulama durdur |

## AI

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/api/ai/irrigation/predict` | POST | Sulama tahmini |
| `/api/ai/crops/recommend` | POST | Mahsul önerisi |
| `/api/ai/anomaly/check` | POST | Anomali kontrolü |

## Admin

| Endpoint | Method | Açıklama |
|----------|--------|----------|
| `/admin/` | GET | Admin paneli |
| `/admin/users` | GET | Kullanıcı listesi |
| `/admin/audit` | GET | Audit log |

```json
{
    "email": "user@example.com",
    "password": "password123"
}
```

**Response:**
```json
{
    "success": true,
    "token": "jwt_token_here",
    "user": {
        "_id": "user_id",
        "username": "username",
        "email": "user@example.com"
    }
}
```

### POST /auth/register
Yeni kullanıcı kaydı.

**Request:**
```json
{
    "username": "newuser",
    "email": "new@example.com",
    "password": "password123"
}
```

### POST /auth/refresh
Token yenileme.

**Headers:** `Authorization: Bearer <refresh_token>`

---

## Farms

### GET /api/farms
Kullanıcının çiftliklerini listele.

### POST /api/farms
Yeni çiftlik oluştur.

### GET /api/farms/<farm_id>
Çiftlik detayını getir.

### PUT /api/farms/<farm_id>
Çiftlik bilgilerini güncelle.

### DELETE /api/farms/<farm_id>
Çiftlik sil.

---

## Devices

### GET /api/devices
Cihazları listele.

### POST /api/devices
Yeni cihaz ekle.

### GET /api/devices/<device_id>
Cihaz detayları.

### POST /api/devices/<device_id>/command
Cihaz komutu gönder.

---

## Sensors

### GET /api/sensors/readings
Sensör okumaları.

### GET /api/sensors/readings?device_id=<id>&hours=24>
Belirli cihazın son 24 saatlik verileri.

---

## Irrigation

### GET /api/irrigation/status
Sulama durumu.

### POST /api/irrigation/start
Sulamayı başlat.

### POST /api/irrigation/stop
Sulamayı durdur.

---

## ML/AI

### POST /api/ml/predict/yield
Verim tahmini.

### POST /api/ml/anomaly/check
Anomali kontrolü.

### POST /api/ml/optimize/irrigation
Sulama optimizasyonu.

---

## Weather

### GET /api/weather/current?lat=<lat>&lon=<lon>
Mevcut hava durumu.

### GET /api/weather/forecast?lat=<lat>&lon=<lon>
5 günlük tahmin.

---

## Notifications

### GET /api/notifications
Bildirimleri listele.

### PUT /api/notifications/<id>/read
Bildirimi okundu olarak işaretle.

### POST /api/notifications/push/subscribe
Push bildirim aboneliği.
