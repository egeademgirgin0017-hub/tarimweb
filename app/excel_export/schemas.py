"""
Excel Export Şemaları
======================
"""

from marshmallow import Schema, fields, validate


class ExcelExportRequestSchema(Schema):
    """Excel export istek şeması."""

    data_type = fields.Str(
        required=True, validate=validate.OneOf(["sensors", "devices", "farms", "irrigation", "reports"])
    )
    format = fields.Str(validate=validate.OneOf(["xlsx", "csv"]), default="xlsx")
    date_from = fields.DateTime()
    date_to = fields.DateTime()
    device_ids = fields.List(fields.Str())
    farm_id = fields.Str()
    include_fields = fields.List(fields.Str())
    filters = fields.Dict()


class ExcelExportResponseSchema(Schema):
    """Excel export yanıt şeması."""

    download_url = fields.Str()
    file_name = fields.Str()
    file_size = fields.Int()
    record_count = fields.Int()
    generated_at = fields.DateTime()
    expires_at = fields.DateTime()
