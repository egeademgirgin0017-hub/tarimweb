"""Minimum app testleri - coverage için başlangıç."""
import pytest


def test_app_import():
    """app modülü import edilebilmeli."""
    from app import create_app  # noqa: F401


def test_wsgi_import():
    """wsgi modülü import edilebilmeli."""
    from wsgi import app  # noqa: F401
