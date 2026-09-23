"""
Kullanıcı Şemaları
==================
"""

from marshmallow import Schema
from marshmallow import fields
from marshmallow import validate


class UserSchema(Schema):
    """Kullanıcı şeması."""

    id = fields.Str(dump_only=True)
    username = fields.Str(required=True, validate=validate.Length(min=3, max=50))
    email = fields.Email(required=True)
    first_name = fields.Str(validate=validate.Length(max=50))
    last_name = fields.Str(validate=validate.Length(max=50))
    phone = fields.Str()
    role = fields.Str(
        validate=validate.OneOf(["admin", "farm_manager", "technician", "viewer"]),
        dump_default="viewer",
    )
    avatar_url = fields.Str()
    bio = fields.Str()
    location = fields.Str()
    farm_ids = fields.List(fields.Str())
    is_active = fields.Bool(dump_default=True)
    is_verified = fields.Bool(dump_default=False)
    two_factor_enabled = fields.Bool(dump_default=False)
    last_login = fields.DateTime(dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class UserCreateSchema(Schema):
    """Kullanıcı oluşturma şeması."""

    username = fields.Str(required=True, validate=validate.Length(min=3, max=50))
    email = fields.Email(required=True)
    password = fields.Str(
        required=True, validate=validate.Length(min=8, max=128), load_only=True
    )
    first_name = fields.Str()
    last_name = fields.Str()
    phone = fields.Str()
    role = fields.Str(dump_default="viewer")


class UserUpdateSchema(Schema):
    """Kullanıcı güncelleme şeması."""

    first_name = fields.Str()
    last_name = fields.Str()
    phone = fields.Str()
    bio = fields.Str()
    location = fields.Str()
    avatar_url = fields.Str()


class UserProfileSchema(Schema):
    """Kullanıcı profil şeması."""

    id = fields.Str(dump_only=True)
    username = fields.Str()
    email = fields.Email()
    first_name = fields.Str()
    last_name = fields.Str()
    full_name = fields.Str()
    avatar_url = fields.Str()
    bio = fields.Str()
    role = fields.Str()
    farm_count = fields.Int()
    device_count = fields.Int()
    created_at = fields.DateTime(dump_only=True)


class UserStatsSchema(Schema):
    """Kullanıcı istatistik şeması."""

    total_users = fields.Int()
    active_users = fields.Int()
    new_users_today = fields.Int()
    new_users_week = fields.Int()
    users_by_role = fields.Dict()
