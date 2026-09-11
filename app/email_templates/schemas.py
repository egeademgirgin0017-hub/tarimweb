"""
E-posta Şablon Şemaları
========================
"""

from marshmallow import Schema, fields, validate


class EmailTemplateSchema(Schema):
    """E-posta şablonu şeması."""

    id = fields.Str(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))
    subject = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    body_html = fields.Str()
    body_text = fields.Str()
    variables = fields.List(fields.Str())
    category = fields.Str(validate=validate.OneOf(["notification", "report", "alert", "welcome", "reset"]))
    enabled = fields.Bool(default=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class EmailSendSchema(Schema):
    """E-posta gönderme şeması."""

    template_id = fields.Str(required=True)
    recipient = fields.Email(required=True)
    variables = fields.Dict()
    attachments = fields.List(fields.Str())


class EmailLogSchema(Schema):
    """E-posta log şeması."""

    id = fields.Str(dump_only=True)
    template_id = fields.Str()
    recipient = fields.Email()
    subject = fields.Str()
    status = fields.Str(validate=validate.OneOf(["sent", "failed", "queued"]))
    sent_at = fields.DateTime(dump_only=True)
