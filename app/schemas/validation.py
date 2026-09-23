"""
Request Validation Schemas - Marshmallow ile input validation.
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class LoginSchema(Schema):
    """Login request validation.

    Not: password için min uzunluk kontrolü YAPILMAZ — yanlış/kısa şifre
    de 401 dönmelidir (hesap enumeration'ını önlemek için). Sadece alanın
    olması ve max uzunluk kontrol edilir.
    """

    email = fields.Email(required=True, error_messages={"required": "E-posta gerekli"})
    password = fields.Str(
        required=True,
        validate=validate.Length(max=128, error="Şifre çok uzun"),
        error_messages={"required": "Şifre gerekli"},
    )


class RegisterSchema(Schema):
    """Register request validation."""

    email = fields.Email(
        required=True, error_messages={"required": "Geçerli bir e-posta gerekli"}
    )
    password = fields.Str(
        required=True,
        validate=validate.Length(min=8, max=128, error="Şifre 8-128 karakter olmalı"),
        error_messages={"required": "Şifre gerekli"},
    )
    name = fields.Str(
        required=True,
        validate=validate.Length(min=2, max=100, error="İsim 2-100 karakter olmalı"),
        error_messages={"required": "İsim gerekli"},
    )
    phone = fields.Str(
        validate=validate.Length(max=20, error="Telefon çok uzun"), load_default=""
    )
    city = fields.Str(
        validate=validate.Length(max=100, error="Şehir adı çok uzun"), load_default=""
    )


class FarmSchema(Schema):
    """Farm creation/update validation."""

    name = fields.Str(
        required=True,
        validate=validate.Length(
            min=2, max=200, error="Çiftlik adı 2-200 karakter olmalı"
        ),
        error_messages={"required": "Çiftlik adı gerekli"},
    )
    area_hectare = fields.Float(
        validate=validate.Range(min=0, max=100000, error="Alan 0-100000 hektar olmalı"),
        load_default=None,
    )
    description = fields.Str(
        validate=validate.Length(max=1000, error="Açıklama çok uzun"), load_default=""
    )


class FieldSchema(Schema):
    """Field creation/update validation."""

    name = fields.Str(
        required=True,
        validate=validate.Length(
            min=2, max=200, error="Alan adı 2-200 karakter olmalı"
        ),
        error_messages={"required": "Alan adı gerekli"},
    )
    farm_id = fields.Str(
        required=True, error_messages={"required": "Çiftlik ID gerekli"}
    )
    area_hectare = fields.Float(
        validate=validate.Range(min=0, max=100000, error="Alan 0-100000 hektar olmalı"),
        load_default=None,
    )
    soil_type = fields.Str(
        validate=validate.Length(max=100, error="Toprak tipi çok uzun"),
        load_default=None,
    )


class CropSchema(Schema):
    """Crop creation/update validation."""

    type = fields.Str(
        required=True,
        validate=validate.Length(
            min=2, max=100, error="Ürün tipi 2-100 karakter olmalı"
        ),
        error_messages={"required": "Ürün tipi gerekli"},
    )
    field_id = fields.Str(required=True, error_messages={"required": "Alan ID gerekli"})
    variety = fields.Str(
        validate=validate.Length(max=200, error="Çeşit adı çok uzun"), load_default=None
    )
    area_hectare = fields.Float(
        validate=validate.Range(min=0, max=100000, error="Alan 0-100000 hektar olmalı"),
        load_default=None,
    )


class SensorDataSchema(Schema):
    """Sensor data ingestion validation."""

    device_id = fields.Str(
        required=True, error_messages={"required": "Cihaz ID gerekli"}
    )
    sensor_type = fields.Str(
        required=True,
        validate=validate.OneOf(
            [
                "temperature",
                "humidity",
                "soil_moisture",
                "ph",
                "light",
                "pressure",
                "wind",
            ],
            error="Geçersiz sensör tipi",
        ),
        error_messages={"required": "Sensör tipi gerekli"},
    )
    value = fields.Float(required=True, error_messages={"required": "Değer gerekli"})
    unit = fields.Str(
        validate=validate.Length(max=20, error="Birim çok uzun"), load_default=""
    )


class IrrigationRecordSchema(Schema):
    """Irrigation record creation validation."""

    field_id = fields.Str(required=True, error_messages={"required": "Alan ID gerekli"})
    duration_minutes = fields.Int(
        validate=validate.Range(min=1, max=1440, error="Süre 1-1440 dakika olmalı"),
        load_default=None,
    )
    water_volume_liters = fields.Float(
        validate=validate.Range(min=0, max=1000000, error="Su hacmi geçersiz"),
        load_default=None,
    )
    method = fields.Str(
        validate=validate.OneOf(
            ["drip", "sprinkler", "flood", "manual"], error="Geçersiz sulama yöntemi"
        ),
        load_default="drip",
    )
    status = fields.Str(
        validate=validate.OneOf(
            ["scheduled", "in_progress", "completed", "cancelled"],
            error="Geçersiz durum",
        ),
        load_default="completed",
    )


# Schema instances
login_schema = LoginSchema()
register_schema = RegisterSchema()
farm_schema = FarmSchema()
field_schema = FieldSchema()
crop_schema = CropSchema()
sensor_data_schema = SensorDataSchema()
irrigation_record_schema = IrrigationRecordSchema()
