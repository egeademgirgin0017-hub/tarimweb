# TOPRAK — Akıllı Tarım İzleme Platformu

ESP32-S3 tabanlı sensörlerle tarım alanlarını izleyen, veri toplayan ve
analiz eden tam entegre bir IoT platformu.

# Teknolojiler

- **Backend:** Python 3.12, Flask (Blueprint mimarisi)
- **Veritabanı:** MongoDB (time series collections)
- **Kimlik doğrulama:** JWT (kullanıcı) + benzersiz device-token (cihaz)
- **Frontend:** HTML / CSS / JavaScript (vanilla)
- **Donanım:** ESP32-S3-DevKitC-1-N32R16V

# Kurulum

1. Python 3.12 sanal ortamını oluştur ve etkinleştir
2. `pip install -r requirements.txt`
3. MongoDB'yi yerel olarak çalıştır (`mongodb://localhost:27017/`)
4. `.env.example` dosyasını `.env` olarak kopyala, kendi `SECRET_KEY` ve `MONGO_URI` değerlerini gir
5. `python -m app.main` ile sunucuyu başlat
6. Tarayıcıdan `http://127.0.0.1:5000` adresine git

# Proje yapısı
app/
├── api, core, models, schemas, services
├── database, authentication, users, devices
├── sensors, farms, fields, analytics
├── images, notifications, utilities
frontend/
├── templates/ (login, register, dashboard)
└── static/

## Durum

Aktif geliştirme aşamasında. Temel kullanıcı, cihaz, sensör ve tarla
sistemleri çalışır durumda.