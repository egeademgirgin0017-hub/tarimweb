## 🌱 TOPRAK — Akıllı Tarım İzleme Platformu
ESP32-S3 tabanlı sensörlerle tarım alanlarını izleyen, veri toplayan ve analiz eden tam entegre bir IoT platformu.
Bu sürüm, TarımPlatform projesinin güncel geliştirme aşamasını temsil eder. Amaç, temel sistem iskeletini koruyarak cihaz yönetimi, ekipman takibi, sulama sistemleri ve ayarlar gibi bölümleri genişletmek ve ileride gerçek donanım entegrasyonlarına hazır bir altyapı oluşturmaktır.

## 🚀 Teknolojiler
Backend: Python 3.12, Flask (Blueprint mimarisi)

Veritabanı: MongoDB (time series collections)

Kimlik doğrulama: JWT (kullanıcı) + device-token (cihaz)

Frontend: HTML / CSS / JavaScript (vanilla)

Donanım: ESP32-S3-DevKitC-1-N32R16V

## ⚙️ Kurulum
Python 3.12 sanal ortamını oluştur ve etkinleştir:

bash
python -m venv venv
source venv/bin/activate   # Linux/Mac
venv\Scripts\activate      # Windows
Gerekli paketleri yükle:

bash
pip install -r requirements.txt
MongoDB’yi yerel olarak çalıştır:

bash
mongod --dbpath /path/to/data
Varsayılan bağlantı: mongodb://localhost:27017/

Ortam değişkenlerini ayarla:

bash
cp .env.example .env
.env dosyasında kendi SECRET_KEY ve MONGO_URI değerlerini gir.

Sunucuyu başlat:

bash
python -m app.main
Tarayıcıdan aç:
http://127.0.0.1:5000

## 📂 Proje Yapısı
Kod
app/
├── api, core, models, schemas, services
├── database, authentication, users, devices
├── sensors, farms, fields, analytics
├── images, notifications, utilities
frontend/
├── templates/ (login, register, dashboard)
└── static/
## 🔧 Güncel Geliştirme Durumu
Ayarlar sistemi: kullanıcı ve cihaz bazlı yapılandırma

Cihaz yönetimi: ESP32 tabanlı cihazların takibi

Ekipman sistemi: pompalar, vanalar, sensörler için mantıksal yönetim

Sulama sistemi: HTML arayüzleri + ileride otomatik sulama entegrasyonu

Fake veri sistemi: geliştirme/test için demo veriler

Entegrasyon altyapısı: backend ↔ veritabanı ↔ cihaz iletişimi