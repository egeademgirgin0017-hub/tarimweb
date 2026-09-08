"""
API v1 route'ları - OpenAPI dokümantasyonu ve WebSocket event'leri.
Gerçek API endpoint'leri ilgili blueprint'lerde tanımlıdır.
Bu modül ek API yardımcıları ve WebSocket handler'larını içerir.
"""

from flask import Blueprint, request, jsonify, current_app
from app import limiter
from app.schemas import ApiResponse

api_bp = Blueprint("api_v1", __name__, url_prefix="/api/v1")


# ==================== OpenAPI SPEC ====================


@api_bp.route("/openapi.json", methods=["GET"])
@limiter.exempt
def openapi_spec():
    """OpenAPI 3.0 spesifikasyonu"""
    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": "TOPRAK Tarım Platformu API",
            "description": "Akıllı tarım yönetim sistemi REST API dokümantasyonu",
            "version": "1.0.0",
            "contact": {"name": "TOPRAK Destek", "email": "info@toprak.example"},
        },
        "servers": [
            {"url": "/", "description": "Mevcut sunucu"},
            {"url": "https://api.toprak.example", "description": "Production"},
        ],
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                },
                "cookieAuth": {"type": "apiKey", "in": "cookie", "name": "token"},
            },
            "schemas": {
                "ApiResponse": {
                    "type": "object",
                    "properties": {
                        "success": {"type": "boolean"},
                        "message": {"type": "string"},
                        "data": {"type": "object"},
                        "error": {"type": "string"},
                        "meta": {"type": "object"},
                    },
                },
                "Error": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                        "code": {"type": "integer"},
                    },
                },
            },
        },
        "security": [{"bearerAuth": []}, {"cookieAuth": []}],
        "paths": _get_api_paths(),
        "tags": [
            {"name": "Authentication", "description": "Kimlik doğrulama işlemleri"},
            {"name": "Farms", "description": "Çiftlik yönetimi"},
            {"name": "Fields", "description": "Tarla yönetimi"},
            {"name": "Crops", "description": "Ürün yönetimi"},
            {"name": "Devices", "description": "IoT cihaz yönetimi"},
            {"name": "Sensors", "description": "Sensör verileri"},
            {"name": "Irrigation", "description": "Sulama yönetimi"},
            {"name": "Weather", "description": "Hava durumu"},
            {"name": "Notifications", "description": "Bildirimler"},
            {"name": "Analytics", "description": "Analitik ve raporlar"},
            {"name": "Admin", "description": "Yönetici işlemleri"},
        ],
    }
    return jsonify(spec)


def _get_api_paths() -> dict:
    """API path'lerini döndürür"""
    return {
        "/api/authentication/login": {
            "post": {
                "tags": ["Authentication"],
                "summary": "Kullanıcı girişi",
                "security": [],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["email", "password"],
                                "properties": {
                                    "email": {"type": "string", "format": "email"},
                                    "password": {"type": "string", "minLength": 8},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "200": {"description": "Başarılı giriş"},
                    "401": {"description": "Geçersiz kimlik bilgileri"},
                    "429": {"description": "Çok fazla istek"},
                },
            }
        },
        "/api/authentication/register": {
            "post": {
                "tags": ["Authentication"],
                "summary": "Yeni kullanıcı kaydı",
                "security": [],
                "responses": {
                    "201": {"description": "Kullanıcı oluşturuldu"},
                    "400": {"description": "Geçersiz veri"},
                    "409": {"description": "E-posta zaten kayıtlı"},
                },
            }
        },
        "/api/authentication/refresh": {
            "post": {
                "tags": ["Authentication"],
                "summary": "Token yenileme",
                "responses": {
                    "200": {"description": "Yeni token'lar"},
                    "401": {"description": "Geçersiz refresh token"},
                },
            }
        },
        "/api/authentication/logout": {
            "post": {
                "tags": ["Authentication"],
                "summary": "Çıkış yap",
                "responses": {"200": {"description": "Başarılı çıkış"}},
            }
        },
        "/api/authentication/me": {
            "get": {
                "tags": ["Authentication"],
                "summary": "Mevcut kullanıcı bilgileri",
                "responses": {
                    "200": {"description": "Kullanıcı bilgileri"},
                    "401": {"description": "Yetkisiz"},
                },
            }
        },
        "/api/farms": {
            "get": {
                "tags": ["Farms"],
                "summary": "Çiftlikleri listele",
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
                    {"name": "city", "in": "query", "schema": {"type": "string"}},
                ],
                "responses": {"200": {"description": "Çiftlik listesi"}},
            },
            "post": {
                "tags": ["Farms"],
                "summary": "Yeni çiftlik oluştur",
                "responses": {"201": {"description": "Çiftlik oluşturuldu"}},
            },
        },
        "/api/devices": {
            "get": {
                "tags": ["Devices"],
                "summary": "IoT cihazları listele",
                "responses": {"200": {"description": "Cihaz listesi"}},
            },
            "post": {
                "tags": ["Devices"],
                "summary": "Yeni cihaz ekle",
                "responses": {"201": {"description": "Cihaz eklendi"}},
            },
        },
        "/api/sensors/data": {
            "get": {
                "tags": ["Sensors"],
                "summary": "Sensör verilerini getir",
                "parameters": [
                    {"name": "device_id", "in": "query", "schema": {"type": "string"}},
                    {"name": "type", "in": "query", "schema": {"type": "string"}},
                    {
                        "name": "start",
                        "in": "query",
                        "schema": {"type": "string", "format": "date-time"},
                    },
                    {
                        "name": "end",
                        "in": "query",
                        "schema": {"type": "string", "format": "date-time"},
                    },
                ],
                "responses": {"200": {"description": "Sensör verileri"}},
            },
            "post": {
                "tags": ["Sensors"],
                "summary": "Sensör verisi gönder (IoT)",
                "responses": {"201": {"description": "Veri kaydedildi"}},
            },
        },
        "/api/weather/current": {
            "get": {
                "tags": ["Weather"],
                "summary": "Mevcut hava durumu",
                "parameters": [
                    {"name": "city", "in": "query", "schema": {"type": "string"}},
                    {"name": "lat", "in": "query", "schema": {"type": "number"}},
                    {"name": "lon", "in": "query", "schema": {"type": "number"}},
                ],
                "responses": {"200": {"description": "Hava durumu verisi"}},
            }
        },
        "/api/analytics/dashboard": {
            "get": {
                "tags": ["Analytics"],
                "summary": "Dashboard özet verileri",
                "responses": {"200": {"description": "Dashboard verileri"}},
            }
        },
        "/health": {
            "get": {
                "tags": ["System"],
                "summary": "Sistem sağlık kontrolü",
                "security": [],
                "responses": {
                    "200": {"description": "Sistem sağlıklı"},
                    "503": {"description": "Sistem sorunlu"},
                },
            }
        },
    }


# ==================== API INFO ====================


@api_bp.route("/", methods=["GET"])
@limiter.exempt
def api_info():
    """API bilgileri"""
    return jsonify(
        ApiResponse(
            success=True,
            message="TOPRAK Tarım Platformu API v1",
            data={
                "version": "1.0.0",
                "documentation": "/api/v1/openapi.json",
                "health": "/health",
                "endpoints": {
                    "authentication": "/api/authentication",
                    "farms": "/api/farms",
                    "fields": "/api/fields",
                    "crops": "/api/crops",
                    "devices": "/api/devices",
                    "sensors": "/api/sensors",
                    "irrigation": "/api/irrigation",
                    "weather": "/api/weather",
                    "notifications": "/api/notifications",
                    "analytics": "/api/analytics",
                    "admin": "/api/admin",
                },
            },
        ).__dict__
    )


# ==================== WEBSOCKET EVENTS DOC ====================


@api_bp.route("/ws/events", methods=["GET"])
@limiter.exempt
def ws_events_doc():
    """WebSocket event dokümantasyonu"""
    return jsonify(
        ApiResponse(
            success=True,
            message="WebSocket Event'leri",
            data={
                "namespace": "/",
                "events": {
                    "connect": {"description": "Bağlantı kuruldu"},
                    "disconnect": {"description": "Bağlantı kesildi"},
                    "subscribe": {
                        "description": "Kanala abone ol",
                        "payload": {
                            "channel": "farm:{id} | device:{id} | notifications"
                        },
                    },
                    "unsubscribe": {
                        "description": "Kanal aboneliğini iptal et",
                        "payload": {"channel": "string"},
                    },
                    "sensor_data": {
                        "description": "Yeni sensör verisi (server → client)",
                        "payload": {
                            "device_id": "string",
                            "sensor_type": "string",
                            "value": "number",
                            "unit": "string",
                            "timestamp": "ISO datetime",
                        },
                    },
                    "device_status": {
                        "description": "Cihaz durumu değişikliği",
                        "payload": {
                            "device_id": "string",
                            "status": "online | offline | error",
                            "battery_level": "number (0-100)",
                        },
                    },
                    "notification": {
                        "description": "Yeni bildirim",
                        "payload": {
                            "type": "alert | info | warning",
                            "title": "string",
                            "message": "string",
                            "data": "object",
                        },
                    },
                    "irrigation_alert": {
                        "description": "Sulama uyarısı",
                        "payload": {
                            "field_id": "string",
                            "alert_type": "low_moisture | schedule_started | schedule_completed",
                            "value": "number",
                        },
                    },
                },
            },
        ).__dict__
    )
