"""AnalyticsIntelligence: null/None güvenli sayısal çıktı.

Regresyonlar:
1) Mongo $avg/$last, kayitlarda deger yoksa None döner. round(None) TypeError
   -> HTTP 500. get_yield_prediction / get_sensor_trends bu durumda patlardi.
2) crops kaydinin `hectares` alani 0/None ise estimated_total None*... -> TypeError.
3) Tarlanin `total_hectares` alani 0/None ise litere bölmesi ZeroDivisionError
   -> HTTP 500 (get_resource_efficiency).

Not: app/analytics/intelligence.py bu dosyadan once test kapsami disindaydi.
"""

from datetime import UTC
from datetime import datetime
from datetime import timedelta

import pytest
from bson import ObjectId

from app.analytics.intelligence import AnalyticsIntelligence
from app.analytics.intelligence import _round_or_zero

NOW = datetime.now(UTC).replace(tzinfo=None)


@pytest.fixture
def farm(app, mongodb):
    """total_hectares'i 5 olan, gercek ObjectId'li bir tarla."""
    oid = ObjectId()
    mongodb.farms.insert_one({"_id": oid, "user_id": "u1", "total_hectares": 5})
    yield str(oid)
    mongodb.farms.delete_many({"_id": oid})


# ===== _round_or_zero birimi =====


@pytest.mark.parametrize(
    "value,digits,expected",
    [
        (None, 2, 0),
        (None, 1, 0),
        (3.14159, 2, 3.14),
        (3.14159, 1, 3.1),
        (2.5, 0, 2),
        (0, 2, 0),
        ("metin", 2, 0),
        ([1, 2], 2, 0),
    ],
)
def test_round_or_zero_nulla_duser(value, digits, expected):
    assert _round_or_zero(value, digits) == expected


# ===== get_yield_prediction =====


def test_yield_prediction_avg_yield_null_ise_sifir_doner(app, mongodb, farm):
    """$avg None dondugunde predicted_yield 0 olmali, 500 degil."""
    mongodb.crops.insert_one(
        {
            "farm_id": farm,
            "crop_type": "bugday",
            "status": "harvested",
            # yield_per_hectare YOK -> $avg None
        }
    )
    mongodb.crops.insert_one(
        {"farm_id": farm, "crop_type": "bugday", "status": "growing", "hectares": 3}
    )

    result = AnalyticsIntelligence.get_yield_prediction(farm)

    assert len(result["predictions"]) == 1
    pred = result["predictions"][0]
    assert pred["predicted_yield_per_hectare"] == 0
    assert pred["estimated_total"] == 0
    assert pred["crop_type"] == "bugday"


def test_yield_prediction_hectares_null_ise_patlamaz(app, mongodb, farm):
    """Gecerli avg_yield + hectares=None -> carpim None olurdu, 0'a dusmeli."""
    mongodb.crops.insert_one(
        {
            "farm_id": farm,
            "crop_type": "misir",
            "status": "harvested",
            "yield_per_hectare": 4.0,
        }
    )
    mongodb.crops.insert_one(
        {"farm_id": farm, "crop_type": "misir", "status": "planted", "hectares": None}
    )

    pred = AnalyticsIntelligence.get_yield_prediction(farm)["predictions"][0]

    assert pred["predicted_yield_per_hectare"] == 4.0
    assert pred["estimated_total"] == 0


def test_yield_prediction_gecerli_veri(app, mongodb, farm):
    """Normal yol: avg * hectares dogru hesaplanmali."""
    for _ in range(2):
        mongodb.crops.insert_one(
            {
                "farm_id": farm,
                "crop_type": "buyday",
                "status": "harvested",
                "yield_per_hectare": 5.0,
            }
        )
    mongodb.crops.insert_one(
        {"farm_id": farm, "crop_type": "buyday", "status": "growing", "hectares": 4}
    )

    pred = AnalyticsIntelligence.get_yield_prediction(farm)["predictions"][0]

    assert pred["predicted_yield_per_hectare"] == 5.0
    assert pred["estimated_total"] == 20.0
    assert pred["hectares"] == 4
    # guven 0.9 ile sinirli
    assert pred["confidence"] == 0.2


def test_yield_prediction_tarihsel_veri_yoksa_bos_liste(app, mongodb, farm):
    """Gecmis yoksa tahmin de uretilmemeli (uydurma veri)."""
    mongodb.crops.insert_one(
        {"farm_id": farm, "crop_type": "nohut", "status": "growing", "hectares": 1}
    )

    result = AnalyticsIntelligence.get_yield_prediction(farm)

    assert result["predictions"] == []
    assert result["farm_id"] == farm


# ===== get_resource_efficiency =====


def test_efficiency_total_hectares_sifir_bolme_hatasi_yok(app, mongodb):
    """total_hectares=0 -> ZeroDivisionError (500) olmamali, 0 donmeli."""
    oid = ObjectId()
    mongodb.farms.insert_one({"_id": oid, "user_id": "u1", "total_hectares": 0})
    try:
        mongodb.irrigation_logs.insert_one(
            {
                "farm_id": str(oid),
                "timestamp": NOW,
                "water_used_liters": 100,
            }
        )

        result = AnalyticsIntelligence.get_resource_efficiency(str(oid))

        assert result["water"]["total_liters"] == 100
        assert result["water"]["liters_per_hectare"] == 0
    finally:
        mongodb.farms.delete_many({"_id": oid})
        mongodb.irrigation_logs.delete_many({"farm_id": str(oid)})


def test_efficiency_total_hectares_null_bolme_hatasi_yok(app, mongodb):
    """total_hectares=None da 0'a bolme yapmamali."""
    oid = ObjectId()
    mongodb.farms.insert_one({"_id": oid, "user_id": "u1", "total_hectares": None})
    try:
        mongodb.irrigation_logs.insert_one(
            {"farm_id": str(oid), "timestamp": NOW, "water_used_liters": 40}
        )

        result = AnalyticsIntelligence.get_resource_efficiency(str(oid))

        assert result["water"]["liters_per_hectare"] == 0
    finally:
        mongodb.farms.delete_many({"_id": oid})
        mongodb.irrigation_logs.delete_many({"farm_id": str(oid)})


def test_efficiency_avg_null_ise_sifir(app, mongodb, farm):
    """Su kaydi var ama water_used_liters yoksa $avg None -> 0."""
    mongodb.irrigation_logs.insert_one({"farm_id": farm, "timestamp": NOW})

    try:
        result = AnalyticsIntelligence.get_resource_efficiency(farm)

        assert result["water"]["avg_per_session_liters"] == 0
        assert result["water"]["liters_per_hectare"] == 0
    finally:
        mongodb.irrigation_logs.delete_many({"farm_id": farm})


def test_efficiency_tarla_bulunamazsa_bolme_hatasi_yok(app, mongodb):
    """Olmayan tarla id'si: farm None -> onceki kod AttributeError verirdi."""
    result = AnalyticsIntelligence.get_resource_efficiency(str(ObjectId()))

    assert result["water"]["total_liters"] == 0
    assert result["water"]["liters_per_hectare"] == 0
    assert result["period_days"] == 30


def test_efficiency_normal_hesaplama(app, mongodb, farm):
    """5 ha, 200 litre/sulama -> ha basina 40 litre."""
    mongodb.irrigation_logs.insert_many(
        [
            {"farm_id": farm, "timestamp": NOW, "water_used_liters": 200},
            {
                "farm_id": farm,
                "timestamp": NOW - timedelta(hours=1),
                "water_used_liters": 200,
            },
        ]
    )
    try:
        result = AnalyticsIntelligence.get_resource_efficiency(farm)

        assert result["water"]["total_liters"] == 400
        assert result["water"]["irrigation_sessions"] == 2
        assert result["water"]["avg_per_session_liters"] == 200.0
        assert result["water"]["liters_per_hectare"] == 80.0
        # Ucun dondurdugu govde de ayni pencereyi bildirmeli.
        assert result["farm_id"] == farm
    finally:
        mongodb.irrigation_logs.delete_many({"farm_id": farm})


# ===== get_sensor_trends =====


def test_sensor_trends_deger_null_sifir_doner(app, mongodb, farm):
    """value alani olmayan okumalar $avg/$min/$max/$last -> None."""
    mongodb.sensor_readings.insert_one(
        {"farm_id": farm, "timestamp": NOW, "sensor_type": "temperature"}
    )
    try:
        trends = AnalyticsIntelligence.get_sensor_trends(farm)["trends"]

        assert trends["temperature"]["average"] == 0
        assert trends["temperature"]["minimum"] == 0
        assert trends["temperature"]["maximum"] == 0
        assert trends["temperature"]["latest"] == 0
        assert trends["temperature"]["readings"] == 1
    finally:
        mongodb.sensor_readings.delete_many({"farm_id": farm})


def test_sensor_trends_normal_hesaplama(app, mongodb, farm):
    """dogru min/max/avg ve okuma sayisi."""
    mongodb.sensor_readings.insert_many(
        [
            {
                "farm_id": farm,
                "timestamp": NOW,
                "sensor_type": "humidity",
                "value": 40,
            },
            {
                "farm_id": farm,
                "timestamp": NOW - timedelta(hours=1),
                "sensor_type": "humidity",
                "value": 60,
            },
        ]
    )
    try:
        trend = AnalyticsIntelligence.get_sensor_trends(farm)["trends"]["humidity"]

        assert trend["average"] == 50.0
        assert trend["minimum"] == 40
        assert trend["maximum"] == 60
        assert trend["readings"] == 2
    finally:
        mongodb.sensor_readings.delete_many({"farm_id": farm})


def test_sensor_trends_eski_okumalar_hariç(app, mongodb, farm):
    """cutoff eskiyse liste bos olmali (zaman filtresi)."""
    mongodb.sensor_readings.insert_one(
        {
            "farm_id": farm,
            "timestamp": NOW - timedelta(hours=100),
            "sensor_type": "light",
            "value": 5,
        }
    )
    try:
        result = AnalyticsIntelligence.get_sensor_trends(farm, hours=24)

        assert result["trends"] == {}
        assert result["period_hours"] == 24
    finally:
        mongodb.sensor_readings.delete_many({"farm_id": farm})
