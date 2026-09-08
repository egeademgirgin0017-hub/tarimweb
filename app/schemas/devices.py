"""
TOPRAK - Device Schemas
========================
Request/Response validation for device endpoints
"""

from marshmallow import Schema, fields, validate, validates, ValidationError


class DeviceCreateSchema(Schema):
    """Schema for creating a new device"""

    device_id = fields.String(required=True, validate=validate.Length(min=3, max=50))
    name = fields.String(required=True, validate=validate.Length(min=2, max=100))
    device_type = fields.String(
        required=True,
        validate=validate.OneOf(
            [
                "sensor",
                "actuator",
                "gateway",
                "weather_station",
                "irrigation_controller",
            ]
        ),
    )
    location = fields.Dict(required=False)
    farm_id = fields.String(required=False)
    field_id = fields.String(required=False)

    @validates("location")
    def validate_location(self, value):
        if value:
            if "lat" not in value or "lng" not in value:
                raise ValidationError("Location must have lat and lng fields")


class DeviceUpdateSchema(Schema):
    """Schema for updating a device"""

    name = fields.String(validate=validate.Length(min=2, max=100))
    device_type = fields.String(
        validate=validate.OneOf(
            [
                "sensor",
                "actuator",
                "gateway",
                "weather_station",
                "irrigation_controller",
            ]
        )
    )
    location = fields.Dict()
    farm_id = fields.String()
    field_id = fields.String()
    status = fields.String(
        validate=validate.OneOf(["active", "inactive", "maintenance"])
    )


class DeviceResponseSchema(Schema):
    """Schema for device response"""

    id = fields.String(dump_only=True)
    user_id = fields.String(dump_only=True)
    device_id = fields.String()
    name = fields.String()
    device_type = fields.String()
    location = fields.Dict()
    farm_id = fields.String()
    field_id = fields.String()
    status = fields.String()
    last_seen = fields.DateTime(dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)
    sensor_count = fields.Integer(dump_only=True, default=0)
