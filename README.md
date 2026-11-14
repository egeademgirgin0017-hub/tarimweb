                                                                                                                                                                                                                                                                                   # 🌾 TOPRAK - Tarım Platformu

Modern tarım yönetim platformu - IoT sensörler, sulama yönetimi, hava durumu entegrasyonu ve daha fazlası.

## 🚀 Hızlı Başlangıç

### Gereksinimler
- Docker & Docker Compose
- Python 3.12+
- MongoDB 7+
- Redis 7+

### Kurulum

```bash
# Repository'yi klonla
git clone https://github.com/your-org/tarimplatform.git
cd tarimplatform

# Environment dosyasını oluştur
cp .env.example .env
# .env dosyasını düzenle

# Docker ile başlat
docker-compose up -d

# Veritabanı index'lerini oluştur
docker-compose exec api python scripts/optimize_db.py
```

### Geliştirme Ortamı

```python
# Sanal ortam oluştur
python -m venv venv
source venv/bin/activate  # Linux/Mac
# veya
venv\Scripts\activate  # Windows

# Bağımlılıkları yükle
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Geliştirme sunucusunu başlat (tek entry-point: wsgi.py; yerel port 8090, Windows dahil)
python wsgi.py
```

**CSS kaynağını (`frontend/static/css/style.css`) değiştirdiyseniz:**
üretilen `style.min.css` (+ `.gz`) dosyaları commit edilir ve template'ler ile
service worker bunları referans eder. Bu yüzden kaynağı düzenledikten sonra:

```bash
python scripts/minify_css.py          # style.min.css + style.min.css.gz üretir
python scripts/minify_css.py --check  # yalnızca doğrular (diske yazmaz) — CI'da çalışır
```

## 📁 Proje Yapısı

```
tarimplatform/
├── app/                    # Ana uygulama kodu
│   ├── authentication/     # Kimlik doğrulama
│   ├── core/              # Yapılandırma ve yardımcılar
│   ├── devices/           # IoT cihaz yönetimi
│   ├── farms/             # Çiftlik yönetimi
│   ├── fields/            # Tarla yönetimi
│   ├── irrigation/        # Sulama sistemi
│   ├── sensors/           # Sensör verileri
│   ├── services/          # İş mantığı servisleri
│   │   ├── cache.py       # Redis cache
│   │   ├── monitoring.py  # Metrikler ve izleme
│   │   └── optimization.py # DB optimizasyonu
│   └── weather/           # Hava durumu entegrasyonu
├── docker/                # Docker yapılandırmaları
├── monitoring/            # Prometheus/Grafana yapılandırması
├── scripts/               # Yardımcı scriptler
│   ├── backup.sh          # Veritabanı yedekleme
│   ├── security_scan.sh   # Güvenlik taraması
│   └── optimize_db.py     # DB optimizasyonu
├── tests/                 # Test dosyaları
└── frontend/              # Ön uç dosyaları
```

## 🔒 Güvenlik

### Rate Limiting
- **Nginx seviyesi:** 10 istek/saniye (API), 5 istek/dakika (Login)
- **Flask seviyesi:** 200 istek/dakika varsayılan limit
- **Redis-backed:** Çoklu worker desteği

### DDoS Koruması
- Nginx `limit_req` ve `limit_conn` modülleri
- Slowloris saldırılarına karşı timeout sınırları
- Buffer overflow koruması
- Kötü niyetli User-Agent filtreleme

### Güvenlik Başlıkları
- Content-Security-Policy (CSP)
- Strict-Transport-Security (HSTS)
- X-Frame-Options: DENY
- X-Content-Type-Options: nosniff

## 📊 Monitoring

### Prometheus + Grafana
```bash
# Monitoring stack'ini başlat (prod compose profile'i ile)
docker-compose -f docker-compose.prod.yml --profile monitoring up -d

# Dashboard'lara erişim
# Prometheus: http://localhost:9090
# Grafana: http://localhost:3001 (admin/admin123)
```

### Health Check
```bash
# Basit sağlık kontrolü (MongoDB + Redis + WebSocket)
curl http://localhost:8090/health

# Detaylı sağlık kontrolü (CPU, RAM, Disk, Cache, Uptime)
curl http://localhost:8090/health/detailed

# Örnek yanıt:
# {
#   "status": "healthy",
#   "mongo": { "status": "healthy" },
#   "redis": { "status": "healthy", "version": "7.4.11" },
#   "websocket": true
# }
```

### Metrics (Prometheus formatı)
```bash
curl http://localhost:8090/metrics
```

## 📝 Logging & Log Rotation

Uygulama merkezi log yapılandırmasına sahiptir (`app/core/logging.py`):

| Hedef | Açıklama |
|-------|----------|
| `logs/app.log` | Günlük rotasyon (30 gün tutulur, `app.log.2026-09-05` formatında) |
| `logs/app_size.log` | Boyut tabanlı rotasyon (10 MB, 5 dosya) — yedek güvence |
| Konsol (stdout) | Docker/systemd görünürlüğü (aynı format, aynı seviye) |

Her kayıt şu formatı taşır: `zaman | seviye | logger | correlation_id | mesaj`.
`correlation_id`, istek başına üretilen ve `X-Correlation-ID` başlığı ile istemciye
de döndürülen izleme kimliğidir. `init_logging` idempotenttir: `create_app()` birden
çok kez çağrılsa bile handler'lar çoğaltılmaz.

Yapılandırma `.env` dosyasından:
```bash
LOG_DIR=logs
LOG_LEVEL=INFO          # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_LEVEL_NOISY=WARNING # urllib3, requests, werkzeug, socketio, engineio
```

## 🧪 Test Çalıştırma

```python
# Tüm testler
pytest tests/

# Coverage ile
pytest tests/ --cov=app --cov-report=html

# Load test
locust -f tests/load_test.py --host=http://localhost:8000
```

> **Not:** Test suite'i **2.809 test** toplar (yerel tam koşu: 2.793 geçer + 16 skip; E2E Playwright
> testleri canlı sunucu gerektirdiğinden varsayılan olarak skip edilir).
> Coverage eşiği `ci.yml` içinde `--cov-fail-under=70` ile yönetilir (yalnızca yükseltilir,
> asla düşürülmez). Son yerel ölçüm (05.10.2026, `--cov-branch`): satır **%87,7**,
> branch **%76,3**, kombine **%85,5** (`app/` + `ai/`, 0 başarısız test). Günlük takip: [GUNLUK_KONTROL.md](docs/GUNLUK_KONTROL.md).


## 🔧 Bakım

### Veritabanı Yedekleme (Python)
```bash
# Tek seferlik tam yedek (BackupManager.backup_all: mongodump + gzip, 30 gün saklama)
python scripts/backup_manager.py
```

Programatik kullanım: `from scripts.backup_manager import BackupManager` — sınıf
metotları (`backup_mongodb`, `backup_redis`, geri yükleme) doğrudan çağrılabilir.

### Veritabanı Geri Yükleme (Shell)
```bash
# Son yedeği geri yükle
./scripts/restore.sh
```
> Not: Yedekleme `scripts/backup_manager.py` üzerinden yapılır (bkz. yukarıdaki Python bölümü).

### Veritabanı Optimizasyonu
```bash
python scripts/optimize_db.py
```

### Güvenlik Taraması
```bash
# Bandit (CI ile aynı komut)
python -m bandit -r app -c pyproject.toml

# Bağımlılık CVE taraması (CI ile aynı komut)
python -m pip_audit -r requirements-dev.lock
```

## 📈 Performans

### MongoDB Index'ler
Tüm koleksiyonlar için optimize edilmiş index'ler:
- Compound index'ler sık kullanılan sorgular için
- TTL index'ler eski veri temizliği için
- Text index'ler arama işlemleri için

### Cache Stratejisi
- Redis-backed API response cache
- 5 dakika varsayılan TTL
- Otomatik cache invalidation

### Response Time Hedefleri
- API: < 200ms (p95)
- Dashboard: < 500ms
- Sensor data: < 100ms

## 🚀 Production Deployment

### Redis (Şifreli) — Geliştirme Ortamı
```bash
docker run -d -p 6379:6379 redis:7-alpine \
  redis-server --requirepass YOUR_REDIS_PASSWORD_HERE
```

### Docker Compose (Production)
```bash
# Production image oluştur ve stack'i başlat
docker-compose -f docker-compose.prod.yml up -d

# Monitoring eklentileri ile (Prometheus + Grafana)
docker-compose -f docker-compose.prod.yml --profile monitoring up -d
```

### Gunicorn (Çoklu worker)
```bash
# doğrudan üretim WSGI sunucusu (Dockerfile.prod CMD ile aynı)
gunicorn -c docker/gunicorn.conf.py wsgi:app
```

## 📝 Dokümantasyon

- **API Dokümantasyonu:** endpoint'ler ve kullanım örnekleri için [`docs/API.md`](docs/API.md).
- **Mimari:** paket yapısı, process model ve güvenlik duruşu için [`ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- Swagger arayüzü: uygulama ayağa kalkınca `/api/docs` adresinde etkileşimli API şeması.

## 🤝 Katkıda Bulunma

1. Fork yapın
2. Feature branch oluşturun (`git checkout -b feature/amazing-feature`)
3. Commit edin (`git commit -m 'Add amazing feature'`)
4. Push edin (`git push origin feature/amazing-feature`)
5. Pull Request açın

## 📄 Lisans

Bu proje MIT lisansı altında lisanslanmıştır. Detaylar için [LICENSE](LICENSE) dosyasına bakın.

## 📞 İletişim

- **Proje Linki:** [https://github.com/egeademgirgin0017-hub/tarimweb](https://github.com/egeademgirgin0017-hub/tarimweb)

---

