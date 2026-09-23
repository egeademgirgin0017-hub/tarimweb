"""app/services/circuit_breaker.py — durum makinesi testleri (DB'siz).

Zaman tabanlı geçişler monkeypatch'lenmiş time.monotonic ile kontrol edilir.
"""

import pytest

from app.services.circuit_breaker import CircuitBreaker
from app.services.circuit_breaker import CircuitBreakerOpen
from app.services.circuit_breaker import CircuitState


class FakeClock:
    """time.monotonic yerine geçen kontrol edilebilir saat."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr("app.services.circuit_breaker.time.monotonic", c)
    return c


def _always_ok():
    return "ok"


def _always_fail(exc=RuntimeError("servis down")):
    raise exc


# ---------------------------------------------------------------------------
# CLOSED durumu
# ---------------------------------------------------------------------------
class TestClosedState:
    def test_initial_state_is_closed(self):
        assert CircuitBreaker(name="t").state == CircuitState.CLOSED

    def test_success_passes_through_and_returns_value(self):
        breaker = CircuitBreaker(name="t")
        assert breaker.call(_always_ok) == "ok"
        assert breaker.state == CircuitState.CLOSED

    def test_success_in_closed_resets_failure_count(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=3)
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(_always_fail)
        breaker.call(_always_ok)  # failure_count -> 0
        for _ in range(2):
            with pytest.raises(RuntimeError):
                breaker.call(_always_fail)
        assert breaker.state == CircuitState.CLOSED  # esik asilmadi

    def test_failures_below_threshold_stay_closed(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=5)
        for _ in range(4):
            with pytest.raises(RuntimeError):
                breaker.call(_always_fail)
        assert breaker.state == CircuitState.CLOSED


# ---------------------------------------------------------------------------
# CLOSED -> OPEN
# ---------------------------------------------------------------------------
class TestOpenState:
    def test_threshold_failures_open_the_circuit(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=3, recovery_timeout=30)
        for _ in range(3):
            with pytest.raises(RuntimeError):
                breaker.call(_always_fail)
        assert breaker.state == CircuitState.OPEN

    def test_open_circuit_fails_fast(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=1, recovery_timeout=30)
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)

        with pytest.raises(CircuitBreakerOpen) as exc_info:
            breaker.call(_always_ok)
        assert exc_info.value.name == "t"
        assert exc_info.value.state == CircuitState.OPEN
        assert exc_info.value.retry_after == 30
        assert "t" in str(exc_info.value)

    def test_open_blocks_even_successful_functions(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=1, recovery_timeout=30)
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        with pytest.raises(CircuitBreakerOpen):
            breaker.call(_always_ok)  # OPEN iken fonksiyon hic calistirilmaz


# ---------------------------------------------------------------------------
# OPEN -> HALF_OPEN -> CLOSED / OPEN
# ---------------------------------------------------------------------------
class TestHalfOpenState:
    def test_recovery_timeout_transitions_to_half_open(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=1, recovery_timeout=30)
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        assert breaker.state == CircuitState.OPEN

        clock.advance(29)
        assert breaker.state == CircuitState.OPEN  # henuz sure dolmadi

        clock.advance(1)
        assert breaker.state == CircuitState.HALF_OPEN

    def test_half_open_success_closes_circuit(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=1, recovery_timeout=30)
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        clock.advance(30)

        assert breaker.call(_always_ok) == "ok"
        assert breaker.state == CircuitState.CLOSED
        # CLOSED'a dondu ve sayac sifirlandi; esik=1 oldugu icin tek hata yeniden acar
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        assert breaker.state == CircuitState.OPEN

    def test_half_open_failure_reopens_circuit(self, clock):
        breaker = CircuitBreaker(name="t", failure_threshold=1, recovery_timeout=30)
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        clock.advance(30)

        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        assert breaker.state == CircuitState.OPEN

    def test_half_open_max_calls_limits_test_calls(self, clock):
        breaker = CircuitBreaker(
            name="t",
            failure_threshold=1,
            recovery_timeout=30,
            half_open_max_calls=2,
        )
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        clock.advance(30)  # HALF_OPEN, kota = 2

        assert breaker.call(_always_ok) == "ok"  # 1. test cagrisi
        assert breaker.call(_always_ok) == "ok"  # 2. test cagrisi -> CLOSED
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        clock.advance(30)  # tekrar HALF_OPEN
        assert breaker.call(_always_ok) == "ok"


# ---------------------------------------------------------------------------
# expected_exceptions & dekaratör
# ---------------------------------------------------------------------------
class TestExpectedExceptionsAndDecorator:
    def test_unexpected_exception_not_counted(self, clock):
        breaker = CircuitBreaker(
            name="t",
            failure_threshold=1,
            expected_exceptions=(RuntimeError,),
        )
        with pytest.raises(ValueError):
            breaker.call(_always_fail, ValueError("beklenmeyen"))
        assert breaker.state == CircuitState.CLOSED  # sayilmadi

    def test_expected_exception_counted_and_reraised(self, clock):
        breaker = CircuitBreaker(
            name="t",
            failure_threshold=1,
            expected_exceptions=(RuntimeError,),
        )
        with pytest.raises(RuntimeError):
            breaker.call(_always_fail)
        assert breaker.state == CircuitState.OPEN

    def test_decorator_usage(self, clock):
        breaker = CircuitBreaker(name="deco", failure_threshold=2, recovery_timeout=10)

        @breaker
        def flaky():
            return 42

        assert flaky() == 42
        assert flaky.__name__ == "flaky"  # functools.wraps korunur

    def test_decorator_opens_after_threshold(self, clock):
        breaker = CircuitBreaker(name="deco", failure_threshold=1, recovery_timeout=30)

        @breaker
        def boom():
            raise RuntimeError("x")

        with pytest.raises(RuntimeError):
            boom()
        with pytest.raises(CircuitBreakerOpen):
            boom()
