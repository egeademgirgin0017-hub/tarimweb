"""CRUD testleri için basit test dosyası."""

import pytest


def test_db_instance_exists():
    """Veritabanı örneğinin başarıyla oluşturulduğunu doğrular."""
    from app.database import db_instance
    assert db_instance is not None
    assert db_instance.client is not None


def test_db_name():
    """Veritabanı isminin tarim_web_test olduğunu doğrular."""
    from app.database import db_instance
    assert db_instance.db.name == "tarim_web_test"
