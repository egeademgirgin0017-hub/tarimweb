"""
AI Dashboard API
================
Dashboard için AI önerileri ve istatistikler.
"""

import logging
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request

from ai.data.collector import DataCollector
from ai.services.crop_recommender import CropRecommender
from ai.services.irrigation_predictor import IrrigationPredictor
from ai.services.model_registry import current_models
from app import limiter
from app.core.auth import token_required

logger = logging.getLogger(__name__)

dashboard_bp = Blueprint("ai_dashboard", __name__, url_prefix="/api/ai/dashboard")

predictor = IrrigationPredictor()
recommender = CropRecommender()
collector = DataCollector()

# Tembel yükleme: modül seviyesinde import app paketi başlatılırken
# dairesel import yaratıyordu (ai.api -> ai.services.anomaly_detector ->
# app.services.anomaly_detector -> app/__init__.py -> ai.routes -> ai.api).
_detector = None


def _get_detector():
    global _detector
    if _detector is None:
        from ai.services.anomaly_detector import AnomalyDetector

        _detector = AnomalyDetector()
    return _detector


def _serialize_prediction(record: dict) -> dict:
    """Mongo kaydini JSON uyumlu hale getirir."""
    out = {}
    for key, value in record.items():
        if key == "_id":
            out["id"] = str(value)
            continue
        if isinstance(value, datetime):
            out[key] = value.isoformat() + "Z"
        else:
            out[key] = value
    return out


def _device_id(device):
    """Cihazın kanonik kimliği; yoksa `None`.

    9.34: burada doğrudan `device["device_id"]` okunuyordu ve cihaz
    belgesinde alan bulunmayınca **500** fırlatıyordu. Kimlik
    `get_all_devices` tarafından normalize edilse bile (bkz.
    ai/data/collector.py) eksik/bozuk belge yüzünden uç düşmemeli.
    """
    kimlik = device.get("device_id") or device.get("_id")
    return str(kimlik) if kimlik else None


@dashboard_bp.route("/overview", methods=["GET"])
# 9.59 GUVENLIK: bu blueprint HICBIR ucunda `token_required` yoktu.
# Canli dogrulama: kimliksiz istemciyle 4 GET ucu 200 donuyordu.
# `/irrigation-command` ise cihaza sulama komutu YAZIYOR — kimliksiz
# biri ciftcinin tarlasini sulandirabilirdi.
# @token_required EN USTTE olmali: aksi halde govde dogrulamasi yetkiden
# once calisir ve 401 yerine 400 doner.
@token_required
@limiter.limit("60 per minute")
def overview():
    """AI dashboard genel bakış."""
    devices = collector.get_all_devices()

    device_stats = []
    for device in devices[:5]:  # İlk 5 cihaz
        kimlik = _device_id(device)
        if not kimlik:
            continue  # kimliksiz cihazla tahmin üretilemez
        history = collector.get_sensor_history(kimlik, hours=1)
        if history:
            latest = history[0]
            prediction = predictor.predict(latest)
            anomalies = _get_detector().check(latest)
            collector.save_prediction(kimlik, prediction)

            device_stats.append(
                {
                    "device_id": kimlik,
                    "name": device.get("name", "Bilinmeyen"),
                    "latest_reading": latest,
                    "prediction": prediction,
                    "anomalies": anomalies,
                }
            )

    return jsonify({"device_count": len(devices), "devices": device_stats})


@dashboard_bp.route("/recommendations", methods=["GET"])
@token_required
@limiter.limit("60 per minute")
def recommendations():
    """AI önerileri."""
    # Son sensör verilerini al
    devices = collector.get_all_devices()

    all_recommendations = []
    for device in devices[:3]:
        kimlik = _device_id(device)
        if not kimlik:
            continue
        history = collector.get_sensor_history(kimlik, hours=1)
        if history:
            latest = history[0]
            prediction = predictor.predict(latest)

            if prediction["needs_irrigation"]:
                all_recommendations.append(
                    {
                        "device_id": kimlik,
                        "name": device.get("name", "Bilinmeyen"),
                        "action": "irrigate",
                        "duration": prediction["duration_minutes"],
                        "confidence": prediction["confidence"],
                        "reason": prediction["reason"],
                    }
                )

    return jsonify(
        {"recommendations": all_recommendations, "count": len(all_recommendations)}
    )


@dashboard_bp.route("/crops", methods=["POST"])
@token_required
@limiter.limit("30 per hour")
def crop_suggestions():
    """Mahsul önerileri."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Veri gerekli"}), 400

    suggestions = recommender.recommend(data, top_n=5)
    return jsonify({"suggestions": suggestions})


@dashboard_bp.route("/history", methods=["GET"])
@token_required
@limiter.limit("60 per minute")
def history():
    """Cihaz bazli gecmis tahmin kayitlari."""
    device_id = request.args.get("device_id", "")
    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400
    # 9.34: `int(...)` korumasızdı → `?limit=abc` **500** fırlatıyordu.
    # Bozuk kullanıcı girdisi 500 değil 400 olmalı.
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        return jsonify({"error": "limit sayısal olmalı"}), 400
    if limit < 1:
        return jsonify({"error": "limit en az 1 olmalı"}), 400
    limit = min(limit, 200)

    predictions = collector.get_predictions(device_id, limit=limit)
    return jsonify(
        {
            "device_id": device_id,
            "count": len(predictions),
            "predictions": [_serialize_prediction(p) for p in predictions],
        }
    )


@dashboard_bp.route("/models", methods=["GET"])
@token_required
@limiter.limit("30 per hour")
def models():
    """Egitilmis model surumleri ve metrikler."""
    return jsonify({"models": current_models()})


@dashboard_bp.route("/irrigation-command", methods=["POST"])
@token_required
@limiter.limit("30 per hour")
def irrigation_command():
    """
    Sulama komut zinciri: sensör verisi -> AI tahmini -> esik degerlendirme ->
    komut kaydi (+ audit). Cihaz espressif tarafindaki sulama actuator'una
    MQTT/WS ile yonlendirilir; cihaz cevrimdisi ise komut kuyruktan cekilir.
    """
    from datetime import datetime as _dt

    from app.database import db

    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id", "")
    if not device_id:
        return jsonify({"error": "device_id gerekli"}), 400

    # 9.59 DUZELTME: `float(data.get(...))` korumasizdi - istemci metin
    # gonderdiginde (ornegin soil_moisture: "abc") 500 firlatiyordu.
    # Bozuk kullanici girdisi 400 olmali, sunucu hatasi degil.
    SAYISAL_ALANLAR = {
        "soil_moisture": 0.0,
        "air_temperature": 0.0,
        "air_humidity": 0.0,
        "soil_ph": 6.5,
        "light_intensity": 0.0,
    }
    features = {}
    for alan, varsayilan in SAYISAL_ALANLAR.items():
        ham = data.get(alan, varsayilan)
        try:
            features[alan] = float(ham)
        except (TypeError, ValueError):
            return jsonify({"error": f"{alan} sayisal olmali"}), 400

    # 9.59 DÜZELTME: burada `from ai.services.irrigation_predictor import predictor`
    # yaziliyordu ama modulde **`predictor` ADLI BIR SEY YOK** — dosyada
    # yalniz `IrrigationPredictor` sinifi tanimli. Sonuc: uc HER ZAMAN
    # `ImportError` ile cokuyordu, yani AI sulama komutu hicbir zaman
    # calismiyordu (canli dogrulama: ImportError, 500).
    # Dosyanin ustunde zaten modul seviyesinde `predictor` nesnesi var
    # (satir 24) — onu kullanmak dogru ve ek nesne yaratmaz.
    prediction = predictor.predict(features)
    minutes = int(prediction.get("duration_minutes", 0))
    should_irrigate = bool(prediction.get("irrigate", False))

    command_doc = {
        "device_id": device_id,
        "action": "irrigation_start" if should_irrigate else "irrigation_skip",
        "minutes": minutes,
        "features": features,
        "confidence": prediction.get("confidence", 0),
        "reason": prediction.get("reason", ""),
        "created_at": _dt.utcnow(),
        "status": "queued" if should_irrigate else "skipped",
    }
    res = db.irrigation_commands.insert_one(command_doc)
    command_doc["_id"] = str(res.inserted_id)

    # Denetim kaydi (9.46): burada `from app.services.audit import log`
    # yaziyordu; modulde `log` ADLI BIR SEY YOK -> ImportError her zaman
    # firlatiyordu ve `except: pass` sessizce yutuyordu. Sonuc: AI sulama
    # komutlarinin HICBIR denetim kaydi yazilmazdi. Dogru cagri
    # AuditLogger.log(action=..., resource_type=..., resource_id=...).
    try:
        from app.services.audit import AuditLogger

        AuditLogger.log(
            action=f"ai_irrigation_{command_doc['action']}",
            resource_type="irrigation_command",
            resource_id=device_id,
            details={"minutes": minutes, "status": command_doc["status"]},
        )
    except (ImportError, AttributeError, RuntimeError):
        # Denetim kaydi kritik degil: komut zaten `irrigation_commands`
        # koleksiyonuna yazildi. Yine de SESSIZCE yutmayalim.
        logger.exception("AI sulama komutu denetim kaydi yazilamadi")

    return jsonify({"command": command_doc, "should_irrigate": should_irrigate}), 201
