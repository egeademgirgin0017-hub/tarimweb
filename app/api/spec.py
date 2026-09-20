"""OpenAPI 3.0 API Spesifikasyonu.

Tüm endpoint'lerin detaylı tanımlamalarını içerir.
Swagger UI ile otomatik dokümantasyon oluşturulur.
"""

from flasgger import Swagger


def init_swagger(app):
    """Initialize Swagger UI for API documentation."""
    app.config["SWAGGER"] = {
        "title": "TOPRAK - Akıllı Tarım Platformu API",
        "version": "2.0.0",
        "description": """
Akıllı tarım platformu REST API dokümantasyonu.

## Özellikler
- 👥 Kullanıcı yönetimi (JWT authentication)
- 🌾 Tarla ve parsel yönetimi
- 📡 IoT cihaz ve sensör takibi
- 💧 Sulama otomasyonu
- 🌤️ Hava durumu entegrasyonu
- 📊 Analitik ve raporlama
- 🔔 Bildirim sistemi
- 📍 Harita entegrasyonu

## Authentication
Bearer token kullanılmaktadır. Login endpoint'inden alınan token
`Authorization: Bearer <token>` header'ı ile gönderilmelidir.
        """,
        "termsOfService": "",
        "contact": {
            "name": "TOPRAK Destek",
            "email": "destek@toprak.example",
            "url": "https://toprak.example",
        },
        "license": {"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
        "securityDefinitions": {
            "bearerAuth": {
                "type": "apiKey",
                "name": "Authorization",
                "in": "header",
                "description": "JWT token. Örnek: Bearer eyJhbGciOiJIUzI1NiIs...",
            }
        },
        "security": [{"bearerAuth": []}],
        "specs": [
            {
                "endpoint": "apispec",
                "route": "/apispec.json",
                "rule_filter": lambda rule: True,
                "model_filter": lambda tag: True,
            }
        ],
        "static_url_path": "/flasgger_static",
        "swagger_ui": True,
        "specs_route": "/api/docs/",
    }

    Swagger(app)


API_SPEC = {
    "openapi": "3.0.0",
    "info": {
        "title": "Tarım Platformu API",
        "version": "2.0.0",
        "description": "Akıllı tarım platformu REST API dokümantasyonu",
    },
    "servers": [
        {"url": "/", "description": "Mevcut sunucu"},
        {"url": "http://localhost:8000", "description": "Development"},
        {"url": "https://api.toprak.example", "description": "Production"},
    ],
    "components": {
        "securitySchemes": {
            "bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
            "deviceToken": {"type": "apiKey", "in": "header", "name": "device-token"},
        }
    },
    "paths": {
        "/api/users/register": {
            "post": {
                "summary": "Yeni kullanıcı kaydı",
                "tags": ["Kullanıcılar"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name", "email", "password"],
                                "properties": {
                                    "name": {
                                        "type": "string",
                                        "example": "Ahmet Yılmaz",
                                    },
                                    "email": {
                                        "type": "string",
                                        "format": "email",
                                        "example": "ahmet@example.com",
                                    },
                                    "password": {
                                        "type": "string",
                                        "minLength": 8,
                                        "example": "gucluSifre123",
                                    },
                                    "city": {"type": "string", "example": "Konya"},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "Kullanıcı oluşturuldu"},
                    "400": {"description": "Geçersiz girdi"},
                    "409": {"description": "Email zaten kayıtlı"},
                },
            }
        },
        "/api/users/me": {
            "get": {
                "summary": "Mevcut kullanıcı bilgileri",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "responses": {
                    "200": {"description": "Kullanıcı bilgileri"},
                    "401": {"description": "Yetkisiz erişim"},
                },
            },
            "patch": {
                "summary": "Kullanıcı bilgilerini güncelle",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "city": {"type": "string"},
                                    "settings": {
                                        "type": "object",
                                        "properties": {
                                            "alert_soil_low": {"type": "boolean"},
                                            "alert_device_offline": {"type": "boolean"},
                                            "alert_irrigation_done": {
                                                "type": "boolean"
                                            },
                                            "weekly_email": {"type": "boolean"},
                                        },
                                    },
                                },
                            }
                        }
                    }
                },
                "responses": {
                    "200": {"description": "Güncellendi"},
                    "401": {"description": "Yetkisiz erişim"},
                },
            },
        },
        "/api/devices": {
            "get": {
                "summary": "Kullanıcıya ait cihazları listele",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "page",
                        "in": "query",
                        "schema": {"type": "integer", "default": 1},
                    },
                    {
                        "name": "per_page",
                        "in": "query",
                        "schema": {"type": "integer", "default": 20},
                    },
                    {"name": "type", "in": "query", "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {"description": "Cihaz listesi"},
                    "401": {"description": "Yetkisiz erişim"},
                },
            },
            "post": {
                "summary": "Yeni cihaz kaydet",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name", "device_type"],
                                "properties": {
                                    "name": {
                                        "type": "string",
                                        "example": "Bahçe Sensörü 1",
                                    },
                                    "device_type": {
                                        "type": "string",
                                        "example": "esp32-s3",
                                    },
                                    "field_id": {"type": "string"},
                                    "location": {
                                        "type": "object",
                                        "properties": {
                                            "lat": {
                                                "type": "number",
                                                "format": "float",
                                            },
                                            "lng": {
                                                "type": "number",
                                                "format": "float",
                                            },
                                        },
                                    },
                                },
                            }
                        }
                    }
                },
                "responses": {
                    "201": {"description": "Cihaz oluşturuldu"},
                    "400": {"description": "Geçersiz girdi"},
                },
            },
        },
        "/api/sensors/data": {
            "get": {
                "summary": "Sensör verilerini sorgula",
                "tags": ["Sensörler"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "device_id",
                        "in": "query",
                        "schema": {"type": "string"},
                        "required": True,
                    },
                    {
                        "name": "sensor_type",
                        "in": "query",
                        "schema": {"type": "string"},
                    },
                    {
                        "name": "start_date",
                        "in": "query",
                        "schema": {"type": "string", "format": "date-time"},
                    },
                    {
                        "name": "end_date",
                        "in": "query",
                        "schema": {"type": "string", "format": "date-time"},
                    },
                    {
                        "name": "aggregate",
                        "in": "query",
                        "schema": {
                            "type": "string",
                            "enum": ["avg", "min", "max", "sum"],
                        },
                    },
                ],
                "responses": {
                    "200": {"description": "Sensör verileri"},
                    "401": {"description": "Yetkisiz erişim"},
                },
            },
            "post": {
                "summary": "Yeni sensör verisi gönder (IoT)",
                "tags": ["Sensörler"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["device_id", "readings"],
                                "properties": {
                                    "device_id": {"type": "string"},
                                    "readings": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "type": {
                                                    "type": "string",
                                                    "example": "soil_moisture",
                                                },
                                                "value": {
                                                    "type": "number",
                                                    "example": 45.2,
                                                },
                                                "unit": {
                                                    "type": "string",
                                                    "example": "%",
                                                },
                                            },
                                        },
                                    },
                                },
                            }
                        }
                    }
                },
                "responses": {
                    "201": {"description": "Veri kaydedildi"},
                    "400": {"description": "Geçersiz girdi"},
                },
            },
        },
        "/api/irrigation/schedule": {
            "get": {
                "summary": "Sulama programlarını listele",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Program listesi"}},
            },
            "post": {
                "summary": "Yeni sulama programı oluştur",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["field_id", "start_time", "duration"],
                                "properties": {
                                    "field_id": {"type": "string"},
                                    "start_time": {
                                        "type": "string",
                                        "format": "date-time",
                                    },
                                    "duration": {
                                        "type": "integer",
                                        "description": "Dakika cinsinden süre",
                                    },
                                    "repeat": {
                                        "type": "string",
                                        "enum": ["once", "daily", "weekly"],
                                    },
                                },
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Program oluşturuldu"}},
            },
        },
        "/api/weather/current": {
            "get": {
                "summary": "Mevcut hava durumu",
                "tags": ["Hava Durumu"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "lat",
                        "in": "query",
                        "schema": {"type": "number"},
                        "required": True,
                    },
                    {
                        "name": "lon",
                        "in": "query",
                        "schema": {"type": "number"},
                        "required": True,
                    },
                ],
                "responses": {"200": {"description": "Hava durumu verisi"}},
            }
        },
        "/api/weather/forecast": {
            "get": {
                "summary": "5 günlük hava tahmini",
                "tags": ["Hava Durumu"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "lat",
                        "in": "query",
                        "schema": {"type": "number"},
                        "required": True,
                    },
                    {
                        "name": "lon",
                        "in": "query",
                        "schema": {"type": "number"},
                        "required": True,
                    },
                ],
                "responses": {"200": {"description": "Tahmin verileri"}},
            }
        },
        "/api/analytics/dashboard": {
            "get": {
                "summary": "Dashboard özet verileri",
                "tags": ["Analitik"],
                "security": [{"bearerAuth": []}],
                "responses": {
                    "200": {"description": "Dashboard verileri"},
                    "401": {"description": "Yetkisiz erişim"},
                },
            }
        },
        "/api/search": {
            "get": {
                "summary": "Global arama",
                "tags": ["Arama"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "q",
                        "in": "query",
                        "schema": {"type": "string"},
                        "required": True,
                    },
                    {
                        "name": "type",
                        "in": "query",
                        "schema": {
                            "type": "string",
                            "enum": ["farm", "field", "device", "sensor"],
                        },
                    },
                ],
                "responses": {"200": {"description": "Arama sonuçları"}},
            }
        },
        "/api/reports/monthly": {
            "get": {
                "summary": "Aylık PDF rapor indir",
                "tags": ["Raporlar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "PDF dosyası"}},
            }
        },
        "/api/excel/sensors": {
            "get": {
                "summary": "Sensör verilerini Excel'e aktar",
                "tags": ["Excel"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "days",
                        "in": "query",
                        "schema": {"type": "integer", "default": 30},
                    }
                ],
                "responses": {"200": {"description": "XLSX dosyası"}},
            }
        },
        "/api/excel/all": {
            "get": {
                "summary": "Tüm verileri çoklu sayfalı Excel'e aktar",
                "tags": ["Excel"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {
                        "name": "days",
                        "in": "query",
                        "schema": {"type": "integer", "default": 30},
                    }
                ],
                "responses": {"200": {"description": "XLSX dosyası"}},
            }
        },
        "/api/push/subscribe": {
            "post": {
                "summary": "Push bildirim aboneliği başlat",
                "tags": ["Push Bildirim"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Abonelik kaydedildi"}},
            }
        },
        "/api/push/vapid-public-key": {
            "get": {
                "summary": "VAPID genel anahtarını getir",
                "tags": ["Push Bildirim"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "VAPID anahtarı"}},
            }
        },
        "/health": {
            "get": {
                "summary": "Sistem sağlık kontrolü",
                "tags": ["Sistem"],
                "responses": {
                    "200": {"description": "Sistem sağlıklı"},
                    "503": {"description": "Sistem sorunlu"},
                },
            }
        },
    },
    "tags": [
        {
            "name": "Kullanıcılar",
            "description": "Kullanıcı kaydı, giriş ve profil yönetimi",
        },
        {"name": "Arama", "description": "Global arama ve öneriler"},
        {"name": "Harita", "description": "Tarla ve cihaz konumları"},
        {"name": "Raporlar", "description": "PDF rapor oluşturma"},
        {"name": "Excel", "description": "Excel dışa aktarma"},
        {"name": "Push Bildirim", "description": "Tarayıcı push bildirimleri"},
        {"name": "Cihazlar", "description": "IoT cihaz kaydı ve yönetimi"},
        {"name": "Sensörler", "description": "Sensör verisi gönderme ve sorgulama"},
        {"name": "Tarlalar", "description": "Tarla ve parsel yönetimi"},
        {"name": "Sulama", "description": "Sulama vanası kontrolü ve zamanlama"},
        {"name": "Hava Durumu", "description": "Hava durumu ve tahmin verileri"},
        {"name": "Analitik", "description": "İstatistikler ve zaman serileri"},
        {"name": "Sistem", "description": "Sistem durumu ve sağlık kontrolü"},
    ],
}
