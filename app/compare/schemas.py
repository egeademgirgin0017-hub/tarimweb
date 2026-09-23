"""
Karşılaştırma Şemaları
======================
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class CompareRequestSchema(Schema):
    """Karşılaştırma istek şeması."""

    device_ids = fields.List(
        fields.Str(), required=True, validate=validate.Length(min=2, max=10)
    )
    metrics = fields.List(
        fields.Str(), dump_default=["soil_moisture", "temperature", "humidity"]
    )
    period = fields.Str(
        validate=validate.OneOf(["1h", "6h", "24h", "7d", "30d"]), dump_default="24h"
    )


class CompareResultSchema(Schema):
    """Karşılaştırma sonuç şeması."""

    device_id = fields.Str()
    device_name = fields.Str()
    avg_soil_moisture = fields.Float()
    avg_temperature = fields.Float()
    avg_humidity = fields.Float()
    min_value = fields.Float()
    max_value = fields.Float()
    readings_count = fields.Int()


class CompareResponseSchema(Schema):
    """Karşılaştırma yanıt şeması."""

    results = fields.List(fields.Nested(CompareResultSchema))
    period = fields.Str()
    generated_at = fields.DateTime()
