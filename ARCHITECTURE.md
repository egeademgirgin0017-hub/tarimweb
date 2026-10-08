# 🌐 Architecture

Tek bir işletim süreci (Werkzeug/Flask). Tüm Blueprint'ler `create_app()` içinde
ayarılır; `app/routes/` altında ilgili alanlar (web, iot, ota, admin) bölümlere ayrılır.

## 📁 Paket Yapısı

```
app/
  __init__.py      # create_app entry point (temiz, <300 satır)
  core/            # yapı, config, logging, security, middleware
  database/        # MongoDB bağlantısı, index'ler
  services/        # cache, monitoring, websocket, notifications, automation
  schemas/         # API request/response schema
  routes/          # Blueprint'lar: web.py, iot.py, ota.py, admin.py, api.py
  iot/             # iot_manager, OTA
```

## 🏗️ Bölümler

| Bölüm | Kapsam | Özet |
|---|---|---|
| **B0** | `create_app()` giriş noktası | App objesi, config, extension'lar, route'ları dahil et |
| **B1** | Web UI (Flask) | Template'ler, statik dosyalar, PWA/mahoot mobil |
| **B2** | IoT API | `app/iot/routes.py` → `app/routes/iot.py` (heartbeat, telemetry, command, stats) |
| **B3** | OTA | `app/iot/ota.py` → `app/routes/ota.py` (check, report, download) |
| **B4** | Admin | `app/admin/web.py` Blueprint (yalnızca admin) |
| **B5** | Monitoring | metrics, cache, notification, websocket, automation |
```

## 🔌 Process Model

- **Tek process**: uygulama bir Flask/Werkzeug sunucusu üzerinde çalışır.
- **Scheduler + WebSocket** aynı process içinde çalışır; external redis'i
  cache/bildirim için kullanır (agregasyon + pub/sub).
- **Database**: MongoDB (pymongo). Tüm işlemler **transactional** değil,
  idempotent arayüzlerde güncellenir; heartbeat ve OTA state `createdAt: 1, updatedAt: 1`
  index'leri ile optimize edilir.

## 🛡️ Güvenlik Duruşu

- **CORS** kısıtlı (prod) / `*` (dev).
- **Rate limiting** (flask-limiter): 100/min global + path bazlı.
- **CSRF** (`flask-wtf`).
- **Device auth** (`/api/iot` route'ları: `device_auth_required`).
- **Role auth**: admin/moderator/user.
- **Security headers** (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy`, CSP).
- **Proxy fix** (TRUST_PROXY=true → ProxyFix).
- **Secret key** zorunlu production modunda; hızlı şifre kabul etmez.

## 🔌 Bağımlılıklar

- Flask, flask-cors, flask-limiter, flask-wtf
- pymongo, python-dateutil, python-dotenv
- scikit-learn (ML eğitim; `IrrigationPredictor.train`)
- pydantic (schema)
