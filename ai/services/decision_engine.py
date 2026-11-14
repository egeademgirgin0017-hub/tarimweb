"""
AI Karar Motoru
===============

Canlı sensör akışını AI servislerine bağlayan orkestratör.

Sistemdeki 4 AI yeteneğini tek bir karar noktasında toplar:

1. **Akıllı Sulama Önerisi**  -> ``IrrigationPredictor``
2. **Sensör Anomali Tespiti**  -> ``AnomalyDetector``
3. **Çiftlik Verim Tahmini**   -> ``YieldPredictor``
4. **Şablon Tabanlı Bildirim** -> ``NotificationCenter``

Mimari kural (bkz. ``ai/__init__.py``):
    Karar mantığı ``ai/`` katmanında yaşar; ``app/`` yalnızca bu servislere
    delegasyon yapar. Böylece kural tabanlı mükerrer implementasyonlar
    (``app/ml/predictor.py``, ``app/iot/anomaly_detector.py``) tek doğruluk
    kaynağına bağlanır.

Bu modül bilinçli olarak **saf** tutulur: veritabanına yazmaz, e-posta
göndermez, HTTP çağrısı yapmaz. Yan etkilerin üretimi çağıran katmanın
(``app/services/ai_orchestrator.py``) sorumluluğundadır.
"""

import logging
from typing import Any

from ai.services.anomaly_detector import AnomalyDetector
from ai.services.irrigation_predictor import IrrigationPredictor
from ai.services.yield_predictor import YieldPredictor

logger = logging.getLogger(__name__)

# Anomali tespiti eşiği: bu skorun altındaki anomaliler yalnızca kaydedilir,
# kullanıcıya bildirim gönderilmez (gürültü azaltma).
ANOMALY_NOTIFY_MIN_CONFIDENCE = 0.6

# Sulama önerisi için gereken minimum güven skoru. Düşük güvenle cihaza
# komut gönderilmez — aksi halde cihaz gereksiz yere çalışır.
IRRIGATION_MIN_CONFIDENCE = 0.55


class DecisionEngine:
    """AI karar noktası — saf (side-effect'siz) hesaplama katmanı.

    Örnek::

        engine = DecisionEngine()
        karar = engine.evaluate_reading(
            device_id="d1",
            user_id="u1",
            farm_id="f1",
            reading={"soil_moisture": 18, "temperature": 31, "humidity": 40},
        )
        if karar["irrigation"]["should_irrigate"]:
            ...
    """

    def __init__(self) -> None:
        self.irrigation = IrrigationPredictor()
        self.anomaly = AnomalyDetector()
        self.yield_predictor = YieldPredictor()

    # ── 1) Akıllı Sulama Önerisi ───────────────────────────────
    def evaluate_irrigation(
        self, reading: dict, crop_type: str | None = None
    ) -> dict[str, Any]:
        """Sensör okumasından sulama önerisi üretir.

        Args:
            reading: Sensör verisi (soil_moisture, temperature, humidity...).
            crop_type: Ürün tipi; verilirse ürüne özel hedef nem uygulanır.

        Returns:
            ``needs_irrigation``, ``duration_minutes``, ``confidence``,
            ``reason`` alanlarını içeren sözlük. Model yüklenemezse
            kural tabanlı yedek yol devreye girer.
        """
        try:
            humidity = float(reading.get("humidity", 0))
            temperature = float(reading.get("temperature", 0))
            result = self.irrigation.predict(humidity=humidity, temperature=temperature)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Sulama tahmini basarisiz, yedek yola dusuldu: %s", exc)
            return self._fallback_irrigation(reading)

        if not isinstance(result, dict):
            return self._fallback_irrigation(reading)

        needs = bool(result.get("irrigate", False))
        confidence = self._as_float(result.get("confidence"), 0.0)
        duration = self._as_float(result.get("duration_minutes", 0.0))

        # Predictor "moderate" onceliginde sulama önerir ama confidence=0.0
        # raporlar. Bu çelişki yüzünden meşru orta öncelikli öneri her zaman
        # düşük-güven kapısında susturuluyordu; orta öncelik eşiği karşılar.
        if needs and result.get("priority") == "moderate":
            confidence = max(confidence, IRRIGATION_MIN_CONFIDENCE)

        # Dusuk guvenle cihaza komut gonderilmez.
        if needs and confidence < IRRIGATION_MIN_CONFIDENCE:
            needs = False
            duration = 0.0
            result = dict(result)
            result["reason"] = (
                f"{result.get('reason', '')} "
                f"(guven {confidence:.2f} < {IRRIGATION_MIN_CONFIDENCE} esigi; "
                "oneriler uygulanmadi)"
            ).strip()
        else:
            result = dict(result)
            result.setdefault("reason", "Model tabanli sulama karari")

        if crop_type:
            result = dict(result)
            result["crop_type"] = crop_type

        result["needs_irrigation"] = needs
        result["duration_minutes"] = duration
        result["confidence"] = confidence
        return result

    def _fallback_irrigation(self, reading: dict) -> dict[str, Any]:
        """Model yokken kullanilan kural tabanli yedek sulama onerisi."""
        soil = self._as_float(reading.get("soil_moisture"), 50.0)
        temp = self._as_float(reading.get("temperature"), 25.0)

        needs = soil < 40 or temp > 35
        duration = 0.0
        reason = "Toprak nemi yeterli"
        if needs:
            duration = max(10.0, min(60.0, 20.0 + (50.0 - soil) * 0.5))
            reason = f"Toprak nemi dusuk ({soil:.0f}%)"

        return {
            "needs_irrigation": needs,
            "duration_minutes": duration,
            "confidence": 0.6 if needs else 0.1,
            "reason": reason,
            "source": "fallback",
            "soil_moisture": soil,
            "temperature": temp,
        }

    # ── 2) Sensör Anomali Tespiti ──────────────────────────────
    def evaluate_anomaly(self, reading: dict) -> dict[str, Any]:
        """Sensör okumasındaki anomalileri tespit eder.

        Returns:
            ``anomalies`` (liste), ``severity`` (normal/warning/critical),
            ``should_notify`` (bool) alanlarını içeren sözlük.
        """
        anomalies = self.anomaly.check(reading)

        severity = "normal"
        for item in anomalies:
            if item.get("severity") == "critical":
                severity = "critical"
                break
            if item.get("severity") == "high":
                severity = "warning"

        # Guven skoru: kritik anomali 1.0, uyarı 0.8, digerleri 0.5
        if severity == "critical":
            confidence = 1.0
        elif severity == "warning":
            confidence = 0.8
        elif anomalies:
            confidence = 0.5
        else:
            confidence = 0.0

        return {
            "anomalies": anomalies,
            "count": len(anomalies),
            "severity": severity,
            "confidence": confidence,
            "should_notify": bool(anomalies)
            and confidence >= ANOMALY_NOTIFY_MIN_CONFIDENCE,
        }

    def evaluate_sensor_health(self, history: list[float]) -> dict[str, Any]:
        """Sensör arıza / takılma tespiti (geçmiş seri üzerinden)."""
        try:
            return self.anomaly.detect_sensor_failure(history)
        except (AttributeError, TypeError, ValueError) as exc:
            logger.warning("Sensör saglik analizi basarisiz: %s", exc)
            return {"status": "unknown", "detail": "Analiz edilemedi", "samples": 0}

    # ── 3) Çiftlik Verim Tahmini ───────────────────────────────
    def evaluate_yield(
        self, conditions: dict, crop_type: str | None = None
    ) -> dict[str, Any]:
        """Verim tahmini üretir.

        ``crop_type`` verilirse koşullara eklenir; verilmezse koşullardaki
        ``crop_type`` alanı kullanılır.
        """
        payload = dict(conditions)
        if crop_type:
            payload["crop_type"] = crop_type

        try:
            return self.yield_predictor.predict(payload)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Verim tahmini basarisiz: %s", exc)
            return {"error": "Verim tahmini hesaplanamadi", "risk_factors": []}

    # ── 4) Bildirim Merkezi (şablon önceden doldurulur) ────────
    def build_notification_context(
        self, template_id: str, device_id: str, **extra: Any
    ) -> dict[str, Any]:
        """Bildirim şablonu için context hazırlar (gönderim yok)."""
        context = {
            "owner": extra.pop("owner", "Değerli Kullanıcı"),
            "device_id": device_id,
            "timestamp": extra.pop("timestamp", None),
        }
        context.update(extra)
        context.setdefault("timestamp", None)
        return {"template_id": template_id, "context": context}

    # ── Yardımcılar ───────────────────────────────────────────
    @staticmethod
    def _as_float(value: Any, default: float = 0.0) -> float:
        """Değeri güvenli biçimde float'a çevirir."""
        if isinstance(value, bool):
            return default
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
