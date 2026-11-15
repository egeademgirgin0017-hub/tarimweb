#!/usr/bin/env python3
"""Günlük Sabah Özet Raporu Servisi.

Her sabah belirli bir saatte (varsayilan 08:00) tumiftaki
sensOr verilerini, sulama onerisini, hastaligi riskini ve hava
durumunu toplayarak bir ozet rapor olusturur ve kullaniciya
eposta/SMS/push olarak gonderir.
"""

from __future__ import annotations

import logging
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Any

from flask import current_app

from app.database import db
from app.notifications.service import notify_user
from app.services.ml_predictor import DiseaseDetector
from app.services.ml_service import IrrigationOptimizer
from app.weather.services import get_weather

logger = logging.getLogger(__name__)


def get_weather_summary(city: str, country: str = "TR") -> dict[str, Any]:
    """Sehir bazli kisa hava ozeti (gunluk rapor icin).

    ``app.services.weather`` modulunde sehir bazli bir ozet saglayici
    bulunmadigindan gercek kaynak ``app.weather.services.get_weather``
    uzerinden okunur; saglayici yoksa notr degerler doner.
    """
    api_key = current_app.config.get("WEATHER_API_KEY", "")
    data = get_weather(city, api_key) if city and api_key else {"success": False}
    if not data.get("success"):
        return {"temperature": None, "condition": "Bilgi yok", "rain_probability": 0}
    return {
        "temperature": data.get("temperature"),
        "condition": data.get("description", "Bilgi yok"),
        "rain_probability": 0,
    }


def get_field_devices(field_id: str) -> list[dict]:
    """Bir tarla icin bagli cihazlari dondur."""
    devices = list(db.devices.find({"field_id": field_id}))
    for d in devices:
        d["_id"] = str(d["_id"])
    return devices


def get_latest_sensor_readings(device_ids: list[str], hours: int = 24) -> list[dict]:
    """Son N saatin sensOr okumalarini dondur."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    pipeline = [
        {
            "$match": {
                "metadata.device_id": {"$in": device_ids},
                "timestamp": {"$gte": since},
            }
        },
        {
            "$group": {
                "_id": "$metadata.device_id",
                "avg_temperature": {"$avg": "$temperature"},
                "avg_humidity": {"$avg": "$humidity"},
                "avg_soil_moisture": {"$avg": "$soil_moisture"},
                "avg_ph": {"$avg": "$ph"},
                "count": {"$sum": 1},
                "last_reading": {"$max": "$timestamp"},
            }
        },
    ]
    return list(db.sensor_readings.aggregate(pipeline))


def get_user_fields(user_id: str) -> list[dict]:
    """Kullaniciya bagli tarllari dondur."""
    fields = list(db.fields.find({"owner_id": user_id}))
    for f in fields:
        f["_id"] = str(f["_id"])
    return fields


def build_field_summary(field: dict, device_ids: list[str]) -> dict[str, Any]:
    """Tek bir tarla icin ozet bilgi hazirla."""
    field_id = field.get("field_id", field.get("_id", "bilinmiyor"))
    field_name = field.get("name", field_id)
    crop_type = field.get("crop_type", "bilinmiyor")

    readings = get_latest_sensor_readings(device_ids, hours=24)

    # Ortalama degerleri hesapla
    if readings:
        agg = readings[0]
        avg_temp = round(agg.get("avg_temperature") or 0, 1)
        avg_humidity = round(agg.get("avg_humidity") or 0, 1)
        avg_moisture = round(agg.get("avg_soil_moisture") or 0, 1)
        avg_ph = round(agg.get("avg_ph") or 0, 1)
        reading_count = agg.get("count", 0)
    else:
        avg_temp = avg_humidity = avg_moisture = avg_ph = 0
        reading_count = 0

    # Sulama onerisi
    irrigation = IrrigationOptimizer.get_irrigation_advice(field_id, crop_type)

    # Hastaligi riski
    disease = DiseaseDetector.check_disease_risk(field_id)

    # Hava durumu
    try:
        weather = get_weather_summary(field.get("city", ""), field.get("country", "TR"))
    except (ConnectionError, TimeoutError):
        weather = {"temperature": None, "condition": "Bilgi yok", "rain_probability": 0}

    return {
        "field_id": field_id,
        "field_name": field_name,
        "crop_type": crop_type,
        "sensor_readings": {
            "temperature": avg_temp,
            "humidity": avg_humidity,
            "soil_moisture": avg_moisture,
            "ph": avg_ph,
            "reading_count": reading_count,
        },
        "irrigation": irrigation,
        "disease_risk": disease,
        "weather": weather,
    }


def generate_daily_summary(user_id: str) -> dict[str, Any]:
    """Kullanici icin gunluk ozet rapor olustur.

    Args:
        user_id: Kullanici ID

    Returns:
        Rapor icerigi dict'i
    """
    fields = get_user_fields(user_id)
    field_summaries = []

    for field in fields:
        devices = get_field_devices(field.get("field_id", field.get("_id", "")))
        device_ids = [d.get("device_id", "") for d in devices if d.get("device_id")]
        summary = build_field_summary(field, device_ids)
        field_summaries.append(summary)

    # Genel durum skoru
    total_risk = sum(
        fs.get("disease_risk", {}).get("risk_score", 0) for fs in field_summaries
    )
    avg_risk = round(total_risk / max(len(field_summaries), 1), 1)

    irrigation_needed = sum(
        1
        for fs in field_summaries
        if fs.get("irrigation", {}).get("action") == "sulama_gerekli"
    )

    report = {
        "user_id": user_id,
        "date": datetime.now(UTC).replace(tzinfo=None).strftime("%Y-%m-%d"),
        "generated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        "total_fields": len(field_summaries),
        "fields_need_irrigation": irrigation_needed,
        "avg_disease_risk": avg_risk,
        "overall_status": (
            "dikkat"
            if avg_risk > 60 or irrigation_needed > 0
            else ("uyari" if avg_risk > 30 else "normal")
        ),
        "fields": field_summaries,
    }

    return report


def send_daily_summary_email(
    user_id: str, report: dict[str, Any], locale: str = "tr"
) -> dict[str, Any]:
    """Raporu kullaniciya eposta olarak gonderir.

    Args:
        user_id: Kullanici ID
        report: Rapor dict'i
        locale: Dil kodu

    Returns:
        Bildirim sonucu
    """
    prefs = db.notification_preferences.find_one({"user_id": user_id})
    user_email = prefs.get("email") if prefs else None
    user_phone = prefs.get("phone") if prefs else None

    context = {
        "email": user_email,
        "phone": user_phone,
        "user_name": report.get("user_name", "Degerli Kulanci"),
        "date": report.get("date", ""),
        "total_fields": report.get("total_fields", 0),
        "fields_need_irrigation": report.get("fields_need_irrigation", 0),
        "avg_disease_risk": report.get("avg_disease_risk", 0),
        "overall_status": report.get("overall_status", "normal"),
        "fields": report.get("fields", []),
        "locale": locale,
    }

    channels = ["email"]
    if user_phone:
        channels.append("sms")

    return notify_user(
        user_id=user_id,
        template_name="daily_summary",
        context=context,
        channels=channels,
        locale=locale,
    )


def run_daily_summary_job() -> dict[str, Any]:
    """Tum kullanicilar icin gunluk ozet raporu calistirir.

    Cron / scheduler tarafindan gunluk cagrilar.

    Returns:
        Toplam istatistikler
    """
    users = list(db.users.find({}))
    results = []
    success_count = 0
    fail_count = 0

    for user in users:
        user_id = str(user.get("_id", user.get("user_id", "")))
        try:
            report = generate_daily_summary(user_id)
            result = send_daily_summary_email(user_id, report)
            results.append({"user_id": user_id, "success": True, "result": result})
            success_count += 1
        except (ConnectionError, TimeoutError) as exc:  # pragma: no cover - koruma kati
            logger.error("Gunluk ozet raporu hatasi (%s): %s", user_id, exc)
            results.append({"user_id": user_id, "success": False, "error": str(exc)})
            fail_count += 1

    return {
        "date": datetime.now(UTC).replace(tzinfo=None).strftime("%Y-%m-%d"),
        "total_users": len(users),
        "success_count": success_count,
        "fail_count": fail_count,
        "results": results,
    }
