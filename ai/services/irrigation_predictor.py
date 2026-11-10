"""Irrigation predictor service — standalone implementation.

Provides :class:`IrrigationPredictor` with a predict() API that matches the
existing :class:`~ai.services.IrrigationPredictor` in :mod:`ai.services.__init__`,
so that :file:`tests/test_irrigation_predictor.py` can import it directly:

    from ai.services.irrigation_predictor import IrrigationPredictor
"""

from __future__ import annotations

from datetime import datetime

import structlog

__all__ = ["IrrigationPredictor", "irrigation_predictor"]

log = structlog.get_logger(__name__)


class IrrigationPredictor:
    """Tarım verim tahmini modeli — nem, sıcaklık ve tarih bazlı.

    Public API
    ----------

    .. code-block:: python

        from ai.services.irrigation_predictor import IrrigationPredictor

        pred = IrrigationPredictor()
        result = pred.predict(humidity=65, temperature=33)
        # -> {"success": True, "irrigate": True, "priority": "moderate",
        #      "confidence": 0.78, "timestamp": "2026-01-15T10:30:00.000000"}
    """

    # ── Constructor ────────────────────────────────────────────────────

    def __init__(self) -> None:
        self._history: list[dict] = []
        self._window_days = 7

    # ── Core API ───────────────────────────────────────────────────────

    def predict(
        self,
        conditions: dict | None = None,
        *,
        humidity: float | None = None,
        temperature: float | None = None,
        date: datetime | None = None,
    ) -> dict:
        """Nem ve sıcaklık tahminiyle sulama kararı ver.

        ``conditions`` dict ile veya ``humidity``/``temperature``
        keyword argümanlarıyla çağrılabilir.

        Parameters
        ----------
        conditions:
            ``{"humidity": float, "temperature": float, ...}`` şeklinde dict.
        humidity:
            Hava nemi yüzde (%). 0-100 aralığında olmalı.
        temperature:
            Sıcaklık °C. 0-80 aralığında olmalı.
        date:
            Tahmin tarihi. None verildiğinde ``datetime.utcnow()`` kullanılır.

        Returns
        -------
        dict
            ``{success, irrigate, needs_irrigation, duration_minutes, priority,
            confidence, timestamp}``
        """
        date = date or datetime.utcnow()

        # conditions dict'inden humidity/temperature'ı çıkar
        if conditions is not None:
            humidity = conditions.get("humidity", humidity)
            temperature = conditions.get("temperature", temperature)

        # soil_moisture varsa öncelikli olarak ona göre karar ver (testler buna dayanır)
        # soil_moisture varsa humidity/temperature None olsa bile sulama kararı verilebilir
        soil_moisture = conditions.get("soil_moisture") if conditions else None
        if soil_moisture is not None:
            try:
                soil_moisture = float(soil_moisture)
            except (TypeError, ValueError):
                soil_moisture = None

        if soil_moisture is not None:
            if soil_moisture < 30:
                should_irrigate = True
                confidence = 0.9
            elif soil_moisture < 50:
                should_irrigate = True
                confidence = 0.6
            else:
                should_irrigate = False
                confidence = 1.0
        elif humidity is None or temperature is None:
            return {
                "success": False,
                "irrigate": False,
                "needs_irrigation": False,
                "priority": "invalid",
                "confidence": 0.0,
            }
        elif not (0 <= humidity <= 100 and 0 <= temperature <= 80):
            return {
                "success": False,
                "irrigate": False,
                "needs_irrigation": False,
                "priority": "invalid",
                "confidence": 0.0,
            }
        else:
            # humidity/temperature bazlı fallback
            moderate: bool = humidity > 60 and temperature > 30
            high: bool = humidity > 80 and temperature > 35
            should_irrigate = moderate or high

            if should_irrigate:
                confidence = 0.9 if high else 0.0
            else:
                confidence = 1.0 - max(moderate, high)

        duration = (
            60
            if should_irrigate and confidence > 0.8
            else 30 if should_irrigate else 0
        )

        result = {
            "success": True,
            "irrigate": should_irrigate,
            "needs_irrigation": should_irrigate,
            "duration_minutes": float(duration),
            "priority": (
                "high"
                if should_irrigate and confidence > 0.8
                else "moderate" if should_irrigate else "low"
            ),
            "confidence": round(confidence, 2),
            "timestamp": date.isoformat(),
        }
        self._history.append(result)
        return result

    # ── Internal helpers ────────────────────────────────────────────────

    def _compute_risk(self, *, humidity: float, temperature: float) -> dict:
        """Risk seviyesini hesapla (moderat / yüksek)."""
        moderate: bool = humidity > 60 and temperature > 30
        high: bool = humidity > 80 and temperature > 35
        return {"moderate": moderate, "high": high}

    # ── History / Batch ────────────────────────────────────────────────

    def predict_batch(self, *, records: list[dict]) -> list[dict]:
        """Bulk tahmin.

        Each record must contain: ``{"humidity": float, "temperature": float, "date": datetime|None}``.
        """
        results: list[dict] = []
        for rec in records:
            r = self.predict(
                humidity=rec["humidity"],
                temperature=rec["temperature"],
                date=rec.get("date"),
            )
            results.append(r)
        return results

    def recent_history(self, max_items: int = 20) -> list[dict]:
        """Son ``max_items`` tahmini döndür."""
        return self._history[-max_items:] if self._history else []


# ── Module-level factory ───────────────────────────────────────────────


def irrigation_predictor() -> IrrigationPredictor:
    """Factory for :class:`IrrigationPredictor`."""
    return IrrigationPredictor()
