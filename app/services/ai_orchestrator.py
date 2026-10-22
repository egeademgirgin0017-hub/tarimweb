# app/services/ai_orchestrator.py - AI Karar Moğrafy
# ---------- decision_engine köprüsü ----------
from ai.services.decision_engine import DecisionEngine
from ai.services.yield_predictor import YieldPredictor
from ai.services.notification_center import NotificationCenter
import logging

logger = logging.getLogger(__name__)


class AIOrchestrator:
    """AI servislerini orkestren eden merkezi sınıf.

    DecisionEngine, YieldPredictor ve NotificationCenter servislerini
    tek arayüz altında birleştirir.

    Attributes:
        predictions: Kaydedilen tahminler (crop_name -> veri)
        model_metrics: Model metrikleri (crop_name -> metrikler)
    """

    def __init__(self) -> None:
        self.predictions: dict[str, dict] = {}
        self.model_metrics: dict[str, dict] = {}
        self._decision_engine = DecisionEngine()
        self._yield_predictor = YieldPredictor()
        self._notification_center = NotificationCenter()

    def record_prediction(self, crop_name: str, data: dict) -> None:
        """Tahmin sonucunu kaydeder."""
        self.predictions[crop_name] = data

    def record_metrics(self, crop_name: str, data: dict) -> None:
        """Model metriklerini kaydeder."""
        self.model_metrics[crop_name] = data

    def get_metrics(self, crop_name: str) -> dict:
        """Belirli bir ürünün metriklerini döner."""
        return self.model_metrics.get(crop_name, {})

    def evaluate_field_conditions(
        self,
        temperature: float,
        humidity: float,
        soil_moisture: float,
        historical_data: dict | None = None,
    ) -> dict:
        """
        SENSOR GİRİMLERİ üzerinden AI kararını app katmanına sunar.
        - `DecisionEngine` sulama ve anomali kararı üretir
        - `YieldPredictor` verim tahmini yapar
        - `NotificationCenter` anomali uyarısını tetikler
        """
        try:
            reading = {
                "temperature": temperature,
                "humidity": humidity,
                "soil_moisture": soil_moisture,
            }

            # 1) Karar motoru: sulama kararı
            decision = self._decision_engine.evaluate_irrigation(reading)

            # 2) Anomali tespiti
            anomaly = self._decision_engine.evaluate_anomaly(reading)
            anomaly_score = float(anomaly.get("confidence", 0.0))

            # 3) Verim tahmini
            yield_estimate = self._yield_predictor.predict(reading)

            # 4) Anomali bildirimi (güven skoru > 0.7 ise)
            if anomaly_score > 0.7:
                self._notification_center.send(
                    template_id="anomaly_alert",
                    to="admin@ciftlik.local",
                    context={
                        "device_id": "field_sensor",
                        "value": anomaly_score,
                        "severity": anomaly.get("severity", "warning"),
                        "timestamp": None,
                    },
                )

            return {
                "decision": decision,
                "yield_estimate": yield_estimate,
                "anomaly_detected": anomaly_score > 0.7,
                "anomaly_score": anomaly_score,
            }

        except Exception as e:  # pylint: disable=broad-except
            logger.exception("AI evaluator failed")
            return {
                "decision": {"irrigation": "low", "reason": "evaluator error"},
                "yield_estimate": 0.0,
                "anomaly_detected": False,
                "anomaly_score": 0.0,
            }


# Backwards-compatible module-level convenience wrapper
_orchestrator = AIOrchestrator()


def evaluate_field_conditions(
    temperature: float,
    humidity: float,
    soil_moisture: float,
    historical_data: dict | None = None,
) -> dict:
    """Module-level convenience wrapper around AIOrchestrator.evaluate_field_conditions."""
    return _orchestrator.evaluate_field_conditions(
        temperature, humidity, soil_moisture, historical_data
    )