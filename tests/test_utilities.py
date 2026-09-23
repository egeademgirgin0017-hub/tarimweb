"""Tests for app/utilities/__init__.py - utility helper functions."""

from datetime import datetime

from bson import ObjectId

from app.utilities import clean_str
from app.utilities import parse_object_id
from app.utilities import to_json_safe


class TestToJsonSafe:
    """Tests for to_json_safe - MongoDB dokümanını JSON serileştirme."""

    def test_datetime_conversion(self):
        """Datetime should be converted to ISO string with Z suffix."""
        dt = datetime(2024, 1, 15, 10, 30, 45)
        result = to_json_safe(dt)
        assert result == dt.isoformat() + "Z"

    def test_object_id_conversion(self):
        """ObjectId should be converted to string."""
        oid = ObjectId()
        result = to_json_safe(oid)
        assert result == str(oid)

    def test_dict_conversion(self):
        """Dict values should be recursively converted."""
        doc = {"_id": ObjectId(), "created_at": datetime(2024, 1, 1), "name": "test"}
        result = to_json_safe(doc)
        assert isinstance(result, dict)
        assert isinstance(result["_id"], str)
        assert result["_id"] == str(doc["_id"])
        assert result["created_at"].endswith("Z")
        assert result["name"] == "test"

    def test_list_conversion(self):
        """List items should be recursively converted."""
        doc = [{"_id": ObjectId(), "val": 1}, {"_id": ObjectId(), "val": 2}]
        result = to_json_safe(doc)
        assert isinstance(result, list)
        assert all(isinstance(item["_id"], str) for item in result)

    def test_tuple_conversion(self):
        """Tuples should be converted to lists."""
        doc = ({"_id": ObjectId()}, {"_id": ObjectId()})
        result = to_json_safe(doc)
        assert isinstance(result, list)
        assert all(isinstance(item["_id"], str) for item in result)

    def test_nested_dict(self):
        """Nested dictionaries should be fully converted."""
        doc = {
            "user": {"_id": ObjectId(), "profile": {"created": datetime(2024, 1, 1)}},
            "items": [{"_id": ObjectId()}],
        }
        result = to_json_safe(doc)
        assert isinstance(result["user"]["_id"], str)
        assert isinstance(result["user"]["profile"]["created"], str)
        assert isinstance(result["items"][0]["_id"], str)

    def test_primitive_values(self):
        """Primitive values should pass through unchanged."""
        assert to_json_safe(42) == 42
        assert to_json_safe("hello") == "hello"
        assert to_json_safe(3.14) == 3.14
        assert to_json_safe(True) is True
        assert to_json_safe(None) is None

    def test_empty_containers(self):
        """Empty containers should return empty versions."""
        assert to_json_safe({}) == {}
        assert to_json_safe([]) == []
        assert to_json_safe(()) == []


class TestParseObjectId:
    """Tests for parse_object_id - ObjectId parsing with fallback."""

    def test_valid_object_id(self):
        """Valid ObjectId string should be parsed."""
        oid = ObjectId()
        result = parse_object_id(str(oid))
        assert result == oid
        assert isinstance(result, ObjectId)

    def test_invalid_hex_string(self):
        """Invalid hex string should return None."""
        result = parse_object_id("not-a-valid-id")
        assert result is None

    def test_invalid_length(self):
        """String with wrong length should return None."""
        result = parse_object_id("123")
        assert result is None

    def test_none_input(self):
        """None input should return None."""
        assert parse_object_id(None) is None

    def test_empty_string(self):
        """Empty string should return None."""
        assert parse_object_id("") is None

    def test_object_id_instance(self):
        """Passing an ObjectId directly should work."""
        oid = ObjectId()
        result = parse_object_id(oid)
        assert result == oid

    def test_integer_input(self):
        """Integer input should return None (TypeError)."""
        assert parse_object_id(12345) is None

    def test_valid_hex_string(self):
        """Valid 24-char hex string should parse."""
        hex_str = "507f1f77bcf86cd799439011"
        result = parse_object_id(hex_str)
        assert result is not None
        assert str(result) == hex_str


class TestCleanStr:
    """Tests for clean_str - string sanitization."""

    def test_basic_strip(self):
        """Whitespace should be stripped."""
        assert clean_str("  hello  ") == "hello"

    def test_none_returns_default(self):
        """None should return default."""
        assert clean_str(None) is None
        assert clean_str(None, "default") == "default"

    def test_empty_string_returns_default(self):
        """Empty/whitespace-only string should return default."""
        assert clean_str("") is None
        assert clean_str("   ") is None
        assert clean_str("", "fallback") == "fallback"

    def test_already_clean(self):
        """Already clean string should pass through."""
        assert clean_str("hello") == "hello"

    def test_non_string_input(self):
        """Non-string input should be converted to string."""
        assert clean_str(123) == "123"
        assert clean_str(3.14) == "3.14"

    def test_tabs_and_newlines(self):
        """Tabs and newlines should be stripped."""
        assert clean_str("\t\nhello\t\n") == "hello"
