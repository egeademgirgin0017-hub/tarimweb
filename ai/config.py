# ═══ ai/config.py ═══
# Central AI Configuration for TOPRAK Platformu

AI_TYPES = {
    "general": {
        "name": "Genel Soru",
        "icon": "💬",
        "description": "Genel tarım ve teknoloji soruları",
    },
    "fertilizer": {
        "name": "Gubre Önerisi",
        "icon": "🌿",
        "description": "Yapılandırmaya gubre türü ve miktar önerisi",
    },
    "soil_analysis": {
        "name": "Toprak Analizi",
        "icon": "🧪",
        "description": "Toprak maddeleri ve pH analizi",
    },
    "irrigation": {
        "name": "Sulama Tavsiyesi",
        "icon": "💧",
        "description": "Kültür ve havaya göre sulama süresi",
    },
    "harvest": {
        "name": "Hasat Tahmini",
        "icon": "📅",
        "description": "Tarih ve koşula göre hasat tahmini",
    },
    "crop": {
        "name": "Bitki Seçimi",
        "icon": "🌾",
        "description": "Bölge ve havaya uygun bitki türleri",
    },
}

AI_SERVICE_MAP = {
    "general": "ai.services.general",
    "fertilizer": "ai.services.fertilizer_recommender",
    "soil_analysis": "ai.services.soil_analyzer",
    "irrigation": "ai.services.irrigation_advisor",
    "harvest": "ai.services.yield_predictor",
    "crop": "ai.services.crop_selector",
}

AI_CONFIG = {
    "ngrok_domain": "drilling-pavilion-badass.ngrok-free.dev",
    "app_port": 8090,
    "supported_types": list(AI_TYPES.keys()),
    "default_type": "general",
}

__all__ = ["AI_TYPES", "AI_SERVICE_MAP", "AI_CONFIG"]
