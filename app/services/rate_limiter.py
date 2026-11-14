"""
User Tier Rate Limiting - Farklı kullanıcı seviyeleri için farklı limitler
"""

from bson import ObjectId
from bson.errors import InvalidId

from app import limiter


class UserTier:
    """Kullanıcı seviyeleri"""

    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"
    ADMIN = "admin"


# Tier bazlı limitler
TIER_LIMITS = {
    UserTier.FREE: {
        "default": ["100 per hour", "10 per minute"],
        "login": "5 per minute",
        "api": "50 per hour",
        "export": "5 per day",
        "search": "20 per hour",
    },
    UserTier.PRO: {
        "default": ["1000 per hour", "100 per minute"],
        "login": "10 per minute",
        "api": "500 per hour",
        "export": "50 per day",
        "search": "200 per hour",
    },
    UserTier.ENTERPRISE: {
        "default": ["10000 per hour", "500 per minute"],
        "login": "20 per minute",
        "api": "5000 per hour",
        "export": "500 per day",
        "search": "2000 per hour",
    },
    UserTier.ADMIN: {
        "default": ["100000 per hour", "5000 per minute"],
        "login": "100 per minute",
        "api": "50000 per hour",
        "export": "5000 per day",
        "search": "20000 per hour",
    },
}


def get_user_tier(user_id=None):
    """Kullanıcı tier'ını belirle"""
    if user_id is None:
        # JWT token'dan al
        from app.core.auth import get_current_user

        user = get_current_user()
        if user:
            return user.get("tier", UserTier.FREE)
        return UserTier.FREE

    # Veritabanından al
    from app.database import db

    try:
        oid = ObjectId(user_id)
    except (InvalidId, TypeError):
        return UserTier.FREE
    user = db.users.find_one({"_id": oid})
    return user.get("tier", UserTier.FREE) if user else UserTier.FREE


def tier_limit(endpoint_type="default"):
    """Tier bazlı rate limit decorator'ı.

    Flask-Limiter'in *callable limit* API'sini kullanır: limit fonksiyonu
    dekorasyon anında bir kez kaydedilir, değeri istek anında kullanıcının
    tier'ından hesaplanır. (Eskiden request-time'da ``limiter.limit(...)``
    yeni dekoratör üretiliyordu; Flask-Limiter bu kullanımı kaydetmez,
    limit uygulanmaz ve her istekte yeni closure üretilirdi.)
    """

    def _dynamic_limit():
        tier = get_user_tier()
        limits = TIER_LIMITS.get(tier, TIER_LIMITS[UserTier.FREE])
        value = limits.get(endpoint_type, limits["default"])
        # default alanı ["X per hour", "Y per minute"] listesidir; en sıkışıği
        # (dakikalık) limit Flask-Limiter'a verilir.
        return value[0] if isinstance(value, list) else value

    def decorator(f):
        return limiter.limit(_dynamic_limit)(f)

    return decorator


def check_tier_limit(user_id, endpoint_type="api"):
    """Kullanıcının limitini kontrol et"""
    tier = get_user_tier(user_id)
    limits = TIER_LIMITS.get(tier, TIER_LIMITS[UserTier.FREE])

    return {
        "tier": tier,
        "limits": limits,
        "can_proceed": True,  # Redis kontrolü burada yapılabilir
    }
