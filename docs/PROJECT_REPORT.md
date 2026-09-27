    # TOPRAK Platform - Gelişmiş Proje Raporu

## 📊 Proje İstatistikleri

| Metrik | Değer |
|--------|-------|
| Toplam Python Dosyası | 132 (app/) + 53 (tests) = 185 |
| Modül Sayısı | 33 (app/) + 1 (ai/) |
| Test Dosyası | 54 (`test_*.py`; E2E Playwright/Locust hariç; 10 E2E testi skip) |
| Template Sayfası | 25 |
| CSS | 1 kaynak (`style.css`, ~12.182 satır) + üretilen `style.min.css` / `.gz` |
| JS Dosyası | 4 (app.js, theme.js, ai-widget.js, push-client.js) |
| Route / Blueprint | 227 route / 37 blueprint |
| Docker Servisi | 8 (app, mongo, redis, nginx, grafana, prometheus, loki, mosquitto) |
| CI/CD Pipeline | 2 (ci.yml, ci-cd.yml) |
| ESP32 Dosyası | 1552 |

## 🏗️ Mimari Yapı

### Backend (Flask + MongoDB + Redis)
```
app/
├── admin/          # Admin paneli (RBAC, OTA, audit log)
├── analytics/      # Analitik ve raporlama
├── api/            # REST API (Swagger, GDPR, backup)
├── authentication/ # Kimlik doğrulama (2FA, OAuth)
├── automation/     # Otomasyon kuralları
├── compare/        # Karşılaştırma araçları
├── core/           # Çekirdek servisler (config, auth, security)
├── crops/          # Mahsul yönetimi
├── database/       # Veritabanı (migrations, seed)
├── devices/        # Cihaz yönetimi
├── email_templates/# E-posta şablonları
├── excel_export/   # Excel çıktıları
├── export/         # Veri dışa aktarma
├── farms/          # Çiftlik yönetimi
├── fields/         # Tarla yönetimi
├── images/         # Görsel yönetimi
├── iot/            # IoT protokolleri (MQTT, WebSocket)
├── irrigation/     # Sulama yönetimi
├── map/            # Harita servisleri
├── ml/             # Makine öğrenmesi
├── models/         # Veri modelleri (indexes)
├── monitoring/     # İzleme ve alerting
├── notifications/  # Bildirim sistemi
├── push/           # Push bildirimler (Web Push)
├── reports/        # Raporlama
├── schemas/        # Doğrulama şemaları
├── search/         # Arama servisleri
├── sensors/        # Sensör yönetimi
├── services/       # İş mantığı servisleri
├── users/          # Kullanıcı yönetimi
├── utilities/      # Yardımcı araçlar
└── weather/        # Hava durumu servisleri
```

### Frontend
```
frontend/
├── static/
│   ├── css/style.css      # Ana stil — KAYNAK (~12.182 satır)
│   ├── css/style.min.css  # Üretilen (commit edilir) + style.min.css.gz
│   └── js/
│       ├── app.js        # Ana uygulama
│       └── theme.js      # Karanlık mod yöneticisi
└── templates/            # 25 HTML şablon
```

> **CSS hattı:** Template'ler ve service worker `style.min.css`'i referans eder.
> Kaynağı değiştirdikten sonra `python scripts/minify_css.py` çalıştırıp üretilen
> dosyaları commit edin; CI (`scripts/minify_css.py --check`) bayat dosyayı yakalar.
> nginx `gzip_static on` ile hazır `.gz` dosyasını anlık sıkıştırma maliyeti olmadan sunar.

### AI/ML
```
ai/
├── api/dashboard.py      # AI dashboard endpoints
├── data/collector.py     # Veri toplama
├── models/               # Eğitilmiş modeller (.pkl)
├── services/             # AI servisleri (crop, irrigation, anomaly)
└── training/train_models.py  # ML eğitim pipeline
```

## ✅ Tamamlanmış Özellikler

### Backend
- [x] Flask + MongoDB + Redis mimarisi
- [x] JWT tabanlı kimlik doğrulama
- [x] 2FA (TOTP) desteği
- [x] Rate limiting (Flask-Limiter)
- [x] CORS desteği
- [x] CSRF koruması
- [x] WebSocket desteği
- [x] Admin paneli (RBAC)
- [x] OTA (Over-The-Air) güncelleme
- [x] Audit log sistemi
- [x] Swagger API dokümantasyonu
- [x] GDPR uyumluluk
- [x] Yedekleme sistemi
- [x] Monitoring (Prometheus + Grafana)
- [x] Push bildirimler (Web Push)
- [x] E-posta bildirimleri
- [ ] Excel export — ⚠️ **27.09.2026 ölçümü: uç 200 dönüyor ama tüm sayfalar yalnızca
      başlık satırı.** `owner_id` sorgusu gerçek şemadaki `user_id` ile eşleşmiyor;
      sheet'ler boş geliyor (kanıt: `GUNLUK_KONTROL.md` 9.20). Düzeltilene kadar
      "tamam" işaretlenemez.
- [ ] Raporlama (PDF) — ⚠️ **27.09.2026 ölçümü: PDF üretiliyor ama içi boş.**
      `db.sensor_data` + `owner_id` sorgusu veri bulamıyor; `/api/reports/farm-summary`
      parametresiz **400**, `farm_id` ile **404** dönüyor (kanıt: `GUNLUK_KONTROL.md` 9.20).
- [x] Hava durumu entegrasyonu
- [x] Harita servisleri
- [x] Arama servisleri
- [x] Otomasyon kuralları
- [x] Karşılaştırma araçları
- [x] Sensör yönetimi
- [x] Sulama yönetimi
- [x] Mahsul yönetimi
- [x] Çiftlik yönetimi
- [x] Tarla yönetimi
- [x] Cihaz yönetimi
- [x] Kullanıcı yönetimi

### Frontend
- [x] 24 HTML şablon
- [x] Kapsamlı CSS (484 satır)
- [x] Karanlık mod desteği
- [x] Responsive tasarım
- [x] WebSocket gerçek zamanlı veri
- [x] Chart.js entegrasyonu

### DevOps
- [x] Docker Compose (8 servis)
- [x] Nginx reverse proxy
- [x] Gunicorn production server
- [x] GitHub Actions CI/CD
- [x] Prometheus monitoring
- [x] Grafana dashboard
- [x] Loki logging
- [x] automated backups

### Test
- [x] 54 test dosyası (`test_*.py`), **943 test** toplanır — 933 geçer, 10 skip (E2E)
- [x] Unit testler
- [x] Entegrasyon testleri
- [x] E2E testler (Playwright, canlı sunucu gerektirir)
- [x] Load testler (Locust)
- [x] Güvenlik testleri
- [x] Smoke testler
- [x] Ölçülen coverage: **%73.5** (`app/` + `ai/` paketleri) — `pytest tests/ --cov=app --cov=ai`

## 🔧 Geliştirme Ortamı

### Kurulum
```bash
# Sanal ortam oluştur
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Bağımlılıkları kur
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Veritabanını başlat
python scripts/init_db.py

# Sunucuyu çalıştır
python wsgi.py
```

### Test Çalıştırma
```bash
# Tüm testler
python -m pytest tests/ -v

# Spesifik test
python -m pytest tests/test_frontend_smoke.py -v

# Coverage raporu
python -m pytest tests/ --cov=app --cov-report=html
```

### Docker ile Çalıştırma
```bash
docker-compose up -d
```

## 📈 Performans

Aşağıdaki değerler gerçek ölçümlere dayanır (uydurma hedef değil):

- Test coverage: %73.5 (`pytest --cov=app --cov=ai`; 8.814 statement, 2.333 missed)
- Test suite: 943 test (933 geçer + 10 skip; unit + entegrasyon). E2E Playwright testleri canlı sunucu
  gerektirdiği için varsayılan olarak skip edilir.
- Response time hedefi: < 200ms (p95) — CI eşiği `ci.yml` içinde yönetilir.
- Load test: `locust -f tests/load/locustfile.py` (100 kullanıcı / 60s senaryosu).
- CI coverage eşiği: %70 ratchet (`ci.yml` → `--cov-fail-under=70`; ölçülen %73.5).

## 🔐 Güvenlik

- JWT authentication
- 2FA (TOTP)
- Rate limiting
- CORS protection
- CSRF protection
- Input validation
- SQL injection protection
- XSS protection
- Security headers
- HTTPS enforcement
- Audit logging

## 📝 Dokümantasyon

- API docs (Swagger UI)
- Architecture docs (ADR)
- Deployment docs
- User guides
- Developer guides

## 🚀 Production Deployment

```bash
# Production build
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# SSL sertifikası
certbot --nginx -d yourdomain.com

# Monitoring
# Grafana: http://localhost:3000
# Prometheus: http://localhost:9090
```

## 📞 Destek

- Documentation: docs/
- Issues: GitHub Issues
- Email: info@toprak.example
