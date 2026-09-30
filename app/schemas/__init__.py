"""
API Request/Response şemaları - OpenAPI dokümantasyonu için tip tanımları.
"""

from dataclasses import dataclass
from typing import Any
from typing import Optional


def coerce_float(
    data: dict, key: str, default: Optional[float] = None
) -> Optional[float]:
    """Dictionary'den float değer al, geçersizse default döndür.

    Args:
        data: Kaynak dictionary
        key: Aranan anahtar
        default: Geçersiz değer durumunda döndürülecek varsayılan değer

    Returns:
        Float değer veya default
    """
    value = data.get(key)
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def require_fields(data: dict, *fields: str) -> Optional[str]:
    """Zorunlu alanların kontrolü.

    Args:
        data: Kontrol edilecek dictionary
        *fields: Zorunlu alan isimleri

    Returns:
        Eksik alan adı veya None (tamamsa)
    """
    for f in fields:
        if f not in data or data[f] is None:
            return f
    return None


@dataclass
class ApiResponse:
    """Standart API yanıtı"""

    success: bool = True
    message: str = ""
    data: Optional[Any] = None
    error: Optional[str] = None
    meta: Optional[dict] = None
