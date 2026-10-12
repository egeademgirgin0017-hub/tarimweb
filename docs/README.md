# Tarım Platformu

Akıllı tarım platformu - IoT sensörleri, sulama yönetimi, AI destekli tahminler.

## Hızlı Başlatma

```bash
# Geliştirme
pip install -r requirements.txt
python wsgi.py

# Production (Docker)
./scripts/deploy.sh
```

## API Dokümantasyonu

`/api/docs` adresinden Swagger UI'ye erişin.

## Testler

```bash
pytest tests/ -v
```

## Yapı

- `app/` - Flask backend
- `frontend/` - HTML/JS/CSS
- `ai/` - ML modelleri
- `tests/` - Test suite
- `docker/` - Docker konfigürasyonu
- `scripts/` - Yardımcı scriptler

## IoT Haberleşme

Mimari, kurulum, ortam değişkenleri ve bilinen sınırlamalar:
[docs/IOT_COMMUNICATION.md](IOT_COMMUNICATION.md)

Şartname §25 son raporu (15 madde + §24 kabul kriterleri kanıt eşleşmesi):
[docs/IOT_SON_RAPOR.md](IOT_SON_RAPOR.md)


### Mimari
- **Backend:** Flask + MongoDB + Redis + WebSocket
- **Frontend:** Jinja2 Templates + Vanilla JS + Leaflet Maps
- **IoT:** ESP32-S3 + MQTT + OTA
- **AI/ML:** scikit-learn + Custom Pure Python ML
- **Mobile:** PWA + React Native

### Özellikler
1. Gerçek zamanlı sensör izleme
2. AI destekli sulama optimizasyonu
3. Mahsul verim tahmini
4. Anomali tespiti
5. Harita tabanlı alan yönetimi
6. Çok faktörlü doğrulama (2FA)
7. OTA firmware güncelleme
8. Bildirim sistemi (Push + Email)
9. Hava durumu entegrasyonu
10. Raporlama ve analitik

### Kurulum
```bash
# Geliştirme ortamı
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Çalıştırma (port 8090 — FLASK_PORT ile değişir)
python wsgi.py
```

### Docker
```bash
docker-compose up -d
```

### Test
```bash
pytest tests/ -v
pytest tests/ -k "frontend"  # Frontend testleri
pytest tests/ -k "ai"        # AI testleri
```

### API Dokümantasyonu
Swagger UI: `/api/docs`

### Lisans
MIT License
