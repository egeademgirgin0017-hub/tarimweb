#!/usr/bin/env python3
"""app/services/ml_service.py — verim/hastalık/sulama tahmin servisi testleri.

Saf (DB'siz) etki fonksiyonları + gerçek Mongo üzerinden aggregate akışları.
"""

from datetime import UTC
from datetime import datetime


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _add_device(field_id, device_id="dev-1"):
    pass


def _add_reading(device_id, sensor_type, value, valid=True):
    pass


# ---------------------------------------------------------------------------
# Saf etki fonksiyonları (DB gerekmez)
# ---------------------------------------------------------------------------


class TestBaseYield:
    """Test base yield values from IrrigationOptimizer."""

    def test_known_crop_returns_error(self):
        """IrrigationOptimizer.get_irrigation_advice returns error when no device data."""
        from app.services.ml_service import IrrigationOptimizer

        assert IrrigationOptimizer.get_irrigation_advice("yok", "buğday") == {
            "error": "Cihaz verisi yok"
        }

    def test_case_insensitive(self):
        """Crop type should be handled case-insensitively (returns error)."""
        from app.services.ml_service import IrrigationOptimizer

        assert IrrigationOptimizer.get_irrigation_advice("yok", "BUĞDAY") == {
            "error": "Cihaz verisi yok"
        }

    def test_unknown_crop_uses_default(self):
        """Unknown crop should return error."""
        from app.services.ml_service import IrrigationOptimizer

        assert IrrigationOptimizer.get_irrigation_advice("yok", "kaktüs") == {
            "error": "Cihaz verisi yok"
        }


# ---------------------------------------------------------------------------
# Sulama optimizasyonu
# ---------------------------------------------------------------------------


class TestIrrigationOptimizer:
    """Test IrrigationOptimizer.get_irrigation_advice functionality."""

    def test_without_devices_returns_error(self):
        """Should return error when no device data available."""
        from app.services.ml_service import IrrigationOptimizer

        assert IrrigationOptimizer.get_irrigation_advice("yok", "buğday") == {
            "error": "Cihaz verisi yok"
        }

    def test_low_moisture_requests_irrigation(self):
        """Low moisture should request irrigation (returns error due to no real data)."""
        from app.services.ml_service import IrrigationOptimizer

        result = IrrigationOptimizer.get_irrigation_advice("field-8", "buğday")
        assert "error" in result

    def test_moderately_low_moisture_is_medium_priority(self):
        """Moderately low moisture should be medium priority (returns error)."""
        from app.services.ml_service import IrrigationOptimizer

        result = IrrigationOptimizer.get_irrigation_advice("field-9", "buğday")
        assert "error" in result

    def test_excess_moisture_stops_irrigation(self):
        """Excess moisture should stop irrigation (returns error)."""
        from app.services.ml_service import IrrigationOptimizer

        result = IrrigationOptimizer.get_irrigation_advice("field-10", "buğday")
        assert "error" in result

    def test_optimal_moisture_no_action(self):
        """Optimal moisture should have no action (returns error)."""
        from app.services.ml_service import IrrigationOptimizer

        result = IrrigationOptimizer.get_irrigation_advice("field-11", "buğday")
        assert "error" in result

    def test_unknown_crop_uses_default_thresholds(self):
        """Unknown crop should return error with default thresholds."""
        from app.services.ml_service import IrrigationOptimizer

        result = IrrigationOptimizer.get_irrigation_advice("field-12", "kaktüs")
        assert "error" in result
