"""
TOPRAK - Sensor Schemas
========================
Request/Response validation for sensor endpoints
"""

from marshmallow import Schema, fields, validate, validates, ValidationError
from datetime import datetime


class SensorDataSchema(Schema):
    """Schema for incoming sensor data"""

    device_id = fields.String(required=True, validate=validate.Length(min=3, max=50))
    sensor_type = fields.String(
        required=True,
        validate=validate.OneOf(
            [
                "temperature",
                "humidity",
                "soil_moisture",
                "ph",
                "ec",
                "light",
                "rain",
                "wind_speed",
                "wind_direction",
                "pressure",
                "co2",
            ]
        ),
    )
    value = fields.Float(required=True)
    unit = fields.String(required=False, validate=validate.Length(max=20))
    timestamp = fields.DateTime(required=False)
    location = fields.Dict(required=False)

    @validates("value")
    def validate_value(self, value):
        if value != value:  # NaN check
            raise ValidationError("Value cannot be NaN")
        if abs(value) > 1e15:
            raise ValidationError("Value is too large")


class SensorQuerySchema(Schema):
    """Schema for sensor data queries"""

    device_id = fields.String(required=False)
    sensor_type = fields.String(required=False)
    start_date = fields.DateTime(required=False)
    end_date = fields.DateTime(required=False)
    limit = fields.Integer(
        required=False, validate=validate.Range(min=1, max=1000), load_default=100
    )
    offset = fields.Integer(
        required=False, validate=validate.Range(min=0), load_default=0
    )
    aggregate = fields.String(
        required=False,
        validate=validate.OneOf(["hourly", "daily", "weekly", "monthly"]),
    )


class SensorResponseSchema(Schema):
    """Schema for sensor data response"""

    id = fields.String(dump_only=True)
    device_id = fields.String()
    sensor_type = fields.String()
    value = fields.Float()
    unit = fields.String()
    timestamp = fields.DateTime()
    location = fields.Dict()
    created_at = fields.DateTime(dump_only=True)


class SensorStatsSchema(Schema):
    """Schema for sensor statistics"""

    sensor_type = fields.String()
    avg_value = fields.Float()
    min_value = fields.Float()
    max_value = fields.Float()
    count = fields.Integer()
    period = fields.String()
