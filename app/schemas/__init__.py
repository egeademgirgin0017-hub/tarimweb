"""İstek doğrulama şemaları ve yardımcıları.

Route katmanında tekrar eden basit doğrulamaları tek noktada toplar:
zorunlu alan kontrolü, metin temizleme ve tip kontrolü.
"""
from app.utilities import clean_str


def require_fields(data, *names):
    """Zorunlu alan kontrolü. Eksik alan listesini döndürür."""
    missing = []
    for name in names:
        value = data.get(name)
        if value is None or clean_str(value) == "":
            missing.append(name)
    return missing


def coerce_float(data, name, default=None):
    """Alanı float'a çevirir; çevrilemezse default değeri döndürür."""
    raw = data.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default
