"""
Hava Durumu Geçmişi Servisi
============================
`weather_history` koleksiyonundan geçmiş hava durumu verilerini sunar.

9.33: Bu blueprint **hiçbir yerde kayıtlı değildi** → `/api/weather/history`
ucu Flask 404 döndürüyordu, yani hiç çalışmamıştı. Kayıt edildi.

Aynı zamanda bu modülün `/current` ve `/forecast` uçları **silindi**:
`app/weather/routes.py` aynı yolları (aynı `url_prefix` ile) zaten
veriyordu. Blueprint'i kaydettiğimizde Flask ilk eşleşmeyi çalıştırdığı
için o iki uc sessizce erişilemez hâle gelirdi — yani ikinci bir kopya
olmayı bırakıp **gerçekten benzersiz** olan `/history` ucunu koruyoruz.
`routes.py` ayrıca `by-city` ve sulama-önerisi uçlarını sunar; dış API
çağrısı + circuit breaker kodu da orada yaşamaya devam eder.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

from flask import Blueprint
from flask import jsonify
from flask import request

from app.core.security import user_auth_required
from app.database import db

weather_api_bp = Blueprint("weather_api", __name__, url_prefix="/api/weather")


@weather_api_bp.route("/history", methods=["GET"])
@user_auth_required
def get_weather_history():
    """Geçmiş hava durumu verileri."""
    city = request.args.get("city") or request.args.get("city_key") or "Istanbul"
    # `days` kullanıcı girdisi: geçersiz/negatif değer 400 olmalı (500 değil).
    try:
        days = int(request.args.get("days", 7))
    except (TypeError, ValueError):
        return jsonify({"error": "days sayısal olmalı"}), 400
    if days < 1:
        return jsonify({"error": "days en az 1 olmalı"}), 400
    days = min(days, 30)

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

    history = list(
        db.weather_history.find(
            {
                "$or": [{"city": city}, {"city_key": city}],
                "timestamp": {"$gte": since},
            }
        ).sort("timestamp", -1)
    )

    for h in history:
        if "_id" in h:
            h["_id"] = str(h["_id"])
        if hasattr(h.get("timestamp"), "isoformat"):
            h["timestamp"] = h["timestamp"].isoformat()

    return jsonify({"city": city, "history": history, "count": len(history)}), 200
