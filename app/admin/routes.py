"""
TOPRAK - Admin Blueprint
İki bileşen:
  1) API routes (/api/admin/*)  -> app/admin/__init__.py
  2) Web UI routes (/admin/*)   -> bu dosya
Uyumluluk shim'i: gercek implementasyon app/admin/__init__.py icindedir.
"""

from app.admin import admin_bp  # noqa: F401
