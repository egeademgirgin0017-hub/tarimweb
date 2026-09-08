"""
TOPRAK - Farm Schemas
=======================
Request/Response validation for farm endpoints
"""

from marshmallow import Schema, fields, validate, validates, ValidationError


class FarmCreateSchema(Schema):
    """Schema for creating a new farm"""
    name = fields.String(required=True, validate=validate.Length(min=2, max=100))
    location = fields.Dict(required=False)
    area = fields.Float(required=False, validate=validate.Range(min=0))
    description = fields.String(required=False, validate=validate.Length(max=500))
    soil_type = fields.String(required=False, validate=validate.Length(max=50))
    
    @validates('location')
    def validate_location(self, value):
        if value:
            if 'lat' not in value or 'lng' not in value:
                raise ValidationError('Location must have lat and lng fields')
            if not (-90 <= value['lat'] <= 90):
                raise ValidationError('Latitude must be between -90 and 90')
            if not (-180 <= value['lng'] <= 180):
                raise ValidationError('Longitude must be between -180 and 180')


class FarmUpdateSchema(Schema):
    """Schema for updating a farm"""
    name = fields.String(validate=validate.Length(min=2, max=100))
    location = fields.Dict()
    area = fields.Float(validate=validate.Range(min=0))
    description = fields.String(validate=validate.Length(max=500))
    soil_type = fields.String(validate=validate.Length(max=50))


class FarmResponseSchema(Schema):
    """Schema for farm response"""
    id = fields.String(dump_only=True)
    owner_id = fields.String(dump_only=True)
    name = fields.String()
    location = fields.Dict()
    area = fields.Float()
    description = fields.String()
    soil_type = fields.String()
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)
    field_count = fields.Integer(dump_only=True, default=0)
