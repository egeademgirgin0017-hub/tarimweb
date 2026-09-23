"""
Export Şemaları
===============
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class ExportRequestSchema(Schema):
    """Export istek şeması."""

    data_type = fields.Str(
        required=True,
        validate=validate.OneOf(
            ["sensors", "devices", "farms", "fields", "irrigation", "crops", "reports"]
        ),
    )
    format = fields.Str(
        validate=validate.OneOf(["json", "csv", "xlsx", "pdf"]), dump_default="json"
    )
    date_from = fields.DateTime()
    date_to = fields.DateTime()
    device_ids = fields.List(fields.Str())
    farm_id = fields.Str()
    field_id = fields.Str()
    include_fields = fields.List(fields.Str())
    filters = fields.Dict()
    compress = fields.Bool(dump_default=False)


class ExportResponseSchema(Schema):
    """Export yanıt şeması."""

    download_url = fields.Str()
    file_name = fields.Str()
    file_size = fields.Int()
    record_count = fields.Int()
    format = fields.Str()
    generated_at = fields.DateTime()
    expires_at = fields.DateTime()


class ExportHistorySchema(Schema):
    """Export geçmişi şeması."""

    id = fields.Str(dump_only=True)
    data_type = fields.Str()
    format = fields.Str()
    record_count = fields.Int()
    file_size = fields.Int()
    status = fields.Str(
        validate=validate.OneOf(["pending", "processing", "completed", "failed"])
    )
    created_at = fields.DateTime(dump_only=True)
    completed_at = fields.DateTime()
