"""
Arama Şemaları
==============
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class SearchQuerySchema(Schema):
    """Arama sorgu şeması."""

    q = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    type = fields.Str(
        validate=validate.OneOf(
            ["all", "devices", "farms", "fields", "sensors", "users", "crops"]
        ),
        dump_default="all",
    )
    farm_id = fields.Str()
    limit = fields.Int(validate=validate.Range(min=1, max=100), dump_default=20)
    offset = fields.Int(validate=validate.Range(min=0), dump_default=0)
    sort_by = fields.Str(
        validate=validate.OneOf(["relevance", "date", "name"]), dump_default="relevance"
    )


class SearchResultItemSchema(Schema):
    """Arama sonuç öğesi şeması."""

    id = fields.Str()
    type = fields.Str()
    title = fields.Str()
    description = fields.Str()
    url = fields.Str()
    score = fields.Float()
    metadata = fields.Dict()


class SearchResponseSchema(Schema):
    """Arama yanıt şeması."""

    query = fields.Str()
    results = fields.List(fields.Nested(SearchResultItemSchema))
    total = fields.Int()
    limit = fields.Int()
    offset = fields.Int()
    took_ms = fields.Int()
