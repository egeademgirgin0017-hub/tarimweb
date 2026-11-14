# ═══ ai/__init__.py ═══
# AI Package - TOPRAK Platformu

from ai.config import AI_CONFIG
from ai.config import AI_SERVICE_MAP
from ai.config import AI_TYPES


def get_ai_service(query_type: str = "general"):
    """
    Verilen query tipine göre AI servisini döndürür.

    Args:
        query_type: 'general', 'fertilizer', 'soil_analysis', 'irrigation', 'harvest', 'crop'

    Returns:
        AI servis nesnesi veya None
    """
    # Dinamik import - servis modülleri varsayılan olarak mevcut kabul edilir
    # Gerçek implementasyonda bu modüller ai/services/ içinde olmalı
    from ai.services import get_service

    return get_service(query_type)


# Kolay erişim için tanımlayalım
ai_service = get_ai_service()

__all__ = ["AI_CONFIG", "AI_TYPES", "AI_SERVICE_MAP", "get_ai_service", "ai_service"]
