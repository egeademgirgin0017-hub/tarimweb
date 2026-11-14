"""Gunluk hava durumu verisi toplama servisi.

Turkiye'deki buyuk iller icin OpenWeatherMap API'den gunluk sicaklik,
nem, basinc, ruzgar hazi ve yagmur olasiligi verilerini ceker.
Veriler MongoDB `weather_history` ve `weather_forecast` koleksiyonlarina
ve JSONL yedek dosyasina yazilir.
AI ve diger sistemler bu verilere erisebilir.
"""

from __future__ import annotations

import json
import os
from datetime import UTC
from datetime import datetime
from pathlib import Path

import requests
from flask import current_app
from pymongo.errors import PyMongoError

from app.database import db_instance
from app.services.weather import get_forecast_by_coords
from app.services.weather import get_weather_by_coords
from app.weather.turkish_cities import get_all_cities

# JSONL yedek dosya yolu
WEATHER_JSONL_PATH = Path("backups") / "weather_daily.jsonl"

# JSONL dosyasi icin maksimum boyut (10 MB). Buyuklukten sonra rotasyon yapilir.
WEATHER_JSONL_MAX_SIZE = 10 * 1024 * 1024


def _rotate_jsonl_if_needed() -> None:
    """JSONL yedek dosyasi buyuklukten fazlaysa eski dosyayi arsivler ve yeni dosya acar."""
    try:
        if not WEATHER_JSONL_PATH.exists():
            return
        size = WEATHER_JSONL_PATH.stat().st_size
        if size < WEATHER_JSONL_MAX_SIZE:
            return

        # Eski dosyayi zaman damgalı olarak yeniden adlandir
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        archive_path = WEATHER_JSONL_PATH.with_suffix(f".{stamp}.jsonl")
        os.replace(WEATHER_JSONL_PATH, archive_path)
        current_app.logger.info(
            "JSONL rotasyonu yapildi: %s -> %s (boyut: %d bytes)",
            WEATHER_JSONL_PATH,
            archive_path,
            size,
        )
    except OSError as exc:
        current_app.logger.warning("JSONL rotasyonu basarisiz: %s", exc)


def collect_weather_for_all_cities(fresh: bool = True) -> dict:
    """Turkiye'deki tum iller icin hava durumunu toplayip kaydeder.

    Args:
        fresh: True ise onbelleghi yok say, API'den yeniden cek.

    Returns:
        Toplama sonuclari (basarili/basarisiz sayilari ve detaylar).
    """
    api_key = current_app.config.get("WEATHER_API_KEY", "")
    if not api_key:
        return {
            "success": False,
            "error": "WEATHER_API_KEY ayarlanmamış",
            "collected": 0,
            "failed": 0,
            "details": [],
        }

    cities = get_all_cities()
    collected = 0
    failed = 0
    details = []
    now = datetime.now(UTC).replace(tzinfo=None)
    date_str = now.strftime("%Y-%m-%d")

    # JSONL dosyasini hazirla ve rotasyon kontrolu yap
    WEATHER_JSONL_PATH.parent.mkdir(parents=True, exist_ok=True)
    _rotate_jsonl_if_needed()

    for city_info in cities:
        city_key = city_info["key"]
        city_name = city_info["name"]
        lat = city_info["lat"]
        lon = city_info["lon"]

        try:
            # OpenWeatherMap'ten guncel hava durumu al
            weather = get_weather_by_coords(lat, lon, fresh=fresh)

            if not weather.get("success"):
                failed += 1
                details.append(
                    {
                        "city": city_name,
                        "key": city_key,
                        "status": "failed",
                        "error": weather.get("error", "Bilinmeyen hata"),
                    }
                )
                continue

            # Veritabani icin belge olustur (current)
            record = {
                "city": city_name,
                "city_key": city_key,
                "lat": lat,
                "lon": lon,
                "temperature": weather["temperature"],
                "feels_like": weather.get("feels_like"),
                "humidity": weather["humidity"],
                "pressure": weather.get("pressure"),
                "wind_speed": weather.get("wind_speed"),
                "description": weather.get("description", ""),
                "icon": weather.get("icon", ""),
                "rain_probability": weather.get("rain_probability", 0),
                "date": date_str,
                "timestamp": now,
                "source": "openweathermap",
                "data_type": "current",
            }

            # MongoDB'ye kaydet (weather_history koleksiyonu)
            db_instance.db.weather_history.update_one(
                {
                    "city_key": city_key,
                    "date": date_str,
                    "data_type": "current",
                },
                {"$set": record},
                upsert=True,
            )

            # 5-gunluk tahmini al ve kaydet (weather_forecast koleksiyonu)
            forecast = get_forecast_by_coords(lat, lon, days=5, fresh=fresh)
            if forecast.get("success"):
                forecast_record = {
                    "city": city_name,
                    "city_key": city_key,
                    "lat": lat,
                    "lon": lon,
                    "date": date_str,
                    "timestamp": now,
                    "source": "openweathermap",
                    "data_type": "forecast",
                    "forecasts": forecast.get("forecasts", []),
                }
                db_instance.db.weather_forecast.update_one(
                    {
                        "city_key": city_key,
                        "date": date_str,
                        "data_type": "forecast",
                    },
                    {"$set": forecast_record},
                    upsert=True,
                )

            # JSONL yedegine ekle (append mode)
            with WEATHER_JSONL_PATH.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

            collected += 1
            details.append(
                {
                    "city": city_name,
                    "key": city_key,
                    "status": "success",
                    "temperature": record["temperature"],
                    "humidity": record["humidity"],
                    "forecast_saved": forecast.get("success", False),
                }
            )

        except (
            requests.RequestException,
            PyMongoError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OSError,
        ) as exc:
            failed += 1
            details.append(
                {
                    "city": city_name,
                    "key": city_key,
                    "status": "error",
                    "error": str(exc),
                }
            )
            current_app.logger.error(
                "Hava verisi toplama hatasi (%s): %s", city_name, exc
            )

    return {
        "success": True,
        "collected": collected,
        "failed": failed,
        "total": len(cities),
        "date": date_str,
        "details": details,
    }


def collect_weather_for_city(city_key: str, fresh: bool = True) -> dict:
    """Belirli bir il icin hava durumunu toplayip kaydeder.

    Args:
        city_key: Il anahtari (orn. "istanbul").
        fresh: True ise onbelleghi yok say.

    Returns:
        Toplama sonucu.
    """
    from app.weather.turkish_cities import get_city_coords

    city_info = get_city_coords(city_key)
    if not city_info:
        return {
            "success": False,
            "error": f"Il bulunamadi: {city_key}",
        }

    lat = city_info["lat"]
    lon = city_info["lon"]
    city_name = city_info["name"]

    weather = get_weather_by_coords(lat, lon, fresh=fresh)

    if not weather.get("success"):
        return {
            "success": False,
            "city": city_name,
            "error": weather.get("error", "Bilinmeyen hata"),
        }

    now = datetime.now(UTC).replace(tzinfo=None)
    date_str = now.strftime("%Y-%m-%d")

    record = {
        "city": city_name,
        "city_key": city_key,
        "lat": lat,
        "lon": lon,
        "temperature": weather["temperature"],
        "feels_like": weather.get("feels_like"),
        "humidity": weather["humidity"],
        "pressure": weather.get("pressure"),
        "wind_speed": weather.get("wind_speed"),
        "description": weather.get("description", ""),
        "icon": weather.get("icon", ""),
        "rain_probability": weather.get("rain_probability", 0),
        "date": date_str,
        "timestamp": now,
        "source": "openweathermap",
    }

    # MongoDB'ye kaydet
    db_instance.db.weather_history.update_one(
        {
            "city_key": city_key,
            "date": date_str,
        },
        {"$set": record},
        upsert=True,
    )

    # JSONL yedegine ekle
    WEATHER_JSONL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with WEATHER_JSONL_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    return {
        "success": True,
        "city": city_name,
        "key": city_key,
        "temperature": record["temperature"],
        "humidity": record["humidity"],
        "date": date_str,
        "record": record,
    }


def get_weather_history_from_db(
    city_key: str | None = None,
    city_name: str | None = None,
    days: int = 7,
) -> list[dict]:
    """Veritabanindan gecmis hava verilerini dondur.

    Args:
        city_key: Il anahtari (opsiyonel).
        city_name: Il ismi (opsiyonel).
        days: Kac gun geriye donulecegi.

    Returns:
        Hava durumu kayitlari listesi.
    """
    from datetime import timedelta

    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)

    query: dict = {"timestamp": {"$gte": since}}
    if city_key:
        query["city_key"] = city_key
    elif city_name:
        query["city"] = city_name

    cursor = db_instance.db.weather_history.find(query).sort("timestamp", -1)
    results = []
    for doc in cursor:
        doc["_id"] = str(doc["_id"])
        if "timestamp" in doc and hasattr(doc["timestamp"], "isoformat"):
            doc["timestamp"] = doc["timestamp"].isoformat()
        results.append(doc)

    return results


def export_weather_to_jsonl(
    output_path: str | Path | None = None,
    days: int = 30,
) -> str:
    """Hava verilerini JSONL dosyasina aktar.

    Args:
        output_path: Cikis dosya yolu (None ise varsayilan yedek dosya).
        days: Kac gunluk veri aktarilacak.

    Returns:
        Yazilan dosya yolu.
    """
    if output_path is None:
        output_path = WEATHER_JSONL_PATH

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    records = get_weather_history_from_db(days=days)

    with output_path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    return str(output_path)
