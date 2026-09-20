"""CRUD testleri için basit test dosyası."""


def test_db_instance_exists():
    """Veritabanı örneğinin başarıyla oluşturulduğunu doğrular."""
    from app.database import db_instance

    assert db_instance is not None
    assert db_instance.client is not None
