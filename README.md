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
├── data/                         # 📊 Referans verileri (il/ilçe, ürün bilgileri)
│   ├── sehirler/                 # Türkiye 81 il verisi
│   └── urunler/                  # Tarımsal ürün bilgileri
├── frontend/
│   ├── static/                   # CSS, JS, görseller, PWA ikonları
│   └── templates/                # HTML şablonlar
├── mobile/                       # 📱 PWA mobil uygulama (manifest + service worker)
│   ├── index.html                # Mobil ana sayfa
│   ├── manifest.json             # PWA manifest
│   ├── sw.js                     # Service worker (offline cache)
│   └── icons/                    # PWA ikonları (192/512)
├── esp32-s3/                     # ESP32 firmware
├── scripts/                      # Yardımcı betikler
│   ├── backup/                   # Yedekleme betikleri
│   │   ├── backup_mongo.bat
│   │   └── backup_mongo.sh
│   ├── dev/                      # Geliştirme betikleri
│   │   ├── seed_demo.py          # Demo veri
│   │   ├── generate_pwa_icons.py # PWA ikon üretici
│   │   ├── serial_monitor.py     # Seri port monitörü
│   │   └── ...                   # Diğer geliştirme betikleri
│   └── setup/                    # Kurulum ve yapılandırma
│       ├── server_setup.sh       # VPS tek komut kurulum
│       ├── start_remote.bat      # ngrok ile internete aç
│       ├── publish_link.py       # Link yayıncı
│       └── sehirler_ilceler.py   # İl/ilçe listesi
├── tests/                        # pytest testleri
├── docker/                       # Docker yapılandırmaları
│   ├── Dockerfile                # tek API imajı (geliştirme + üretim)
│   ├── gunicorn.conf.py          # üretim WSGI ayarları (eventlet worker)
│   └── nginx.conf                # reverse proxy (WebSocket + gzip + cache)
├── docker-compose.yml            # geliştirme ortamı (Mongo + API + mongo-express)
├── docker-compose.prod.yml       # üretim ortamı (Nginx + Redis + şifreli Mongo)
├── wsgi.py                       # WSGI giriş noktası (gunicorn: wsgi:app)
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

## 🗄️ Yedekleme ve İzleme

### MongoDB Yedeği (üretim)
```bash
bash scripts/backup/backup_mongo.sh        # anlık yedek → backups/mongo_*.gz
```
Otomatikleştir (her gece 03:00, son 14 yedek tutulur):
```bash
crontab -e
0 3 * * * cd /root/toprak && bash scripts/backup/backup_mongo.sh >> backups/cron.log 2>&1
```
Geri yükleme: `gunzip -c backups/mongo_XXX.gz | docker exec -i toprak-mongo mongorestore --archive --nsInclude=tarim_web.*`

Geliştirmede (Windows): `scripts\\backup\\backup_mongo.bat`

### Site Ayakta mı? (Ücretsiz İzleme)
1. [UptimeRobot.com](https://uptimerobot.com) ücretsiz hesabı aç
2. **Add Monitor → HTTP(s)** → URL: `http://<SUNUCU_IP>/health`
3. Site düşerse e-posta/SMS uyarısı gelir (5 dakikalık kontrol aralığı)

---

## ☁️ Ücretsiz Sunucu Kurulumu (Oracle Cloud Always Free)

Platform **tamamen ücretsiz** altyapıyla binlerce kullanıcıyı kaldıracak
şekilde kuruluabilir. Mimari:

```
Kullanıcılar → Nginx (:80) → Gunicorn (eventlet, çoklu worker)
                                 ├── MongoDB  (dışa kapalı + şifreli)
                                 └── Redis    (WebSocket kuyruk + rate-limit)
```

### 1. Oracle Cloud hesabı (Always Free)

1. https://cloud.oracle.com → **"Start for free"** ile kaydol (kart doğrulaması ister ama **ücret çekilmez**, Always Free kalıcıdır).
2. Konsolda: **Compute → Instances → Create Instance**
   - **Shape:** `Ampere A1 (ARM)` — **4 OCPU + 24 GB RAM** seçilebilir (Always Free limiti).
   - **OS:** Ubuntu 22.04+
   - SSH anahtarını ekle, **Public IP**'yi not et.
3. **Networking → Security List** → Inbound Rule ekle: kaynak `0.0.0.0/0`, port `80` (ve `443`).

### 2. Sunucu kurulumu (tek komut)

```bash
ssh ubuntu@<SUNUCU_IP>
git clone <REPO_URL> ~/toprak
cd ~/toprak
bash scripts/server_setup.sh          # Docker + firewall + swap otomatik
```

### 3. Ortam değişkenleri

```bash
cp .env.example .env
nano .env
```

Zorunlu alanlar:

```env
SECRET_KEY=<python3 -c "import secrets; print(secrets.token_hex(32))">
MONGO_USER=toprak
MONGO_PASSWORD=<güçlü-bir-şifre>
GUNICORN_WORKERS=9        # 4 vCPU için önerilen: 9 (cpu*2+1)
```

### 4. Başlatma

```bash
docker compose -f docker-compose.prod.yml up -d --build
curl http://localhost/health        # {"status":"ok",...} beklenir
```

Tarayıcıdan `http://<SUNUCU_IP>` ile erişilir — mobil için `/mobile`.
Logları izlemek için: `docker compose -f docker-compose.prod.yml logs -f api`

### 5. Kapasite notu (binlerce kullanıcı)

| Bileşen | Ayar | Neden |
|---------|------|-------|
| Gunicorn | eventlet worker, 9 process | Her worker binlerce eşzamanlı WebSocket bağlantısı kaldırır |
| Redis | Socket.IO mesaj kuyruğu (`/0`) | Çoklu worker'da `sensor_update`/`notification` olayları tüm kullanıcılara iletilir |
| Redis | Flask-Limiter deposu (`/1`) | Rate-limit sayaçları tüm worker'lar arasında paylaşılır |
| Nginx | WebSocket upgrade + gzip + `limit_req` | Aynı anda binlerce bağlantı + bant genişliği koruması |
| Mongo | root şifreli, portu dışa kapalı | Veritabanı sadece iç ağda |

### 6. HTTPS (ücretsiz, önerilen)

Alan adı alıp Cloudflare'in **ücretsiz planına** ekleyin; proxy (turuncu bulut)
açıkken Nginx önünde otomatik HTTPS sağlanır. Alternatif: sunucuda
`certbot` ile Let's Encrypt (ücretsiz).

### 7. Güncelleme / yeniden başlatma

```bash
cd ~/toprak && git pull
docker compose -f docker-compose.prod.yml up -d --build   # kesintisiz yeniden başlar
docker compose -f docker-compose.prod.yml down            # durdur
```

> 💡 Sunucu yokken bile denemek: kendi PC'nizde `docker compose -f docker-compose.prod.yml up -d --build` → `http://localhost`.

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
- [x] Üretim sunucu kurulumu (Gunicorn + eventlet + Nginx + Redis)
- [x] Oracle Cloud Always Free rehberi (ücretsiz, binlerce kullanıcı kapasitesi)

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
## 🔐 Güvenlik Notları

- **ESP32 cihazları** varsayılan olarak HTTP ile bağlanır (LAN içi geliştirme içindir). Üretimde cihaz trafiğini TLS (HTTPS) arkasına alın veya cihazları yalnızca izole/VPN'li ağda çalıştırın; device-token düz HTTP üzerinde ağda görünür.
- **Refresh token'lar** sunucu tarafında iptal edilebilir: logout ve token rotation sonrası jti evoked_tokens koleksiyonuna yazılır (MongoDB TTL indeksi ile eski kayıtlar otomatik silinir).
- **Şifre sıfırlama kodları** 15 dakika geçerli ve tek kullanımlıktır; şifreleme hash'li saklanır (eset_code_hash).
- Üretimde bağımlılık güvenlik taraması CI'da pip-audit ile yapılır; testler kapsam eşiğiyle (--cov-fail-under=60) çalışır.

**Backup doğrulaması:** Yedek alındıktan sonra dönemsel olarak geri yükleme tatbikatı yapın:

````powershell
gunzip -c backups/mongo_XXX.gz | docker exec -i toprak-mongo mongorestore --archive --drop --nsInclude=tarim_web.*
# ardindan /health ve dashboard kontrolu yapin
````
