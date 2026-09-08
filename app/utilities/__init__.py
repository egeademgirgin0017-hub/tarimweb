"""Ortak yardımcı fonksiyonlar.

MongoDB dokümanlarını JSON serileştirilebilir hale getirir, ObjectId
dönüşümlerini merkezileştirir ve tekrar eden küçük işlemleri toplar.
"""

from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId


def to_json_safe(doc):
    """MongoDB dokümanını JSON serileştirilebilir yapıya dönüştürür.

    ObjectId -> str, datetime -> ISO8601 + 'Z' şeklinde dönüştürür.
    Dict ve liste içeriklerini de yinelemeli olarak işler.
    """
    if isinstance(doc, datetime):
        return doc.isoformat() + "Z"
    if isinstance(doc, ObjectId):
        return str(doc)
    if isinstance(doc, dict):
        return {key: to_json_safe(value) for key, value in doc.items()}
    if isinstance(doc, (list, tuple)):
        return [to_json_safe(item) for item in doc]
    return doc


def parse_object_id(value):
    """Geçerli bir ObjectId döndürür, geçersizse None."""
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError, ValueError):
        return None


def clean_str(value, default=None):
    """Girdiyi strip edilmiş string olarak döndürür (None ise default)."""
    if value is None:
        return default
    text = str(value).strip()
    return text or default
