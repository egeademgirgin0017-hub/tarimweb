"""
Otomasyon Şemaları
===================
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class AutomationRuleSchema(Schema):
    """Otomasyon kuralı şeması."""

    id = fields.Str(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))
    description = fields.Str()
    trigger_type = fields.Str(
        required=True,
        validate=validate.OneOf(["schedule", "sensor", "weather", "manual"]),
    )
    trigger_config = fields.Dict()
    action_type = fields.Str(
        required=True,
        validate=validate.OneOf(["irrigation", "notification", "relay", "camera"]),
    )
    action_config = fields.Dict()
    enabled = fields.Bool(dump_default=True)
    farm_id = fields.Str()
    field_id = fields.Str()
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class AutomationLogSchema(Schema):
    """Otomasyon log şeması."""

    id = fields.Str(dump_only=True)
    rule_id = fields.Str(required=True)
    rule_name = fields.Str()
    trigger_type = fields.Str()
    action_type = fields.Str()
    status = fields.Str(validate=validate.OneOf(["success", "failed", "skipped"]))
    message = fields.Str()
    executed_at = fields.DateTime(dump_only=True)


class AutomationStatsSchema(Schema):
    """Otmasyon istatistik şeması."""

    total_rules = fields.Int()
    active_rules = fields.Int()
    total_executions = fields.Int()
    success_rate = fields.Float()
    last_execution = fields.DateTime()
