# 🌱 TOPRAK — Akıllı Tarım İzleme Platformu

ESP32-S3 tabanlı sensörlerle tarım alanlarını izleyen, veri toplayan ve analiz eden tam entegre bir IoT platformu.

Bu sürüm, TarımPlatform projesinin tamamlanmış geliştirme sürümüdür: cihaz yönetimi, parsel/tarla yönetimi, ekim planı, sulama vanaları, bildirimler, analitik, görsel saklama ve gerçek donanım (ESP32-S3) entegrasyonuyla uçtan uca çalışır.

---

## 🚀 Teknolojiler

| Bileşen | Teknoloji |
|---------|-----------|
| Backend | Python 3.12, Flask (Blueprint mimarisi) |
| Veritabanı | MongoDB (time series collections) |
| Kimlik Doğrulama | JWT (kullanıcı) + device-token (cihaz) |
| Frontend | HTML / CSS / JavaScript (vanilla) |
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
docker compose -f docker/docker-compose.yml up -d mongo
```

### 4. Ortam Değişkenleri

```bash
copy .env.example .env
```

`.env` dosyasını düzenle:

```
MONGO_URI=mongodb://localhost:27017/
MONGO_DB_NAME=tarim_web
SECRET_KEY=change-me-to-a-random-hex-string
```

### 5. Uygulamayı Başlatma

```bash
python -m app.main
```

Tarayıcıdan aç: http://127.0.0.1:5000
Sağlık kontrolü: http://127.0.0.1:5000/health

> Hazır başlangıç betikleri `starting_point/` klasöründedir (start_all.bat vb.).

---

## 🧪 Testler

Testler ayrı bir `tarim_web_test` veritabanı kullanır (MongoDB çalışıyor olmalı):

```bash
python -m pytest tests -v
```

Test kapsamı:
- Kullanıcı kimlik doğrulama (register, login, forgot/reset password)
- Çiftlik, parsel, ekin ve cihaz CRUD işlemleri
- Sensör veri akışı ve simülasyon
- Bildirim ve analitik servisleri
- Frontend smoke testleri

---

## 🐳 Docker ile Çalıştırma

MongoDB ve API birlikte ayağa kalkar:

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

Servisler:
- **MongoDB**: `mongodb://localhost:27017` (volume: `mongo_data`)
- **API**: `http://localhost:5000`

---

## 💾 Veritabanı

`app/models/__init__.py` tüm koleksiyonları ve indeksleri tanımlar; uygulama başlarken `init_db_indexes()` çağrılır.

### Koleksiyonlar

| Koleksiyon | Açıklama |
|------------|----------|
| `users` | Kullanıcı hesapları |
| `devices` | ESP32 cihaz kayıtları |
| `sensor_data` | Sensör okumaları (time series) |
| `farms` | Çiftlik bilgileri |
| `fields` | Parsel bilgileri |
| `crops` | Ekim planı |
| `irrigation` | Sulama vanaları |
| `notifications` | Kullanıcı bildirimleri |
| `images` | GridFS görsel saklama |

---

## 📂 Proje Yapısı

```
tarimplatform/
├── app/                          # Flask backend uygulaması
│   ├── authentication/           # login, forgot/reset password (JWT)
│   ├── users/                    # kayıt, profil, ayar toggles
│   ├── devices/                  # cihaz kaydı, listeleme
│   ├── sensors/                  # veri kabulü (device-token), simülasyon, okuma
│   ├── farms/                    # tarla CRUD
│   ├── fields/                   # tarla parseli CRUD
│   ├── crops/                    # ekim planı
│   ├── irrigation/               # sulama vanaları
│   ├── analytics/                # özet istatistik, zaman serisi
│   ├── notifications/            # bildirim listeleme / okundu işaretleme
│   ├── images/                   # GridFS görsel saklama
│   ├── services/                 # iş mantığı (eşik değerlendirme, bildirim üretimi)
│   ├── schemas/                  # istek doğrulama yardımcıları
│   ├── models/                   # koleksiyon + indeks tanımları
│   ├── utilities/                # JSON/ObjectId yardımcıları
│   ├── api/                      # JSON hata yanıtları
│   ├── core/                     # config, JWT/device-token guard'ları
│   ├── database/                 # MongoDB bağlantısı
│   └── __init__.py               # Flask app factory
│
├── frontend/                     # Web arayüzü
│   ├── templates/                # login, register, dashboard, cihazlar, ekim-plani,
│   │                             # sulama, ayarlar, sifremi-unuttum
│   └── static/                   # session.js (auth yardımcıları)
│
├── esp32-s3/                     # ESP32-S3 firmware
│   └── esp/toprak_firmware/      # ESP-IDF firmware (WiFi + sensör + HTTP POST)
│
├── tests/                        # pytest API testleri
│   ├── conftest.py
│   ├── test_auth_users.py
│   ├── test_farms_fields_crops_devices.py
│   ├── test_frontend_smoke.py
│   ├── test_sensors_irrigation_notifications.py
│   └── test_utilities_services.py
│
├── docker/                       # Docker yapılandırması
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── scripts/
│   └── seed_demo.py              # demo veri üretici
│
├── starting_point/               # Windows yardımcı betikleri
├── test-requests/                # örnek API istekleri (JSON)
├── requirements.txt              # çalışma zamanı bağımlılıkları
├── requirements-dev.txt          # geliştirme bağımlılıkları
├── .env.example                  # ortam değişkenleri şablonu
└── README.md                     # bu dosya
```

---

## 🔌 API Dokümantasyonu

### Kimlik Doğrulama

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| POST | `/api/users/register` | Yeni kullanıcı kaydı |
| POST | `/api/users/login` | Giriş (JWT token döner) |
| POST | `/api/authentication/login` | Alternatif giriş endpoint'i |
| POST | `/api/authentication/forgot` | Şifre sıfırlama isteği |
| POST | `/api/authentication/reset` | Şifre sıfırlama |

### Cihaz Yönetimi

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/devices` | Cihazları listele |
| POST | `/api/devices/register` | Yeni cihaz kaydı |

### Sensör Verileri

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| POST | `/api/sensors/data` | Sensör verisi gönder (device-token gerekli) |
| GET | `/api/sensors/data/<device_id>` | Cihazın sensör verilerini getir |
| POST | `/api/sensors/simulate` | Simüle edilmiş sensör verisi oluştur |

### Tarım Yönetimi

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET/POST | `/api/farms` | Çiftlik listele/oluştur |
| GET/POST | `/api/fields` | Parsel listele/oluştur |
| GET/POST | `/api/crops` | Ekim planı listele/oluştur |
| GET/POST | `/api/irrigation` | Sulama vanaları listele/oluştur |

### Analitik

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/analytics/summary` | Özet istatistikler |
| GET | `/api/analytics/readings` | Zaman serisi okumaları |
| GET | `/api/analytics/crops` | Ekim analitiği |

### Bildirimler

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| GET | `/api/notifications` | Bildirimleri listele |
| PATCH | `/api/notifications/<id>` | Bildirimi okundu olarak işaretle |
| PATCH | `/api/notifications/read-all` | Tüm bildirimleri okundu işaretle |

### Görsel Yönetimi

| Metod | Endpoint | Açıklama |
|-------|----------|----------|
| POST | `/api/images/upload` | Görsel yükle (GridFS) |
| GET | `/api/images/<id>` | Görsel getir |

---

## 🔔 Bildirim Sistemi

Sensör okumaları kullanıcı ayarlarındaki eşiklerle karşılaştırılır:

| Koşul | Eşik | Bildirim |
|-------|------|----------|
| Toprak nemi | < %25 | `alert_soil_low` |
| Sıcaklık | > 40°C | `alert_temp_high` |
| Işık | < 50 | `alert_light_low` |
| Sulama tamamlandı | Vana açılıp kapandı | `alert_irrigation_done` |

> Aynı olay saatte en fazla bir kez bildirilir.

---

## 🔧 Geliştirme Durumu

- [x] Ayarlar sistemi: kullanıcı ve cihaz bazlı yapılandırma
- [x] Cihaz yönetimi: ESP32 tabanlı cihazların takibi (tüm/sahte veri)
- [x] Tarla & parsel yönetimi, ekim planı, sulama vanaları
- [x] Bildirim ve analitik servisleri
- [x] ESP32-S3 firmware: WiFi + DHT11 + toprak nemi/ışık ADC + HTTP POST
- [x] GridFS görsel saklama
- [x] Docker Compose desteği
- [x] pytest testleri
- [x] Rate limiting ve güvenlik başlıkları

---

## 📊 Demo Veri Oluşturma

```bash
python scripts/seed_demo.py
```

Betik, `test-requests/` klasöründeki JSON dosyalarını kullanarak:
1. Yeni kullanıcı kaydı oluşturur
2. Giriş yaparak JWT token alır
3. Çiftlik ve cihaz kaydeder
4. 12 adet simüle edilmiş sensör verisi gönderir

Demo giriş bilgileri:
- E-posta: `ciftci2@test.com`
- Şifre: `12345678`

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
