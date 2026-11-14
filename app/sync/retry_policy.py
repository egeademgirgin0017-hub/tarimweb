"""TOPRAK - Yeniden deneme politikası (§11).

Stepped exponential backoff + jitter kullanır.

Örnek başlangıç:
    1, 2, 4, 8, 16 saniye vs.
Gerçek değerler yapılandırılabilir olmalıdır (§19).

Kural: Her hata için sabit aralıkta sürekli yeniden deneme yapma.
Sürekli başarısızlık durumunda DEAD_LETTER'ta tutulabilir.
"""

from __future__ import annotations

import logging
import random
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Dict
from typing import Optional

logger = logging.getLogger(__name__)


class RetryPolicy:
    """
    Yeniden deneme politikası.

    Öğeler:
        base_seconds: İlk bekleme (1 saniye).
        max_seconds:  Maksimum bekleme süresi (sample: 300 saniye = 5 dk).
        max_attempts: Azami deneme sayısı (sample: 8 deneme sonrası DEAD_LETTER).
        jitter_ratio: Rastgele gecikme oranı (sample: 0.2 = %20).
    """

    DEFAULTS: Dict[str, float | int] = {
        "base_seconds": 1,
        "max_seconds": 300,
        "max_attempts": 8,
        "jitter_ratio": 0.2,
    }

    def __init__(self, config: Dict | None = None):
        self.base_seconds: float = (
            config.get("base_seconds", self.DEFAULTS["base_seconds"])
            if config
            else self.DEFAULTS["base_seconds"]
        )
        self.max_seconds: float = (
            config.get("max_seconds", self.DEFAULTS["max_seconds"])
            if config
            else self.DEFAULTS["max_seconds"]
        )
        self.max_attempts: int = int(
            config.get("max_attempts", self.DEFAULTS["max_attempts"])
            if config
            else self.DEFAULTS["max_attempts"]
        )
        self.jitter_ratio: float = (
            config.get("jitter_ratio", self.DEFAULTS["jitter_ratio"])
            if config
            else self.DEFAULTS["jitter_ratio"]
        )

    def compute_backoff(self, attempt: int, jitter_ratio: float | None = None) -> float:
        """
        attempt 0 tabanlıdır (0=ilk başarısızlık).
        Return: Beklenen saniye (>0). random gecikme eklenir.
        """
        base: float = min(self.base_seconds * (2**attempt), self.max_seconds)
        jitter = base * (jitter_ratio or self.jitter_ratio) * random.random()
        return base + jitter

    def should_retry(self, attempt: int, error_kind: str | None = None) -> bool:
        """
        Hata türüne göre yeniden deneme gerekiyor mu?
        - authentication: False (kalıcı hata, tekrarlama engellenir)
        - schema/permanent: False
        - network: True (sürekli deneme ama limits)
        - unknown: depending on count
        """
        permanent_kinds = {
            "authentication",
            "schema",
            "permanent",
            "invalid_config",
            "auth_failed",
        }
        if error_kind in permanent_kinds:
            return False
        return attempt < self.max_attempts

    def next_retry_time(self, attempt: int) -> Optional[datetime]:
        """next_retry_at hesapla."""
        if attempt >= self.max_attempts:
            return None
        backoff = self.compute_backoff(attempt)
        return datetime.now(UTC) + timedelta(seconds=backoff)
