"""Minimum app testleri - coverage için başlangıç."""


def test_app_import():
    """app modülü import edilebilmeli."""
    from app import create_app  # noqa: F401

    assert callable(create_app)
    assert create_app.__name__ == "create_app"


def test_wsgi_import():
    """wsgi modülü import edilebilmeli."""
    from flask import Flask

    from wsgi import app  # noqa: F401

    assert isinstance(app, Flask)
    assert app.name
