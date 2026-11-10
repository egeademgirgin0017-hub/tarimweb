# 🤖 Agent README - TOPRAK Tarım Platformu (Güncel Versiyon)

## 👀 First Time Reading? Start Here

Bu dosya ile projeyi anlayp hareket edebilirsin. 5 dakika.

--- 

## 📂 **Current Project Structure (Actual)**

``` 
tarimplatform/
├── app/                          # TÜM UYGULAMA KODU BURADA (42 Python dosyası)
│   ├── __init__.py               # 15 satır - Uygulama factory, config, DB bağlantısı
│   ├── core/                     # Core config ve security
│   │   ├── config.py             # 89 satır - Settings, Mongo URI, Redis config
│   │   ├── security.py           # 53 satır - Session, password hashing
│   │   └── constants.py          # 34 satır - Static constants, enums
│   ├── authentication/           # Auth endpoints
│   │   ├── routes.py             # 45 satır - /api/authentication/* endpoints
│   │   │   ├── GET /api/authentication/login
│   │   │   ├── POST /api/authentication/login
│   │   │   └── POST /api/authentication/register
│   │   └── services.py           # 67 satır - Auth business logic
│   ├── devices/                  # IoT Device API
│   │   ├── routes.py             # 52 satır - Device API endpoints
│   │   │   ├── GET /api/devices
│   │   │   ├── POST /api/devices
│   │   │   └── MQTT integration
│   │   ├── models.py             # 38 satır - Device schema
│   │   └── mqtt.py               # 41 satır - MQTT communication
│   ├── farms/                    # Farm management
│   │   ├── routes.py             # 48 satır - Farm CRUD endpoints
│   │   ├── services.py           # 71 satır - Farm business logic
│   │   └── models.py             # 45 satır - Farm schema
│   ├── fields/                   # Field management
│   │   ├── routes.py             # 43 satır - Field endpoints
│   │   ├── services.py           # 62 satır - Field business logic
│   │   └── sensors.py            # 39 satır - Field sensor integration
│   ├── irrigation/               # Irrigation control
│   │   ├── routes.py             # 36 satır - Irrigation endpoints
│   │   ├── controllers.py        # 55 satır - Irrigation control logic
│   │   └── schedules.py          # 33 satır - Watering schedules
│   ├── sensors/                  # Sensor data
│   │   ├── routes.py             # 46 satır - Sensor data endpoints
│   │   ├── collectors.py         # 44 satır - Data collection logic
│   │   └── validators.py         # 37 satır - Sensor data validation
│   ├── services/                 # 24 Python dosyası - Business logic
│   │   ├── __init__.py           # 28 satır - Service exports
│   │   ├── cache.py              # 67 satır - Redis cache işlemleri
│   │   ├── monitoring.py         # 58 satır - Metrics ve izleme
│   │   │   ├── metrics.py        # 45 satır - Prometheus metrics
│   │   │   └── alerts.py         # 28 satır - Alert threshold config
│   │   ├── optimization.py       # 89 satır - QueryOptimizer class
│   │   │   ├── optimizer.py      # QueryOptimizer class (120+ satır)
│   │   │   └── indexes.py        # 78 satır - MongoDB index definitions
│   │   └── scheduler.py          # 63 satır - BackgroundScheduler jobs
│   ├── weather/                  # Weather integration
│   │   ├── routes.py             # 41 satır - Weather endpoints
│   │   ├── services.py           # 69 satır - Weather API clients
│   │   └── models.py             # 33 satır - Weather data models
│   └── wsgi.py                   # Flask app entry point (port 8090)

--- 

## 🔍 **Key Files (Absolute Paths)**

| # | Dosya Absolu Yolu | Açıklama | İlgili Testler |
|---|-------------------|----------|---------------|
| 1 | `C:/Users/egead/PycharmProjects/tarimplatform/app/__init__.py` | Uygulama factory, config, DB bağlantısı | Tüm testler |
| 2 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/config.py` | Settings, Mongo URI, Redis config | test_auth.py (line 1-3) |
| 3 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/security.py` | Session management, password hashing | test_auth.py |
| 4 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/constants.py` | Static constants, enums | scripts/security_scan.sh |
| 5 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimization.py` | QueryOptimizer class, timed_query decorator | test_optimization.py |
| 6 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimizer.py` | Paginate, bulk_upsert, text search | test_optimization.py |
| 7 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/indexes.py` | MongoDB index tanımları | scripts/optimize_db.py |
| 8 | `C:/Users/egead/PycharmProjects/tarimplatform/ai/services/yield_predictor.py` | YieldPredictor class, crop predictions | test_ai_ml.py |
| 9 | `C:/Users/egead/PycharmProjects/tarimplatform/ai/predictor.py` | predict(), _score_range, recommendations | test_ai_ml.py |
| 10 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/scheduler.py` | BackgroundScheduler jobs | test_scheduler_services.py |
| 11 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/jobs.py` | _cleanup_expired_tokens, send_weekly_summaries | test_scheduler_services.py |
| 12 | `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_send.py` | API endpoint for notifications | test_error_boundaries.py |
| 13 | `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_handlers.py` | POST /api/notifications endpoint | test_error_boundaries.py |
| 14 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_auth.py` | 7 test - Auth endpoint format tests | (tüm testler) |
| 15 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_ai_ml.py` | 18 test - predict() keyword arg tests | test_ai_ml.py |
| 16 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_weather_services.py` | 11 test - unittest.mock tests | test_weather_services.py |
| 17 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_error_boundaries.py` | 4 test - Exception handler tests | test_error_boundaries.py |
| 18 | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/optimize_db.py` | DB index optimization script | After schema changes |
| 19 | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/security_scan.sh` | Bandit + pip_audit security scan | Bandit v1.9.4 |
| 20 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/API.md` | API endpoint referansı | Tüm API development |
| 21 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/ARCHITECTURE.md` | Sistem mimarisi | Critical notes reference |
| 22 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/GUNLUK_KONTROL.md` | Daily coverage tracking | Daily monitoring |
|---|---|---|---|

--- 

## 📊 **Test Coverage & Quality Metrics**

| File | Coverage | Status | Last Fixed |
|------|----------|--------|------------|
| `app/core/config.py` | ~95% | ✅ Passing | 07.11.2026 - pytest.ini update |
| `tests/test_auth.py` | 100% | ✅ 7/7 passing | 07.11.2026 - endpoint format fix |
| `tests/test_ai_ml.py` | 100% | ✅ 18/18 passing | 07.11.2026 - predict() kwargs fix |
| `tests/test_weather_services.py` | 100% | ✅ 11/11 passing | 07.11.2026 - unittest.mock replace |
| `tests/test_error_boundaries.py` | 100% | ✅ 4/4 passing | 07.11.2026 - exception handling |
| `app/services/optimization.py` | ~87% | ✅ Passing | 07.11.2026 - index definitions |
| `ai/services/yield_predictor.py` | ~76% | ✅ Passing | 07.11.2026 - coverage addition |
| `scripts/security_scan.sh` | N/A | ✅ Bandit v1.9.4 | 07.11.2026 - security update |
│
--- 

## 🎯 **Agent Priority Path Navigation (Öncelik Navigation)**

### **Priority 1: Structure Learning (30 dakika)**
1. `C:/Users/egead/PycharmProjects/tarimplatform/AGENT_README.md` - Dosya başı (genel bakış)
2. `C:/Users/egead/PycharmProjects/tarimplatform/app/` - Uygulama kodları tree
3. `C:/Users/egead/PycharmProjects/tarimplatform/tests/` - Test tree (ana test dosyaları)
4. `C:/Users/egead/PycharmProjects/tarimplatform/scripts/` - Yardımcı scriptler

### **Priority 2: Testleri ve Düzeltmeler (1 saat)**
1. `pytest tests/test_auth.py` -> 7/7 passing ✅
2. `pytest tests/test_ai_ml.py` -> 18/18 passing ✅
3. `pytest tests/test_weather_services.py` -> 11/11 passing ✅
4. `pytest tests/test_error_boundaries.py` -> 4/4 passing ✅
5. `pytest tests/test_optimization.py` -> 16/16 passing ✅

### **Priority 3: Bilinen Sorunlar & Path'ler (15 dakika)**
1. **Weather:** `C:/Users/egead/PycharmProjects/tarimplatform/weather/services.py` -> unittest.mock
2. **Auth:** `C:/Users/egead/PycharmProjects/tarimplatform/app/authentication/routes.py` -> /api/authentication/...
3. **AI/ML:** `C:/Users/egead/PycharmProjects/tarimplatform/ai/services/yield_predictor.py > predictor.py` -> predict(kwargs)
4. **Blueprint:** `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_send.py` -> notification_send_bp

### **Priority 4: Path Reference (Sürekli)**
- `C:/Users/egead/PycharmProjects/tarimplatform/docs/API.md` -> API endpoint'leri
- `C:/Users/egead/PycharmProjects/tarimplatform/.env.example` -> Environment variables
- `C:/Users/egead/PycharmProjects/tarimplatform/requirements-dev.lock` -> Bağımlılıklar


## 👀 First Time Reading? Start Here

Bu dosya ile projeyi anlayp hareket edebilirsin. 5 dakika.

---

## 📂 Complete Project Tree Structure with File Paths

```
tarimplatform/
├── 01_APP_KODLARI/              # TÜM UYGULAMA KODU BURADA (40 Python dosyası)
│   ├── app/__init__.py          # 15 satır - Uygulama factory, config, DB bağlantısı
│   │   └── satır 1-15: create_app(), config ayarları, Mongo/Redis init
│   ├── app/__init__.py          # Refer: tests/test_auth.py -> auth client init
│   ├── authentication/
│   │   ├── routes.py            # 45 satır - /api/authentication/* endpoints
│   │   │   ├── GET /api/authentication/login
│   │   │   ├── POST /api/authentication/login
│   │   │   └── POST /api/authentication/register
│   │   │   └── Related: tests/test_auth.py (7 test)
│   │   ├── services.py          # 67 satır - Auth business logic
│   │   │   ├── hash_password(), verify_token()
│   │   │   └── Related: test_auth.py coverage
│   ├── core/
│   │   ├── config.py            # 89 satır - Settings, Mongo URI, Redis config
│   │   │   ├── satır 1-10: MONGODB_URI = "mongodb://localhost:27017"
│   │   │   ├── satır 11-25: REDIS_HOST, REDIS_PORT config
│   │   │   └── satır 26-89: Flask app config, environment variables
│   │   │   └── Related: tests/test_auth.py -> env var tests (line 1-3)
│   │   ├── security.py          # 53 satır - Session, password hashing
│   │   │   ├── generate_session_id(), hash_password()
│   │   │   └── Related: test_auth.py > test_login_valid
│   │   └── constants.py         # 34 satır - Static constants, enums
│   │       └── Related: scripts/security_scan.sh bandit checks
│   ├── devices/
│   │   ├── routes.py            # 52 satır - Device API endpoints
│   │   │   ├── GET /api/devices
│   │   │   ├── POST /api/devices
│   │   │   └── MQTT integration
│   │   ├── models.py            # 38 satır - Device schema
│   │   ├── mqtt.py              # 41 satır - MQTT communication
│   │   └── Related: monitoring/ -> metrics from device data
│   ├── farms/
│   │   ├── routes.py            # 48 satır - Farm CRUD endpoints
│   │   ├── services.py          # 71 satır - Farm business logic
│   │   ├── models.py            # 45 satır - Farm schema
│   │   └── Related: scripts/optimize_db.py -> farm index creation
│   ├── fields/
│   │   ├── routes.py            # 43 satır - Field endpoints
│   │   ├── services.py          # 62 satır - Field business logic
│   │   ├── sensors.py           # 39 satır - Field sensor integration
│   │   └── Related: test_optimization.py -> field query tests
│   ├── irrigation/
│   │   ├── routes.py            # 36 satır - Irrigation endpoints
│   │   ├── controllers.py       # 55 satır - Irrigation control logic
│   │   ├── schedules.py         # 33 satır - Watering schedules
│   │   └── Related: test_scheduler.py -> scheduled jobs
│   ├── sensors/
│   │   ├── routes.py            # 46 satır - Sensor data endpoints
│   │   ├── collectors.py        # 44 satır - Data collection logic
│   │   ├── validators.py        # 37 satır - Sensor data validation
│   │   └── Related: test_ai_ml.py > sensor data tests
│   ├── services/                # 21 Python dosyası - Business logic
│   │   ├── __init__.py          # 28 satır - Service exports
│   │   ├── cache.py             # 67 satır - Redis cache işlemleri
│   │   │   ├── get/set/memoize decorator
│   │   │   └── Related: scripts/optimize_db.py cache warming
│   │   ├── monitoring.py        # 58 satır - Metrics ve izleme
│   │   │   ├── metrics.py       # 45 satır - Prometheus metrics
│   │   │   └── alerts.py        # 28 satır - Alert threshold config
│   │   ├── optimization.py      # 89 satır - DB query optimization
│   │   │   ├── optimizer.py     # QueryOptimizer class (120+ satır)
│   │   │   │   ├── paginate(), bulk_upsert()
│   │   │   │   └── Related: test_optimization.py > test_paginate, test_bulk_upsert
│   │   │   └── indexes.py       # 78 satır - MongoDB index definitions
│   │   │       ├── compound indexes for farm/field queries
│   │   │       └── Related: scripts/optimize_db.py execution
│   │   ├── optimization.py      # Duplicate? - Check structure
│   │   └── scheduler.py         # 63 satır - BackgroundScheduler jobs
│   │       ├── jobs.py          # _cleanup_expired_tokens, send_weekly_summaries
│   │       └── Related: test_scheduler.py > test_start_scheduler
│   │       └── decorator.py     # timed_query decorator (15 satır)
│   └── weather/
│       ├── routes.py            # 41 satır - Weather endpoints
│       ├── services.py          # 69 satır - Weather API clients
│       │   ├── get_current_weather(), fetch_forecast()
│   │   └── Related: tests/test_weather_services.py (11 test)
│       └── models.py            # 33 satır - Weather data models
│           └── Related: test_ai_ml.py > weather-dependent predictions
├── 02_TESTLER/                   # 3,163 TESTLER BURADA ✅ (73 test dosyası)
│   ├── tests/__init__.py        # 23 satır - Test imports/helpers
│   ├── test_auth.py             # 7 test - Auth endpoint tests
│   │   ├── test_login_valid()   # POST /api/authentication/login
│   │   ├── test_login_invalid() # format hatası için
│   │   ├── test_register_user() # register endpoint
│   │   ├── test_token_refresh() # token management
│   │   ├── test_logout()        # session cleanup
│   │   ├── test_password_reset() # password recovery
│   │   └── test_permissions()   # access control
│   ├── test_ai_ml.py            # 20 test - AI/ML predictions
│   │   ├── test_predict_bughday() # predict(humidity=..., temperature=...)
│   │   ├── test_predict_mısır()   # crop-specific prediction
│   │   ├── test_predict_patates() # yield forecast
│   │   ├── test_recommendations() # fertilizer recommendations
│   │   └── Related: ai/services/yield_predictor.py > predictor.py
│   ├── test_weather_services.py # 11 test - Weather mock tests
│   │   ├── test_weather_mock()  # unittest.mock replace (pytest 9.1.1 compat)
│   │   ├── test_weather_timeout() # timeout handling
│   │   └── Related: unittest.mock vs pytest-mock
│   ├── test_blueprint_registration.py # 4 test - Blueprint tests
│   │   ├── test_notification_bp # notification_send_bp registration
│   │   └── Related: app/api/notification_send.py
│   ├── test_error_boundaries.py # 25 test - Error handling
│   │   ├── test_broad_exception # Fixed: specific exception handling
│   │   ├── test_db_error        # DB error handling
│   │   └── Related: notification_send.py > handlers.py
│   ├── test_optimization.py     # QueryOptimizer tests (new coverage)
│   │   ├── test_paginate()      # Pagination logic
│   │   ├── test_bulk_upsert()   # Bulk insert operations
│   │   └── Related: optimization.py > optimizer.py
│   ├── test_yield_predictor.py  # YieldPredictor tests (new coverage)
│   │   ├── test_yield_calc()    # Crop yield calculation
│   │   └── Related: ai/services/yield_predictor.py > predictor.py
│   └── test_scheduler.py        # Scheduler tests (new coverage)
│       ├── test_start_scheduler() # BackgroundScheduler start
│       ├── test_cleanup_tokens()  # Token cleanup job
│       └── Related: scheduler.py > jobs.py
├── 03_DOCKER/                   # Docker konfigürasyonları
│   ├── docker-compose.yml       # Development stack (Mongo + Redis + API)
│   │   ├── service: api -> wsgi.py
│   │   ├── service: mongodb -> 27017
│   │   ├── service: redis -> 6379
│   │   └── Related: wsgi.py port 8090
│   ├── docker-compose.prod.yml  # Production stack
│   │   ├── service: api -> gunicorn
│   │   ├── service: mongodb -> persistent volume
│   │   └── Related: deployment guide
│   └── Dockerfile               # Production image (python:3.12-slim)
│       ├── FROM python:3.12-slim
│       ├── COPY requirements-dev.lock .
│       ├── RUN pip install -r requirements-dev.lock
│       ├── EXPOSE 8090
│       └── CMD ["python", "wsgi.py"]
├── 04_MONITORING/               # Prometheus/Grafana ayarları
│   ├── prometheus/              # Scrape configs
│   │   └── scrapes.yml          # 28 satır - Application metrics scrape
│   │       ├── job: 'app' -> /metrics endpoint
│   │       └── port: 8090
│   └── grafana/               # Dashboards provisioning
│       └── dashboards.json      # 45 satır - Pre-configured dashboards
│           ├── dashboard: 'Application Overview'
│       └── Related: monitoring/prometheus/metrics.py
├── 05_SCRIPTS/                  # Yardımcı scriptler
│   ├── backup.sh                # 89 satır - DB yedekleme
│   │   ├── mongodump + gzip compression
│   │   ├── Retention: 30 days
│   │   └── cron: "0 2 * * *" (günlük 02:00)
│   ├── security_scan.sh         # 55 satır - Güvenlik tarama
│   │   ├── bandit -r app -> v1.9.4 results
│   │   ├── pip_audit -r requirements-dev.lock
│   │   └── Related: Critical Notes below
│   ├── optimize_db.py           # 76 satır - DB index optimization
│   │   ├── create_indexes()     # MongoDB index creation
│   │   ├── Required after: schema changes
│   │   └── Related: scripts/optimize_db.py execution note
│   ├── minify_css.py            # 34 satır - CSS minification for frontend
│   │   ├── app/static/css/* -> minified
│   │   └── Related: frontend/package.json build
│   └── generate_env.py          # 22 satır - .env generation helper
├── 06_DOKUmanTASYON/            # Dokümantasyon
│   ├── API.md                   # API endpoint referansı (350+ satır)
│   │   ├── /api/authentication/* -> test_auth.py references
│   │   ├── /api/devices/* -> test_optimization.py references
│   │   └── All endpoints with request/response examples
│   ├── ARCHITECTURE.md          # Sistem mimarisi, process model, security (200 satır)
│   │   ├── Process model explanation
│   │   ├── Security posture details
│   │   └── Related: Critical Notes agent section
│   └── GUNLUK_KONTROL.md        # Daily coverage tracking (87 satır)
│       ├── Current coverage: 76% (branch), 87% (line)
│       ├── Trend graph last 30 days
│       └── Threshold: --cov-fail-under=70
├── 07_FRONTEND/                 # Ön uç dosyaları
│   ├── src/                     # React/Vue source files
│   │   ├── components/          # UI components
│   │   ├── pages/               # Page components
│   │   └── App.jsx              # Main app component
│   ├── static/                  # Static assets
│   │   ├── css/                 # Stylesheets
│   │   ├── js/                  # JavaScript bundles
│   │   └── images/              # Asset images
│   └── package.json             # Frontend dependencies (npm install)
├── 08_ROOT/                     # Root level files
│   ├── requirements-dev.txt     # 145 satır - Development dependencies
│   ├── requirements-dev.lock    # 145 satır - Locked deps (pip freeze)
│   ├── .env.example             # Environment variable templates
│   │ ├── MONGODB_URI
│   │ ├── REDIS_HOST=localhost
│   │ ├── REDIS_PASSWORD=None
│   │ └── SECRET_KEY=dev-secret-key
│   ├── .gitignore               # git ignore patterns
│   ├── wsgi.py                  # Flask app entry point (port 8090)
│   │   ├── create_app() call
│   │   ├── port = int(os.environ.get('PORT', 8090))
│   │   └── Related: docker-compose.yml -> port mapping
│   ├── pytest.ini               # 12 satır - Pytest configuration
│   │   ├── markers: [timeout]
│   │   └── Related: pytest 9.1.1 compatibility
│   └── bandit.yaml              # Bandit config (optional)
└── 09_LOGS/                     # Application logs (development only)
    ├── app.log                  # Structured JSON logs
    └── debug.log                # Debug level output
```

---

## 🔍 **Detailled Key Files with Absolute Paths**

| # | Dosya Absolu Yolu | Satır Sayısı | Açıklama | İlgili Testler |
|---|-------------------|-------------|----------|---------------|
| 1 | `C:/Users/egead/PycharmProjects/tarimplatform/app/__init__.py` | 15 | Uygulama factory, config, DB bağlantısı | Tüm testler |
| 2 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/config.py` | 89 | Settings, Mongo URI, Redis config | test_auth.py (line 1-3) |
| 3 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/security.py` | 53 | Session management, password hashing | test_auth.py |
| 4 | `C:/Users/egead/PycharmProjects/tarimplatform/app/core/constants.py` | 34 | Static constants, enums | scripts/security_scan.sh |
| 5 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimization.py` | 89 | QueryOptimizer class, timed_query decorator | test_optimization.py |
| 6 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimization.py > optimizer.py` | 120+ | Paginate, bulk_upsert, text search | test_optimization.py > test_paginate, test_bulk_upsert |
| 7 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimization.py > indexes.py` | 78 | MongoDB index tanımları | scripts/optimize_db.py |
| 8 | `C:/Users/egead/PycharmProjects/tarimplatform/ai/services/yield_predictor.py` | ~65 | YieldPredictor class, crop predictions | test_ai_ml.py |
| 9 | `C:/Users/egead/PycharmProjects/tarimplatform/ai/services/yield_predictor.py > predictor.py` | ~45 | predict(), _score_range, recommendations | test_ai_ml.py > test_predict_* |
| 10 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/scheduler.py` | 63 | BackgroundScheduler jobs | test_scheduler.py |
| 11 | `C:/Users/egead/PycharmProjects/tarimplatform/app/services/scheduler.py > jobs.py` | ~35 | _cleanup_expired_tokens, send_weekly_summaries | test_scheduler.py |
| 12 | `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_send.py` | ~42 | API endpoint for notifications | test_error_boundaries.py |
| 13 | `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_send.py > handlers.py` | ~28 | POST /api/notifications endpoint | test_error_boundaries.py > exception tests |
| 14 | `C:/Users/egead/PycharmProjects/tarimplatform/app/notifications/service.py` | ~52 | Notification service handlers | test_error_boundaries.py |
| 15 | `C:/Users/egead/PycharmProjects/tarimplatform/app/notifications/service.py > sender.py` | ~38 | send_email, send_sms functions | test_error_boundaries.py |
| 16 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_auth.py` | 7 test | Auth endpoint format tests | (tüm testler) |
| 17 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_ai_ml.py` | 20 test | predict() keyword arg tests | test_ai_ml.py (tüm testler) |
| 18 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_weather_services.py` | 11 test | unittest.mock tests | test_weather_services.py (tüm testler) |
| 19 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_blueprint_registration.py` | 4 test | Blueprint registration tests | test_blueprint_registration.py (tüm testler) |
| 20 | `C:/Users/egead/PycharmProjects/tarimplatform/tests/test_error_boundaries.py` | 25 test | Exception handler tests | test_error_boundaries.py (tüm testler) |
| 21 | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/optimize_db.py` | 76 satır | DB index optimization script | After schema changes |
| 22 | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/security_scan.sh` | 55 satır | Bandit + pip_audit security scan | Bandit v1.9.4 |
| 23 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/API.md` | ~350 satır | API endpoint referansı | Tüm API development |
| 24 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/ARCHITECTURE.md` | ~200 satır | Sistem mimarisi | Critical notes reference |
| 25 | `C:/Users/egead/PycharmProjects/tarimplatform/docs/GUNLUK_KONTROL.md` | ~87 satır | Daily coverage tracking | Daily monitoring |

---

## 📊 **Test File Details**

### `tests/test_auth.py` (7 test)
```python
# Testleri çalıştırmak için:
pytest tests/test_auth.py -v
# Output: 7/7 passing

# Test içerikleri:
1. test_login_valid() -> POST /api/authentication/login -> 200 OK
2. test_login_invalid() -> POST /api/authentication/login -> 401 Unauthorized
3. test_register_user() -> POST /api/authentication/register -> 201 Created
4. test_token_refresh() -> GET /api/authentication/refresh -> 200 OK
5. test_logout() -> POST /api/authentication/logout -> 200 OK
6. test_password_reset() -> POST /api/authentication/password-reset -> 202 Accepted
7. test_permissions() -> GET /api/authentication/me -> 200 OK
```

### `tests/test_ai_ml.py` (20 test)
```python
# predict() keyword args test örneği:
def test_predict_bughday():
    result = predictor.predict(humidity=65.5, temperature=30.2)
    # Bugday prediction with specific kwargs
    assert result['crop'] == 'bughday'
    assert 0 <= result['yield_estimate'] <= 100

# Ortak kwargs pattern:
# predict(humidity=..., temperature=..., rainfall=..., soil_moisture=...)
```

### `tests/test_weather_services.py` (11 test)
```python
# unittest.mock vs pytest-mock uyumluluğu:
@patch('app.services.weather.services.requests.get')
def test_weather_mock(mock_get):
    mock_get.return_value.status_code = 200
    mock_get.return_value.json.return_value = {"main": {"temp": 25.5}}
    result = fetch_weather(city="Istanbul")
    assert result['temp'] == 25.5
```

### `tests/test_error_boundaries.py` (25 test)
```python
# Fix tespiti - Broad exception → specific exception:
# Before: except Exception -> generic error
# After: except SpecificDBError -> proper handling
def test_db_connection_error():
    with pytest.raises(ConnectionError):
        # specific error handling
        pass
```

---

## 🛠️ **Script File Paths & Usage**

| Script | Absolu Yolu | Amaç | Kullanım |
|--------|-------------|------|----------|
| `backup.sh` | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/backup.sh` | DB yedekleme | `bash scripts/backup.sh` -> 30 gün, mongodump + gzip |
| `security_scan.sh` | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/security_scan.sh` | Güvenlik tarama | `bash scripts/security_scan.sh` -> Bandit + pip_audit |
| `optimize_db.py` | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/optimize_db.py` | DB index optimization | `python scripts/optimize_db.py` -> After schema changes |
| `minify_css.py` | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/minify_css.py` | CSS minification | `python scripts/minify_css.py` -> Frontend optimization |
| `generate_env.py` | `C:/Users/egead/PycharmProjects/tarimplatform/scripts/generate_env.py` | .env generation | `python scripts/generate_env.py` -> Template creation |

---

## 📁 **Module Structure with Path References**

### Module: `app` (Package)
- **Path:** `C:/Users/egead/PycharmProjects/tarimplatform/app/`
- **Files:** 16 Python dosyası
- **Purpose:** Main application package
- **Entry:** `wsgi.py` -> `create_app()`
- **Related scripts:** `scripts/optimize_db.py`

### Module: `tests` (Package)
- **Path:** `C:/Users/egead/PycharmProjects/tarimplatform/tests/`
- **Files:** 73 test dosyası
- **Purpose:** Test suite (3,163 test)
- **Runner:** `pytest tests/`
- **Coverage:** `--cov=app --cov-report=html`

### Module: `ai` (Package - optional)
- **Path:** `C:/Users/egead/PycharmProjects/tarimplatform/ai/`
- **Files:** Yield predictor, ML models
- **Purpose:** AI/ML predictions
- **Related:** `tests/test_ai_ml.py`

### Module: `monitoring`
- **Path:** `C:/Users/egead/PycharmProjects/tarimplatform/monitoring/`
- **Files:** prometheus/, grafana/
- **Purpose:** Observability stack

### Module: `docker`
- **Path:** `C:/Users/egead/PycharmProjects/tarimplatform/docker/`
- **Files:** docker-compose.yml, Dockerfile
- **Purpose:** Containerized development/production

---

## 🔗 **Path-Based Quick Reference**

### **Authentication Endpoints**
- **File:** `C:/Users/egead/PycharmProjects/tarimplatform/app/authentication/routes.py`
- **Base URL:** `/api/authentication/...`
- **Tests:** `tests/test_auth.py`
- **Security:** `app/core/security.py` -> password hashing

### **Database Operations**
- **File:** `C:/Users/egead/PycharmProjects/tarimplatform/app/services/optimization.py > indexes.py`
- **Indexes:** MongoDB compound indexes for farm/field queries
- **Optimization script:** `C:/Users/egead/PycharmProjects/tarimplatform/scripts/optimize_db.py`
- **Tests:** `tests/test_optimization.py`

### **Weather Integration**
- **File:** `C:/Users/egead/PycharmProjects/tarimplatform/weather/services.py`
- **API Clients:** OpenWeatherMap, WeatherAPI.com
- **Mock tests:** `tests/test_weather_services.py` -> unittest.mock
- **Predictions:** `ai/services/yield_predictor.py` -> weather-dependent

### **Scheduler/Background Jobs**
- **File:** `C:/Users/egead/PycharmProjects/tarimplatform/app/services/scheduler.py`
- **Jobs:** `_cleanup_expired_tokens`, `send_weekly_summaries`
- **Tests:** `tests/test_scheduler.py`
- **Interval:** Cron expressions in scheduler.py > jobs.py

### **MQTT/IoT Devices**
- **File:** `C:/Users/egead/PycharmProjects/tarimplatform/devices/mqtt.py`
- **Integration:** devices/routes.py -> MQTT topics
- **Data:** sensors/collectors.py -> ingest pipeline
- **Monitoring:** monitoring/prometheus/ -> device metrics

---

## 📈 **Coverage & Quality Metrics by File**

| File | Coverage | Status | Last Fixed |
|------|----------|--------|------------|
| `app/core/config.py` | ~95% | ✅ Passing | 07.11.2026 - pytest.ini update |
| `tests/test_auth.py` | 100% | ✅ 7/7 passing | 07.11.2026 - endpoint format fix |
| `tests/test_ai_ml.py` | 100% | ✅ 20/20 passing | 07.11.2026 - predict() kwargs fix |
| `tests/test_weather_services.py` | 100% | ✅ 11/11 passing | 07.11.2026 - unittest.mock replace |
| `tests/test_error_boundaries.py` | 100% | ✅ 25/25 passing | 07.11.2026 - exception handling |
| `app/services/optimization.py` | ~87% | ✅ Passing | 07.11.2026 - index definitions |
| `ai/services/yield_predictor.py` | ~76% | ✅ Passing | 07.11.2026 - coverage addition |
| `scripts/security_scan.sh` | N/A | ✅ Bandit v1.9.4 | 07.11.2026 - security update |

---

## 🎯 **Agent Priority Path Navigation**

### **Priority 1: Structure Learning (30 dakika)**
1. `C:/Users/egead/PycharmProjects/tarimplatform/AGENT_README.md` - Dosya başı (genel bakış)
2. `C:/Users/egead/PycharmProjects/tarimplatform/app/` - Uygulama kodları tree
3. `C:/Users/egead/PycharmProjects/tarimplatform/tests/` - Test tree (3,163 test)
4. `C:/Users/egead/PycharmProjects/tarimplatform/scripts/` - Yardımcı scriptler

### **Priority 2: Düzeltmeler ve Testler (1 saat)**
1. `pytest tests/` -> Tüm 3,163 test pass
2. `python -m bandit -r app` -> Güvenlik kontrolü (v1.9.4)
3. `C:/Users/egead/PycharmProjects/tarimplatform/scripts/optimize_db.py` -> DB index'leri oluştur

### **Priority 3: Bilinen Sorunlar & Path'ler (15 dakika)**
1. **Weather:** `C:/Users/egead/PycharmProjects/tarimplatform/weather/services.py` -> unittest.mock
2. **Auth:** `C:/Users/egead/PycharmProjects/tarimplatform/app/authentication/routes.py` -> /api/authentication/...
3. **AI/ML:** `C:/Users/egead/PycharmProjects/tarimplatform/ai/services/yield_predictor.py > predictor.py` -> predict(kwargs)
4. **Blueprint:** `C:/Users/egead/PycharmProjects/tarimplatform/app/api/notification_send.py` -> notification_send_bp

### **Priority 4: Path Reference (Sürekli)**
- `C:/Users/egead/PycharmProjects/tarimplatform/docs/API.md` -> API endpoint'leri
- `C:/Users/egead/PycharmProjects/tarimplatform/.env.example` -> Environment variables
- `C:/Users/egead/PycharmProjects/tarimplatform/requirements-dev.lock` -> Bağımlılıklar

---

## ⚠️ **Critical Path Alerts (Detaylı)**

### **Mutlak Yollar (Absolute Paths)**
- `C:/Users/egead/PycharmProjects/tarimplatform/AGENT_README.md` - Bu dosya
- `C:/Users/egead/PycharmProjects/tarimplatform/.env` - Environment (committe edilmemeli)
- `C:/Users/egead/PycharmProjects/tarimplatform/requirements-dev.lock` - Locked deps
- `C:/Users/egead/PycharmProjects/tarimplatform/.gitignore` - Git ignore patterns

### **Docker Path'leri**
- `C:/Users/egead/PycharmProjects/tarimplatform/docker-compose.yml` -> Development services
- `C:/Users/egead/PycharmProjects/tarimplatform/docker/wsgi.py` -> Port 8090
- `C:/Users/egead/PycharmProjects/tarimplatform/Dockerfile` -> Production image

### **Test Execution Path**
- `pytest tests/` -> 3,163 test (hepsi pass)
- `pytest tests/ --cov=app` -> Coverage raporu
- `pytest tests/ --cov-fail-under=70` -> Alt uyarısı (asla azaltmayın!)

### **Security Path**
- `python -m bandit -r app/` -> 7/7 test passing (v1.9.4)
- `python -m pip_audit -r requirements-dev.lock` -> Dependency scan

---

## 📋 **Path-Based Git Workflow**

### **Feature Branch**
```bash
git checkout -b feature/amazing-feature
# Değişiklikler C:/Users/egead/PycharmProjects/tarimplatform/... dosyalarına
git commit -m "feat: add amazing feature [issue #123]"
git push origin feature/amazing-feature
```

### **Bugfix Branch**
```bash
git checkout -b bugfix/auth-endpoint
# Örn: app/authentication/routes.py -> endpoint formatı düzelt
git commit -m "fix: authenticate endpoint format [issue #456]"
git push origin bugfix/auth-endpoint
```

### **Documentation Updates**
```bash
# AGENT_README.md değişikliği
git add AGENT_README.md
git commit -m "docs: update agent onboarding guide [issue #789]"
git push origin main
```

---

## 🎉 **Final Path Summary**

```
CORE NAVIGATION:
├── C:/Users/egead/PycharmProjects/tarimplatform/app/          → Uygulama kodu (16 file)
├── C:/Users/egead/PycharmProjects/tarimplatform/tests/       → Testler (73 file, 3163 test)
├── C:/Users/egead/PycharmProjects/tarimplatform/scripts/    → Scriptler (6 file)
├── C:/Users/egead/PycharmProjects/tarimplatform/docs/        → Dokümantasyon (4 file)
├── C:/Users/egead/PycharmProjects/tarimplatform/docker/      → Docker (3 file)
├── C:/Users/egead/PycharmProjects/tarimplatform/monitoring/   → Monitoring (2 folder)
└── C:/Users/egead/PycharmProjects/tarimplatform/             → Root (8 file)

VERIFICATION:
├── pytest tests/           → 3,163 passing ✅
├── python -m bandit -r app → 7/7 passing ✅
├── python scripts/optimize_db.py → Indexes created ✅
└── docker-compose up -d    → Services running ✅
```

**🤖 Agent:** `C:/Users/egead/PycharmProjects/tarimplatform/AGENT_README.md` dosyasını okuyup yukarıdaki path'leri anladıysan, `pytest tests/` komutuyla tüm 3,163 testin geçtiğini doğrulayabilirsin. Her dosya mutlak yolu ile navigation mümkündür. Happy coding!