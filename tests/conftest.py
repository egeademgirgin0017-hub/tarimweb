"""Pytest yapılandırması.

Testler ayrı bir MongoDB veritabanı (tarim_web_test) kullanır ve her
test öncesi temizler. Ortam değişkenleri app import'undan önce ayarlanır.
"""
import os
import sys

# Test DB'sini app import'undan ÖNCE ayarla (app.database modül import'u okur)
os.environ["MONGO_DB_NAME"] = "tarim_web_test"
os.environ["SECRET_KEY"] = "test-secret-key"

import pytest  # noqa: E402

from app import create_app  # noqa: E402
from app.database import db  # noqa: E402

# test_esp_workflow.py canlı sunucu gerektiren uçtan uca script'tir;
# pytest tarafından test olarak toplanmamalıdır (elle çalıştırılır: python tests/test_esp_workflow.py)
collect_ignore = ['test_esp_workflow.py']


@pytest.fixture()
def app():
    """Test uygulaması ve temiz (boş) test veritabanı."""
    test_app = create_app()
    test_app.config.update(TESTING=True)

    # Test DB'sini temizle
    from pymongo import version_tuple as pymongo_version
    for collection in db.list_collection_names():
        if collection not in ("system.views",):
            db.drop_collection(collection)

    yield test_app

    for collection in db.list_collection_names():
        if collection not in ("system.views",):
            db.drop_collection(collection)


@pytest.fixture()
def client(app):
    """Flask test client'i. Kimlik doğrulama gerektiren uçlara erişim için."""
    return app.test_client()


def register_user(client, email="test@ciftci.com"):
    """Yardımcı: eksiksiz bir kullanıcı kaydı."""
    resp = client.post("/api/users/register", json={
        "name": "Test Çiftçi",
        "email": email,
        "password": "12345678",
        "city": "Konya",
    })
    return resp


def login_and_token(client, email="test@ciftci.com", password="12345678"):
    """Yardımcı: giriş yapar ve JWT token döndürür."""
    resp = client.post("/api/authentication/login", json={"email": email, "password": password})
    return resp.get_json()["token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def register_device_and_token(client, token, **overrides):
    """Yardımcı: cihaz kaydeder ve device_token döndürür."""
    payload = {"device_name": "Test Sensör", "location": "Tarla 1", **overrides}
    resp = client.post("/api/devices/register", json=payload, headers=auth_headers(token))
    return resp.get_json()


def uuid_suffix():
    import uuid
    return uuid.uuid4().hex[:8]
