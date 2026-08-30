# 🌱 TOPRAK — Akıllı Tarım İzleme Platformu

ESP32-S3 tabanlı sensörlerle tarım alanlarını izleyen, veri toplayan ve analiz eden tam entegre bir IoT platformu.

Bu sürüm, TarımPlatform projesinin tamamlanmış geliştirme sürümüdür: cihaz yönetimi, parsel/tarla yönetimi, ekim planı, sulama vanaları, bildirimler, analitik, görsel saklama, gerçek donanım (ESP32-S3) entegrasyonu, **WebSocket gerçek zamanlı veri**, **hava durumu entegrasyonu** ve **akıllı sulama önerileri** ile uçtan uca çalışır.

---

## 🚀 Teknolojiler

| Bileşen | Teknoloji |
|---------|-----------|
| Backend | Python 3.12, Flask (Blueprint mimarisi) |
| Veritabanı | MongoDB (time series collections) |
| Kimlik Doğrulama | JWT (kullanıcı) + device-token (cihaz) |
| Frontend | HTML / CSS / JavaScript (vanilla) |
| Gerçek Zamanlı | Flask-SocketIO (WebSocket) |
| Hava Durumu | OpenWeatherMap API |
| Görselleştirme | Chart.js |
| Bildirim | WebSocket + E-posta (SMTP) |
| API Dokümantasyon | Swagger/OpenAPI |
| Donanım | ESP32-S3-DevKitC-1-N32R16V (ESP-IDF 5.x firmware) |
| Test | pytest (+ Flask test client) |
| Konteyner | Docker Compose |
| Güvenlik | Flask-Cors, Flask-Limiter, Security Headers |

---

## ⚙️ Kurulum

### 1. Sanal Ortam Oluşturma

```bash
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # Linux/Mac
```

### 2. Bağımlılıkları Yükleme

```bash
pip install -r requirements.txt        # çalışma zamanı
pip install -r requirements-dev.txt    # test için (pytest)
```

### 3. MongoDB Çalıştırma

```bash
# Yerel MongoDB
mongod --dbpath /path/to/data

# veya Windows servisi
net start MongoDB

# veya Docker ile
docker compose up -d
```

### 4. Ortam Değişkenleri

```bash
copy .env.example .env
```

`.env` dosyasını düzenle:

```env
MONGO_URI=mongodb://localhost:27017/
MONGO_DB_NAME=tarim_web
SECRET_KEY=your-secret-key-change-this

# OpenWeatherMap (opsiyonel - hava durumu için)
WEATHER_API_KEY=your-api-key

# E-posta bildirimleri (opsiyonel)
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password
ALERT_EMAIL=alert@example.com
```

### 5. Uygulamayı Başlatma

```bash
python -m app.main
```

Tarayıcıdan aç: http://127.0.0.1:5000
Sağlık kontrolü: http://127.0.0.1:5000/health
API Dokümantasyonu: http://127.0.0.1:5000/api/docs

---

## 🔌 WebSocket Gerçek Zamanlı Veri

```javascript
const socket = io({ query: { token: 'jwt-token' } });

socket.on('sensor_update', (data) => {
    console.log('Yeni veri:', data.reading);
});

socket.on('notification', (data) => {
    console.log('Yeni bildirim:', data);
});
```

### WebSocket Eventleri

| Event | Açıklama |
|-------|----------|
| `connect` | Bağlantı kuruldu |
| `sensor_update` | Yeni sensör verisi |
| `notification` | Yeni bildirim |
| `subscribe_device` | Cihaz kanalına abone ol |

---

## 🌤️ Hava Durumu API

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/weather/current?lat=X&lon=Y` | Güncel hava durumu |
| GET | `/api/weather/forecast?lat=X&lon=Y` | 5 günlük tahmin |
| GET | `/api/weather/irrigation-advice?lat=X&lon=Y&soil_moisture=Z` | Sulama önerisi |

---

## 📂 Proje Yapısı

```
tarimplatform/
├── app/                          # Flask backend uygulaması
│   ├── authentication/           # login, forgot/
│   ├── core/                     # config, security
│   ├── analytics/                # dashboard özetleri
│   ├── crops/                    # ekim planı
│   ├── devices/                  # cihaz yönetimi
│   ├── farms/                    # çiftlik yönetimi
│   ├── fields/                   # parsel yönetimi
│   ├── irrigation/               # sulama vanaları
│   ├── notifications/            # bildirim sistemi
│   ├── sensors/                  # sensör verileri
│   ├── services/                 # weather.py, websocket.py, notifications.py
│   ├── weather/                  # hava durumu API
│   ├── api/                      # error handlers, swagger docs
│   ├── main.py                   # uygulama giriş noktası
│   └── __init__.py               # app factory
├── frontend/
│   ├── static/                   # CSS, JS, görseller, PWA ikonları
│   └── templates/                # HTML şablonlar
├── mobile/                       # 📱 PWA mobil uygulama (manifest + service worker)
│   ├── index.html                # Mobil ana sayfa
│   ├── manifest.json             # PWA manifest
│   ├── sw.js                     # Service worker (offline cache)
│   └── icons/                    # PWA ikonları (192/512)
├── esp32-s3/                     # ESP32 firmware
├── scripts/                      # yardımcı betikler
├── tests/                        # pytest testleri
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## 📱 Mobil (PWA) Kullanım

Platform, `mobile/` klasöründeki **Progressive Web App** sayesinde telefonda
uygulama gibi çalışır:

1. Backend'i başlat: `python -m app.main` (sunucu `0.0.0.0:5000` — LAN açık)
2. Bilgisayarın IP'sini bul: `ipconfig` → ör. `192.168.1.25`
3. Telefonda aynı Wi-Fi'ye bağlan ve `http://192.168.1.25:5000/mobile` adresini aç
4. Tarayıcı menüsünden **"Ana ekrana ekle / Uygulamayı yükle"** diyerek kur

> ⚠️ HTTPS gerektiren tarayıcılar için `ngrok http 5000` (bkz. `mobile/README.md`).

Detaylar: [mobile/README.md](mobile/README.md)

---

## 📡 API Endpoints

### Kimlik Doğrulama

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| POST | `/api/users/register` | Yeni kullanıcı kaydı |
| POST | `/api/authentication/login` | Giriş (JWT token döner) |

### Sensör Verileri

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| POST | `/api/sensors/data` | Sensör verisi gönder (device-token gerekli) |
| GET | `/api/sensors/data/<device_id>` | Cihazın sensör verilerini getir |

### Hava Durumu

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/weather/current` | Güncel hava durumu |
| GET | `/api/weather/forecast` | 5 günlük tahmin |
| GET | `/api/weather/irrigation-advice` | Sulama önerisi |

### Diğer Endpointler

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/devices` | Cihazları listele |
| POST | `/api/devices/register` | Yeni cihaz kaydı |
| GET/POST | `/api/farms` | Çiftlik listele/oluştur |
| GET/POST | `/api/fields` | Parsel listele/oluştur |
| GET/POST | `/api/crops` | Ekim planı listele/oluştur |
| GET/POST | `/api/irrigation` | Sulama vanaları listele/oluştur |
| GET | `/api/analytics/summary` | Özet istatistikler |
| GET | `/api/notifications` | Bildirimleri listele |

---

## 🔔 Bildirim Sistemi

| Koşul | Eşik | Bildirim |
|-------|------|----------|
| Toprak nemi | < %25 | `alert_soil_low` |
| Sıcaklık | > 40°C | `alert_temp_high` |
| Işık | < 50 | `alert_light_low` |
| Sulama tamamlandı | Vana açılıp kapandı | `alert_irrigation_done` |

> Aynı olay saatte en fazla bir kez bildirilir.

---

## 🔧 Geliştirme Durumu

- [x] WebSocket gerçek zamanlı veri akışı
- [x] OpenWeatherMap hava durumu entegrasyonu
- [x] Akıllı sulama öneri sistemi
- [x] Chart.js ile grafikler
- [x] E-posta bildirimleri
- [x] Swagger API dokümantasyonu
- [x] Cihaz yönetimi
- [x] Tarla & parsel yönetimi
- [x] Bildirim ve analitik servisleri
- [x] ESP32-S3 firmware
- [x] Docker Compose desteği
- [x] pytest testleri
- [x] Rate limiting ve güvenlik başlıkları

---

## 🔒 Güvenlik

- JWT tabanlı kimlik doğrulama
- Device-token ile cihaz doğrulama
- Rate limiting (Flask-Limiter)
- Güvenlik başlıkları (CSP, X-Frame-Options, X-Content-Type-Options)
- CORS yapılandırması

---

## 📝 Lisans

Bu proje eğitim amaçlı geliştirilmiştir.