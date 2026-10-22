# app/services/ai_orchestrator.py - AI Karar Moğrafy
# ---------- decision_engine köprüsü ----------
from ai.services.decision_engine import decide_irrigation, get_anomaly_score
from ai.services.yield_predictor import predict_yield
from ai.services.notification_center import notify_anomaly
import logging

logger = logging.getLogger(__name__)


def evaluate_field_conditions(
    temperature: float,
    humidity: float,
    soil_moisture: float,
    historical_data: dict | None = None,
) -> dict:
    """
    SENSOR GİRİMLERİ üzerinden AI kararını app katmanına sunar.
    - `decision_engine` iç aktarılır (sadece bu modülden)
    - `yield_predictor` mevsimselliği hesaplar
    - `notification_center` anomali uyarılarını tetikler
    """
    try:
        # 1) Karar motoru: sulama/ilave kararı
        decision = decide_irrigation(
            temperature=temperature,
            humidity=humidity,
            soil_moisture=soil_moisture,
            historical=historical_data or {},
        )

        # 2) Verim tahmini
        yield_estimate = predict_yield(
            temperature=temperature,
            humidity=humidity,
            soil_moisture=soil_moisture,
        )

        # 3) Anomalıysa bildirim
        anomaly_score = decision.get("anomaly_score")
        if anomaly_score and anomaly_score > 0.7:
            notify_anomaly(
                metric="field_conditions",
                value=anomaly_score,
                level="warning",
            )

        return {
            "decision": decision,
            "yield_estimate": yield_estimate,
            "anomaly_detected": anomaly_score > 0.7 if anomaly_score else False,
        }

    except Exception as e:  # pylint: disable=broad-except
        logger.exception("AI evaluator failed")
        return {
            "decision": {"irrigation": "low", "reason": "evaluator error"},
            "yield_estimate": 0.0,
            "anomaly_detected": False,
        }