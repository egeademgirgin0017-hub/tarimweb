"""
Circuit Breaker Pattern — Harici servislara çağrı sırasında hata akışını korur.

Durumlar:
    CLOSED    → normal: hedef servise çağrı yapılır
    OPEN      → hedef servis etkisiz: çağrılar hemen exception döndürür (fail-fast)
    HALF_OPEN → kontrol çağrısı: servisin tekrar hayatta olup olmadığını test eder

Kullanım:
    weather_breaker = CircuitBreaker(name="weather", failure_threshold=3, recovery_timeout=30)

    @weather_breaker.call
    def get_weather(lat, lon):
        return requests.get(...).json()
"""

import functools
import logging
import time
from enum import Enum
from typing import Any
from typing import Callable
from typing import Optional

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpen(Exception):
    """Circuit breaker açık — servis çağrısı engelleniyor."""

    def __init__(self, name: str, state: CircuitState, retry_after: float):
        self.name = name
        self.state = state
        self.retry_after = retry_after
        super().__init__(
            f"CircuitBreaker '{name}' {state.value} — {retry_after:.1f}s sonra tekrar dene"
        )


class CircuitBreaker:
    """Circuit breaker implementation for external service calls.

    Attributes:
        name: Servis adı (loglarda kullanılır).
        failure_threshold: Kaç ardışık hata sonrası OPEN olunur.
        recovery_timeout: OPEN → HALF_OPEN geçişi için beklenti (saniye).
        half_open_max_calls: HALF_OPEN durumunda izin verilen maksimum test çağrı sayısı.
    """

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 1,
        expected_exceptions: tuple = (Exception,),
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.expected_exceptions = expected_exceptions

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0

    @property
    def state(self) -> CircuitState:
        """Mevcut durum (zamanlama ile otomatik geçiş dahil)."""
        if self._state == CircuitState.OPEN:
            if self._last_failure_time is not None:
                elapsed = time.monotonic() - self._last_failure_time
                if elapsed >= self.recovery_timeout:
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_calls = 0
        elif self._state == CircuitState.HALF_OPEN:
            pass  # manuel state yönetimi
        return self._state

    def _record_success(self):
        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.half_open_max_calls:
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                self._success_count = 0
                self._half_open_calls = 0
                logger.info(
                    "CircuitBreaker %s: HALF_OPEN → CLOSED (test başarılı)", self.name
                )
        elif self._state == CircuitState.CLOSED:
            self._failure_count = 0

    def _record_failure(self):
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        if (
            self._state == CircuitState.CLOSED
            and self._failure_count >= self.failure_threshold
        ):
            self._state = CircuitState.OPEN
            logger.warning(
                "CircuitBreaker %s: CLOSED → OPEN (%d hata, %ds sonra yeniden dene)",
                self.name,
                self._failure_count,
                self.recovery_timeout,
            )
        elif self._state == CircuitState.HALF_OPEN:
            self._state = CircuitState.OPEN
            logger.warning(
                "CircuitBreaker %s: HALF_OPEN → OPEN (test başarısız)", self.name
            )

    def _can_call(self) -> bool:
        state = self.state  # property okur, OPEN→HALF_OPEN transition yapar
        if state == CircuitState.CLOSED:
            return True
        if state == CircuitState.HALF_OPEN:
            if self._half_open_calls >= self.half_open_max_calls:
                return False
            self._half_open_calls += 1
            return True
        return False

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Circuit breaker kontrolüyle fonksiyon çağrısı.

        Args:
            func: Çağrılacak fonksiyon.
            *args, **kwargs: Fonksiyona geçilecek argümanlar.

        Returns:
            Fonksiyonun dönüş değeri.

        Raises:
            CircuitBreakerOpen: Servis OPEN iken çağrı yapılmaya çalışılırsa.
            Any exception: Fonksiyon bir exception fırlatırlırsa (eğer `expected_exceptions` dışındaysa).
        """
        if not self._can_call():
            raise CircuitBreakerOpen(self.name, self.state, self.recovery_timeout)

        try:
            result = func(*args, **kwargs)
            self._record_success()
            return result
        except self.expected_exceptions as e:
            self._record_failure()
            logger.warning("CircuitBreaker %s caught: %s", self.name, e)
            raise

    def __call__(self, func: Callable) -> Callable:
        """데코레이터 olarak kullan: @circuit_breaker"""

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            return self.call(func, *args, **kwargs)

        return wrapper
