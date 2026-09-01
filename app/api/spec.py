"""OpenAPI 3.0 API Spesifikasyonu.

Tüm endpoint'lerin detaylı tanımlamalarını içerir.
"""
API_SPEC = {
    "openapi": "3.0.0",
    "info": {
        "title": "Tarım Platformu API",
        "version": "1.0.0",
        "description": "Akıllı tarım platformu REST API dokümantasyonu"
    },
    "servers": [{"url": "/", "description": "Mevcut sunucu"}],
    "components": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT"
            },
            "deviceToken": {
                "type": "apiKey",
                "in": "header",
                "name": "device-token"
            }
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
                                    "name": {"type": "string", "example": "Ahmet Yılmaz"},
                                    "email": {"type": "string", "format": "email", "example": "ahmet@example.com"},
                                    "password": {"type": "string", "minLength": 8, "example": "gucluSifre123"},
                                    "city": {"type": "string", "example": "Konya"}
                                }
                            }
                        }
                    }
                },
                "responses": {
                    "201": {"description": "Kullanıcı oluşturuldu"},
                    "400": {"description": "Geçersiz girdi"},
                    "409": {"description": "Email zaten kayıtlı"}
                }
            }
        },
        "/api/users/me": {
            "get": {
                "summary": "Mevcut kullanıcı bilgileri",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Kullanıcı bilgileri"}, "401": {"description": "Yetkisiz erişim"}}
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
                                            "alert_irrigation_done": {"type": "boolean"},
                                            "weekly_email": {"type": "boolean"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Güncellendi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/auth/login": {
            "post": {
                "summary": "Kullanıcı girişi",
                "tags": ["Kimlik Doğrulama"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["email", "password"],
                                "properties": {
                                    "email": {"type": "string", "format": "email"},
                                    "password": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {
                    "200": {"description": "Giriş başarılı, JWT token döner"},
                    "401": {"description": "Geçersiz kimlik bilgileri"}
                }
            }
        },
        "/api/devices": {
            "get": {
                "summary": "Cihazları listele",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Cihaz listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Yeni cihaz kaydet",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["device_name"],
                                "properties": {
                                    "device_name": {"type": "string", "example": "Sensör 1"},
                                    "location": {"type": "string", "example": "Parsel A"},
                                    "farm_id": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Cihaz kaydedildi"}, "400": {"description": "Geçersiz girdi"}}
            }
        },
        "/api/devices/{device_id}": {
            "get": {
                "summary": "Cihaz detayları",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Cihaz bilgileri"}, "404": {"description": "Cihaz bulunamadı"}}
            },
            "patch": {
                "summary": "Cihaz güncelle",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "device_name": {"type": "string"},
                                    "location": {"type": "string"},
                                    "farm_id": {"type": "string"},
                                    "status": {"type": "string", "enum": ["online", "offline"]}
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Cihaz bulunamadı"}}
            },
            "delete": {
                "summary": "Cihaz sil",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Silindi"}, "404": {"description": "Cihaz bulunamadı"}}
            }
        },
        "/api/devices/{device_id}/stats": {
            "get": {
                "summary": "Cihaz istatistikleri",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Cihaz istatistikleri"}, "404": {"description": "Cihaz bulunamadı"}}
            }
        },
        "/api/farms": {
            "get": {
                "summary": "Tarlaları listele",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Tarla listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Yeni tarla oluştur",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {
                                    "name": {"type": "string", "example": "Merkez Tarla"},
                                    "city": {"type": "string", "example": "Konya"},
                                    "district": {"type": "string", "example": "Selçuklu"},
                                    "latitude": {"type": "number", "example": 37.87},
                                    "longitude": {"type": "number", "example": 32.49}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Tarla oluşturuldu"}, "400": {"description": "Geçersiz girdi"}}
            }
        },
        "/api/farms/{farm_id}": {
            "get": {
                "summary": "Tarla detayları",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Tarla bilgileri"}, "404": {"description": "Tarla bulunamadı"}}
            },
            "patch": {
                "summary": "Tarla güncelle",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Tarla bulunamadı"}}
            },
            "delete": {
                "summary": "Tarla sil",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Silindi"}, "404": {"description": "Tarla bulunamadı"}}
            }
        },
        "/api/farms/{farm_id}/stats": {
            "get": {
                "summary": "Tarla istatistikleri",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Tarla istatistikleri"}, "404": {"description": "Tarla bulunamadı"}}
            }
        },
        "/api/fields": {
            "get": {
                "summary": "Parselleri listele",
                "tags": ["Parseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "query", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Parsel listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Yeni parsel oluştur",
                "tags": ["Parseller"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["farm_id", "name"],
                                "properties": {
                                    "farm_id": {"type": "string"},
                                    "name": {"type": "string", "example": "Parsel A"},
                                    "area_hectare": {"type": "number", "example": 2.5},
                                    "crop_name": {"type": "string", "example": "Buğday"},
                                    "latitude": {"type": "number"},
                                    "longitude": {"type": "number"},
                                    "notes": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Parsel oluşturuldu"}, "400": {"description": "Geçersiz girdi"}, "404": {"description": "Tarla bulunamadı"}}
            }
        },
        "/api/fields/{field_id}": {
            "get": {
                "summary": "Parsel detayları",
                "tags": ["Parseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "field_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Parsel bilgileri"}, "404": {"description": "Parsel bulunamadı"}}
            },
            "patch": {
                "summary": "Parsel güncelle",
                "tags": ["Parseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "field_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Parsel bulunamadı"}}
            },
            "delete": {
                "summary": "Parsel sil",
                "tags": ["Parseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "field_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Silindi"}, "404": {"description": "Parsel bulunamadı"}}
            }
        },
        "/api/crops": {
            "get": {
                "summary": "Ekim planlarını listele",
                "tags": ["Ekim Planı"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "query", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Ekim planı listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Yeni ekim planı oluştur",
                "tags": ["Ekim Planı"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["crop_name", "farm_id"],
                                "properties": {
                                    "crop_name": {"type": "string", "example": "Buğday"},
                                    "farm_id": {"type": "string"},
                                    "plant_date": {"type": "string", "format": "date", "example": "2026-03-15"},
                                    "harvest_date": {"type": "string", "format": "date", "example": "2026-07-20"},
                                    "status": {"type": "string", "default": "Planlandı"}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Ekim planı oluşturuldu"}, "400": {"description": "Geçersiz girdi"}}
            }
        },
        "/api/crops/{crop_id}": {
            "get": {
                "summary": "Ekim planı detayları",
                "tags": ["Ekim Planı"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "crop_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Ekim planı bilgileri"}, "404": {"description": "Ekim planı bulunamadı"}}
            },
            "patch": {
                "summary": "Ekim planı güncelle",
                "tags": ["Ekim Planı"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "crop_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Ekim planı bulunamadı"}}
            },
            "delete": {
                "summary": "Ekim planı sil",
                "tags": ["Ekim Planı"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "crop_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Silindi"}, "404": {"description": "Ekim planı bulunamadı"}}
            }
        },
        "/api/irrigation": {
            "get": {
                "summary": "Sulama vanalarını listele",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Vana listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Yeni vana oluştur",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {
                                    "name": {"type": "string", "example": "Vana 1"},
                                    "farm_id": {"type": "string"},
                                    "schedule": {"type": "string", "example": "06:00"},
                                    "status": {"type": "string", "enum": ["açık", "kapalı", "bekliyor"], "default": "kapalı"}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Vana oluşturuldu"}, "400": {"description": "Geçersiz girdi"}}
            }
        },
        "/api/irrigation/{valve_id}": {
            "get": {
                "summary": "Vana detayları",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "valve_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Vana bilgileri"}, "404": {"description": "Vana bulunamadı"}}
            },
            "patch": {
                "summary": "Vana güncelle",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "valve_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "status": {"type": "string", "enum": ["açık", "kapalı", "bekliyor"]},
                                    "schedule": {"type": "string"},
                                    "name": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Vana bulunamadı"}}
            },
            "delete": {
                "summary": "Vana sil",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "valve_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Silindi"}, "404": {"description": "Vana bulunamadı"}}
            }
        },
        "/api/irrigation/{valve_id}/schedule": {
            "post": {
                "summary": "Zamanlı sulama ayarla",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "valve_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "schedule": {"type": "string", "example": "06:00"},
                                    "duration_minutes": {"type": "integer", "example": 30}
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Zamanlama ayarlandı"}, "404": {"description": "Vana bulunamadı"}}
            }
        },
        "/api/sensors/data": {
            "post": {
                "summary": "Sensör verisi gönder (cihaz)",
                "tags": ["Sensörler"],
                "security": [{"deviceToken": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "temperature": {"type": "number", "example": 24.5},
                                    "humidity": {"type": "number", "example": 61},
                                    "soil_moisture": {"type": "number", "example": 38},
                                    "light": {"type": "number", "example": 720}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Veri kaydedildi"}, "400": {"description": "Geçersiz veri"}, "401": {"description": "Geçersiz cihaz token"}}
            }
        },
        "/api/sensors/data/{device_id}": {
            "get": {
                "summary": "Cihaz sensör verilerini getir",
                "tags": ["Sensörler"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}}
                ],
                "responses": {"200": {"description": "Sensör verileri"}, "404": {"description": "Cihaz bulunamadı"}}
            }
        },
        "/api/sensors/simulate": {
            "post": {
                "summary": "Sensör verisi simülasyonu",
                "tags": ["Sensörler"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["device_id"],
                                "properties": {
                                    "device_id": {"type": "string"},
                                    "count": {"type": "integer", "default": 12, "maximum": 50}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Sahte veriler kaydedildi"}, "400": {"description": "Geçersiz girdi"}, "404": {"description": "Cihaz bulunamadı"}}
            }
        },
        "/api/analytics/summary": {
            "get": {
                "summary": "Genel analitik özet",
                "tags": ["Analitik"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Özet istatistikler"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/analytics/readings": {
            "get": {
                "summary": "Sensör okumaları zaman serisi",
                "tags": ["Analitik"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "device_id", "in": "query", "schema": {"type": "string"}},
                    {"name": "hours", "in": "query", "schema": {"type": "integer", "default": 24}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 100}}
                ],
                "responses": {"200": {"description": "Zaman serisi verisi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/analytics/crops": {
            "get": {
                "summary": "Ekim planı dağılımı",
                "tags": ["Analitik"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Ekim planı dağılımı"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/notifications": {
            "get": {
                "summary": "Bildirimleri listele",
                "tags": ["Bildirimler"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}},
                    {"name": "unread_only", "in": "query", "schema": {"type": "boolean"}}
                ],
                "responses": {"200": {"description": "Bildirim listesi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/notifications/{notification_id}": {
            "patch": {
                "summary": "Bildirimi güncelle (okundu işaretle)",
                "tags": ["Bildirimler"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "notification_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {"read": {"type": "boolean"}}
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Güncellendi"}, "404": {"description": "Bildirim bulunamadı"}}
            }
        },
        "/api/notifications/read-all": {
            "post": {
                "summary": "Tüm bildirimleri okundu işaretle",
                "tags": ["Bildirimler"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "İşaretlendi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/images": {
            "get": {
                "summary": "Görselleri listele",
                "tags": ["Görseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "limit", "in": "query", "schema": {"type": "integer", "default": 50}}],
                "responses": {"200": {"description": "Görsel listesi"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "post": {
                "summary": "Görsel yükle",
                "tags": ["Görseller"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "multipart/form-data": {
                            "schema": {
                                "type": "object",
                                "required": ["file"],
                                "properties": {
                                    "file": {"type": "string", "format": "binary"},
                                    "label": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {"201": {"description": "Görsel yüklendi"}, "400": {"description": "Geçersiz dosya"}, "413": {"description": "Dosya çok büyük"}}
            }
        },
        "/api/images/{image_id}": {
            "get": {
                "summary": "Görsel indir",
                "tags": ["Görseller"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "image_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Görsel dosyası"}, "404": {"description": "Görsel bulunamadı"}, "403": {"description": "Erişim reddedildi"}}
            }
        },
        "/api/devices/{device_id}/stats": {
            "get": {
                "summary": "Cihaz istatistikleri",
                "tags": ["Cihazlar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "device_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Cihaz istatistikleri"}, "404": {"description": "Cihaz bulunamadı"}}
            }
        },
        "/api/farms/{farm_id}/stats": {
            "get": {
                "summary": "Tarla özeti",
                "tags": ["Tarlalar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Tarla özeti"}, "404": {"description": "Tarla bulunamadı"}}
            }
        },
        "/api/irrigation/{valve_id}/schedule": {
            "post": {
                "summary": "Zamanlı sulama ayarla",
                "tags": ["Sulama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "valve_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["schedule"],
                                "properties": {
                                    "schedule": {"type": "string", "example": "06:00"},
                                    "duration_minutes": {"type": "integer", "example": 30}
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Zamanlama güncellendi"}, "404": {"description": "Vana bulunamadı"}}
            }
        },
        "/api/export/data": {
            "get": {
                "summary": "Veri dışa aktarma",
                "tags": ["Dışa Aktarma"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "format", "in": "query", "schema": {"type": "string", "enum": ["csv", "json"], "default": "json"}},
                    {"name": "type", "in": "query", "schema": {"type": "string", "enum": ["sensors", "farms", "crops", "irrigation"], "default": "sensors"}}
                ],
                "responses": {"200": {"description": "Veri dosyası"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/users/search": {
            "get": {
                "summary": "Kullanıcı arama (admin)",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "q", "in": "query", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Kullanıcı listesi"}, "401": {"description": "Yetkisiz erişim"}, "403": {"description": "Yetkisiz"}}
            }
        },
        "/api/users/preferences": {
            "get": {
                "summary": "E-posta ve bildirim tercihlerini getir",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Tercihler"}, "401": {"description": "Yetkisiz erişim"}}
            },
            "put": {
                "summary": "E-posta ve bildirim tercihlerini güncelle",
                "tags": ["Kullanıcılar"],
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "weekly_email": {"type": "boolean"},
                                    "monthly_email": {"type": "boolean"},
                                    "email_on_alert": {"type": "boolean"},
                                    "push_notifications": {"type": "boolean"},
                                    "irrigation_alerts": {"type": "boolean"}
                                }
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "Güncellenen tercihler"}, "400": {"description": "Geçersiz anahtar"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/search": {
            "get": {
                "summary": "Global arama (cihaz, tarla, parsel, ekim, vana)",
                "tags": ["Arama"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "q", "in": "query", "required": True, "schema": {"type": "string"}},
                    {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 10, "maximum": 20}}
                ],
                "responses": {"200": {"description": "Arama sonuçları"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/search/suggest": {
            "get": {
                "summary": "Otomatik tamamlama önerileri",
                "tags": ["Arama"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "q", "in": "query", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Öneri listesi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/compare/devices": {
            "get": {
                "summary": "İki cihazın sensör istatistiklerini karşılaştır",
                "tags": ["Karşılaştırma"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "device_a", "in": "query", "required": True, "schema": {"type": "string"}},
                    {"name": "device_b", "in": "query", "required": True, "schema": {"type": "string"}},
                    {"name": "hours", "in": "query", "schema": {"type": "integer", "default": 24, "maximum": 720}}
                ],
                "responses": {"200": {"description": "Karşılaştırma istatistikleri"}, "400": {"description": "Eksik/aynı cihaz"}, "404": {"description": "Cihaz bulunamadı"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/compare/devices/chart": {
            "get": {
                "summary": "Karşılaştırma için zaman serisi verisi",
                "tags": ["Karşılaştırma"],
                "security": [{"bearerAuth": []}],
                "parameters": [
                    {"name": "device_a", "in": "query", "required": True, "schema": {"type": "string"}},
                    {"name": "device_b", "in": "query", "required": True, "schema": {"type": "string"}},
                    {"name": "hours", "in": "query", "schema": {"type": "integer", "default": 24}}
                ],
                "responses": {"200": {"description": "Zaman serileri"}, "404": {"description": "Cihaz bulunamadı"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/map/data": {
            "get": {
                "summary": "Harita için tarla ve cihaz konumları",
                "tags": ["Harita"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Koordinatlı işaret listesi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/map/farms/{farm_id}": {
            "get": {
                "summary": "Tarla harita detayı ve bağlı cihazlar",
                "tags": ["Harita"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "farm_id", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Tarla detayı"}, "404": {"description": "Tarla bulunamadı"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/reports/weekly": {
            "get": {
                "summary": "Haftalık PDF rapor indir",
                "tags": ["Raporlar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "PDF dosyası"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/reports/monthly": {
            "get": {
                "summary": "Aylık PDF rapor indir",
                "tags": ["Raporlar"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "PDF dosyası"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/excel/sensors": {
            "get": {
                "summary": "Sensör verilerini Excel'e aktar",
                "tags": ["Excel"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "days", "in": "query", "schema": {"type": "integer", "default": 30}}],
                "responses": {"200": {"description": "XLSX dosyası"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/excel/all": {
            "get": {
                "summary": "Tüm verileri çoklu sayfalı Excel'e aktar",
                "tags": ["Excel"],
                "security": [{"bearerAuth": []}],
                "parameters": [{"name": "days", "in": "query", "schema": {"type": "integer", "default": 30}}],
                "responses": {"200": {"description": "XLSX dosyası"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/push/subscribe": {
            "post": {
                "summary": "Push bildirim aboneliği başlat",
                "tags": ["Push Bildirim"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "Abonelik kaydedildi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        },
        "/api/push/vapid-public-key": {
            "get": {
                "summary": "VAPID genel anahtarını getir",
                "tags": ["Push Bildirim"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "VAPID anahtarı"}}
            }
        },
        "/api/email/weekly-summary": {
            "post": {
                "summary": "Haftalık özet e-postası gönder",
                "tags": ["E-posta"],
                "security": [{"bearerAuth": []}],
                "responses": {"200": {"description": "E-posta gönderildi"}, "401": {"description": "Yetkisiz erişim"}}
            }
        }
    },
    "tags": [
        {"name": "Kullanıcılar", "description": "Kullanıcı kaydı, giriş ve profil yönetimi"},
        {"name": "Arama", "description": "Global arama ve öneriler"},
        {"name": "Karşılaştırma", "description": "Cihaz karşılaştırma"},
        {"name": "Harita", "description": "Tarla ve cihaz konumları"},
        {"name": "Raporlar", "description": "PDF rapor oluşturma"},
        {"name": "Excel", "description": "Excel dışa aktarma"},
        {"name": "Push Bildirim", "description": "Tarayıcı push bildirimleri"},
        {"name": "E-posta", "description": "E-posta bildirim şablonları"},
        {"name": "Cihazlar", "description": "IoT cihaz kaydı ve yönetimi"},
        {"name": "Sensörler", "description": "Sensör verisi gönderme ve sorgulama"},
        {"name": "Tarlalar", "description": "Tarla ve parsel yönetimi"},
        {"name": "Ekim Planı", "description": "Ekim planı oluşturma ve takip"},
        {"name": "Sulama", "description": "Sulama vanası kontrolü ve zamanlama"},
        {"name": "Hava Durumu", "description": "Hava durumu ve tahmin verileri"},
        {"name": "Analitik", "description": "İstatistikler ve zaman serileri"},
        {"name": "Bildirimler", "description": "Uyarı ve bildirim yönetimi"},
        {"name": "Görseller", "description": "Görsel yükleme ve indirme"},
        {"name": "Dışa Aktarma", "description": "Veri dışa aktarma (CSV/JSON)"}
    ]
}