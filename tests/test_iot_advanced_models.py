"""app/iot/advanced_models.py sozlesme testleri.

Bu modul 297 satirlik tasarim semasi (pydantic model + enum) ve hicbir
yerde import edilmiyor. Buradaki testler onu "olu kod" olmaktan cikarip
API sozlesmesi olarak sabitler:

1. Enum uyeleri: deger listesi degistirilemez (istemci/UI bunlara gore dallanir).
2. Zorunlu/opsiyonel alan bolunumu: bir alanin zorunlulugu degisirse
   bekleyen istemcinin payload'i sessizce reddedilir.
3. Serilestirme round-trip: model -> JSON -> model kayip olmadan doner.
4. `extra` davranisi: olculem gore "ignore" (bilinmeyen alan sessizce yutulur).

Not: modulde model_config / validator YOK; testler de bunu varsaymiyor.
"""

import datetime as dt
import enum
import json
import typing

import pytest
from pydantic import BaseModel
from pydantic import ValidationError

from app.iot import advanced_models as m

NOW = dt.datetime(2026, 9, 25, 12, 0, 0)

_NO_PROBE = object()


def _probe_for(ann, default=None):
    """Verilen annotation'a uygun, dogrulanabilir bir deger uretir.

    Donen deger modele yazilip geri okundugunda ayni kalmali (degilse veri
    kaybi olur). Kapsanamayan tipler icin ``_NO_PROBE`` doner.
    """
    if ann is bool:
        return not bool(default)
    if ann is int:
        return 987654
    if ann is float:
        return 12.5
    if ann is str:
        return "gonderilen-deger"
    if ann is bytes:
        return b"\x01\x02\x03"
    if ann is dt.datetime:
        return NOW + dt.timedelta(hours=1)
    if ann is typing.Any:
        return "herhangi-bir-deger"
    if isinstance(ann, type) and issubclass(ann, enum.Enum):
        return list(ann)[0]

    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    if origin in (list, set, tuple, frozenset):
        arg = args[0] if args else str
        inner = _probe_for(arg)
        if inner is _NO_PROBE:
            return _NO_PROBE
        return [inner]
    if origin is dict:
        key = _probe_for(args[0]) if args else "k"
        val = _probe_for(args[1]) if len(args) > 1 else "v"
        if key is _NO_PROBE or val is _NO_PROBE:
            return _NO_PROBE
        return {key: val}
    # Optional[X] = Union[X, None]
    if origin is typing.Union and type(None) in args:
        inner_args = [a for a in args if a is not type(None)]
        if len(inner_args) == 1:
            return _probe_for(inner_args[0], default)
    return _NO_PROBE


# ---------------------------------------------------------------------------
# Enum sozlesmesi (uretim kodundan olculdu)
# ---------------------------------------------------------------------------
ENUM_EXPECTED = {
    "AnomalyType": [
        "outlier",
        "trend",
        "seasonality_break",
        "spike",
        "drift",
        "pattern_change",
    ],
    "DataCompression": ["none", "gzip", "zstd", "lz4", "huffman"],
    "DetectionModel": ["isolation_forest", "autoencoder", "lstm", "arima", "prophet"],
    "EncryptionAlgorithm": ["aes_256_gcm", "chacha20_poly1305", "rsa_hybrid", "ecc"],
    "NetworkTopology": ["star", "mesh", "hybrid", "tree"],
    "ProtocolType": [
        "mqtt",
        "coap",
        "lorawan",
        "nb_iot",
        "thread",
        "zigbee",
        "wifi_mesh",
        "satellite",
    ],
}

# ---------------------------------------------------------------------------
# Zorunlu alanlarla gecerli payload (uretim semasindan olculdu)
# ---------------------------------------------------------------------------
PAYLOADS = {
    "AggregatedSensorData": {
        "device_id": "dev-1",
        "sensor_type": "soil_moisture",
        "period": "24h",
        "timestamp": NOW,
        "min_value": 10.0,
        "max_value": 30.0,
        "avg_value": 20.0,
        "median_value": 19.5,
        "stddev": 3.25,
        "sample_count": 1440,
    },
    "AnomalyAlert": {
        "device_id": "dev-1",
        "farm_id": "farm-1",
        "anomaly_type": m.AnomalyType.SPIKE,
        "severity": "high",
        "confidence": 0.92,
        "detected_at": NOW,
        "affected_period_start": NOW - dt.timedelta(hours=1),
        "affected_period_end": NOW,
        "description": "Nem degeri aniden yukseldi",
    },
    "ComponentHealthStatus": {
        "component_id": "pump-1",
        "component_type": "water_pump",
        "health_score": 72.5,
        "estimated_remaining_life_hours": 8760,
        "failure_probability_percent": 12.0,
        "last_maintenance": NOW - dt.timedelta(days=90),
        "next_maintenance_recommended": NOW + dt.timedelta(days=30),
    },
    "CompressionStats": {
        "device_id": "dev-1",
        "period": "7d",
        "timestamp": NOW,
        "original_bytes": 100000,
        "compressed_bytes": 25000,
        "compression_ratio": 0.25,
        "compression_algo": m.DataCompression.GZIP,
        "time_saved_percent": 75.0,
    },
    "DashboardWidget": {
        "widget_id": "w-1",
        "widget_type": "line_chart",
        "title": "Nem Grafigi",
        "device_ids": ["dev-1", "dev-2"],
        "sensor_types": ["soil_moisture"],
        "time_range": "24h",
        "refresh_interval_seconds": 60,
        "parameters": {"y_axis": "percent"},
    },
    "EdgeAnalyticsResult": {
        "device_id": "dev-1",
        "task_id": "task-1",
        "timestamp": NOW,
        "processing_time_ms": 35,
        "memory_used_mb": 48,
        "result": {"anomalies": 2},
        "status": "success",
    },
    "EdgeComputeTask": {
        "device_id": "dev-1",
        "task_type": "anomaly_scan",
        "code": "def run(d): return d",
        "parameters": {"window": 60},
        "resource_limit": {"cpu_percent": 20},
        "created_at": NOW,
    },
    "EncryptedPayload": {
        "device_id": "dev-1",
        "encryption_algo": m.EncryptionAlgorithm.AES_256_GCM,
        "encrypted_data": "Y2lwaGVy",
        "iv": "aXYtaXYtaXYtaXY=",
        "auth_tag": "dGFn",
        "signature": "c2ln",
        "key_id": "key-7",
        "created_at": NOW,
    },
    "GatewayNode": {
        "gateway_id": "gw-1",
        "name": "Merkez Gateway",
        "location": {"lat": 39.92, "lon": 32.85},
        "protocols_supported": [m.ProtocolType.MQTT, m.ProtocolType.LORA_LORAWAN],
        "network_topology": m.NetworkTopology.STAR,
        "max_devices": 100,
        "current_device_count": 42,
        "data_throughput_mbps": 12,
        "uptime_percent": 99.95,
        "last_health_check": NOW,
        "connected_to_cloud": True,
        "storage_capacity_gb": 64,
        "storage_used_gb": 21,
    },
    "GatewayRedundancy": {
        "primary_gateway_id": "gw-1",
        "secondary_gateway_id": "gw-2",
        "failover_strategy": "active_passive",
        "failover_count": 3,
        "sync_status": "in_sync",
    },
    "KeyManagement": {
        "key_id": "key-7",
        "algorithm": m.EncryptionAlgorithm.AES_256_GCM,
        "key_version": 2,
        "created_at": NOW,
        "is_active": True,
    },
    "MeshNode": {
        "node_id": "node-1",
        "device_id": "dev-1",
        "signal_strength": -67,
        "last_seen": NOW,
        "battery_level": 88,
    },
    "MeshRoute": {
        "source_id": "node-1",
        "destination_id": "node-9",
        "path": ["node-1", "node-4", "node-9"],
        "hop_count": 2,
        "signal_quality": 0.81,
        "latency_ms": 120,
        "throughput_bps": 2048,
        "created_at": NOW,
        "expires_at": NOW + dt.timedelta(minutes=5),
    },
    "MeshTopologySnapshot": {
        "timestamp": NOW,
        "total_nodes": 30,
        "gateway_count": 2,
        "relay_count": 5,
        "network_diameter": 4,
        "average_latency_ms": 95.0,
        "packet_loss_percent": 0.4,
        "mesh_health_score": 88.0,
    },
    "PerformanceBenchmark": {
        "timestamp": NOW,
        "protocol": m.ProtocolType.COAP,
        "message_size_bytes": 256,
        "latency_p50_ms": 42.0,
        "latency_p95_ms": 88.0,
        "latency_p99_ms": 140.0,
        "throughput_messages_per_sec": 950,
        "cpu_usage_percent": 17.5,
        "memory_usage_mb": 64,
        "compression_ratio": 0.5,
    },
    "PredictiveAlert": {
        "device_id": "dev-1",
        "component_id": "pump-1",
        "prediction_type": "bearing_failure",
        "estimated_failure_days": 21,
        "probability_percent": 78.0,
        "created_at": NOW,
        "priority": "high",
        "recommended_action": "Rulman degistir",
    },
    "ReportGenerationJob": {
        "report_type": "seasonal",
        "farm_id": "farm-1",
        "period_start": NOW - dt.timedelta(days=30),
        "period_end": NOW,
        "include_sections": ["yield", "irrigation"],
        "format": "pdf",
        "status": "pending",
        "created_at": NOW,
    },
    "SensorMetrics": {
        "sensor_type": "soil_moisture",
        "value": 42.5,
        "unit": "percent",
        "timestamp": NOW,
        "accuracy": 98.2,
        "confidence": 0.9,
        "signal_to_noise_ratio": 18.0,
        "calibration_age_days": 45,
    },
    "SystemMetrics": {
        "timestamp": NOW,
        "total_devices_online": 18,
        "total_devices_offline": 1,
        "total_data_points_per_minute": 1200,
        "average_latency_ms": 75.0,
        "packet_loss_percent": 0.2,
        "storage_utilization_percent": 33.0,
        "network_bandwidth_mbps": 8.5,
        "active_alerts_count": 2,
        "ml_model_inference_time_ms": 12.5,
    },
    "TimeSeriesDataPoint": {
        "device_id": "dev-1",
        "farm_id": "farm-1",
        "sensor_type": "soil_moisture",
        "timestamp": NOW,
        "value": 42.5,
    },
}

MODEL_NAMES = sorted(PAYLOADS)
ENUM_NAMES = sorted(ENUM_EXPECTED)


# ---------------------------------------------------------------------------
# 1) Enum sozlesmesi
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("enum_name", ENUM_NAMES)
def test_enum_members_exact(enum_name):
    """Enum degerleri degismis istemci/UI kodlari sessizce yanlis dala girer."""
    enum_cls = getattr(m, enum_name)
    assert issubclass(enum_cls, __import__("enum").Enum)
    assert [e.value for e in enum_cls] == ENUM_EXPECTED[enum_name]


@pytest.mark.parametrize("enum_name", ENUM_NAMES)
def test_enum_is_str_subclass(enum_name):
    """JSON serilestirmede enum degerleri duz metin olarak cikmali."""
    enum_cls = getattr(m, enum_name)
    member = next(iter(enum_cls))
    assert isinstance(member.value, str)
    assert str(member.value) == member.value


# ---------------------------------------------------------------------------
# 2) Model sozlesmesi
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_model_is_pydantic_and_payload_valid(model_name):
    """Her model gercek pydantic modeli ve belgelenen payload'i kabul eder."""
    model_cls = getattr(m, model_name)
    assert issubclass(model_cls, BaseModel)
    instance = model_cls(**PAYLOADS[model_name])
    assert instance is not None


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_required_fields_match_contract(model_name):
    """Zorunlu alan listesi degismisse belgelenen payload sessizce kirilir."""
    model_cls = getattr(m, model_name)
    required = {k for k, f in model_cls.model_fields.items() if f.is_required()}
    assert required == set(PAYLOADS[model_name])


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_missing_one_required_field_raises(model_name):
    """Her zorunlu alan gercekten zorunlu olmali (bos degerle gecmemeli)."""
    model_cls = getattr(m, model_name)
    required = sorted(k for k, f in model_cls.model_fields.items() if f.is_required())
    assert required, f"{model_name} hic zorunlu alan icermiyor"
    dropped = required[0]
    payload = dict(PAYLOADS[model_name])
    payload.pop(dropped)
    with pytest.raises(ValidationError):
        model_cls(**payload)


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_wrong_type_is_rejected(model_name):
    """Yanlis tip sessizce kabul edilmemeli; hata mesaji gelmeli."""
    model_cls = getattr(m, model_name)
    payload = dict(PAYLOADS[model_name])
    key = next(iter(payload))
    payload[key] = object()
    with pytest.raises(ValidationError):
        model_cls(**payload)


# ---------------------------------------------------------------------------
# 3) Serilestirme round-trip
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_json_round_trip_preserves_data(model_name):
    """Model -> JSON -> model gidis-donusu veri kaybettirmemeli."""
    model_cls = getattr(m, model_name)
    original = model_cls(**PAYLOADS[model_name])
    payload = json.loads(original.model_dump_json())
    restored = model_cls(**payload)
    assert restored == original


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_model_dump_json_is_serializable(model_name):
    """model_dump_json ciktiyi her zaman uretmeli (kimse sahipsiz nesne gormemeli)."""
    model_cls = getattr(m, model_name)
    text = getattr(m, model_name)(**PAYLOADS[model_name]).model_dump_json()
    assert isinstance(text, str)
    assert (
        json.loads(text)["timestamp"] if "timestamp" in model_cls.model_fields else True
    )


# ---------------------------------------------------------------------------
# 4) extra / opsiyonel alan davranisi
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_extra_field_is_ignored(model_name):
    """Olculem: extra='ignore'. Yeni istemci alani sessizce yutulmali, hata vermemeli."""
    model_cls = getattr(m, model_name)
    payload = dict(PAYLOADS[model_name])
    payload["bilinmeyen_gelecek_alan"] = 42
    instance = model_cls(**payload)
    assert not hasattr(instance, "bilinmeyen_gelecek_alan")


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_optional_fields_keep_declared_default(model_name):
    """Opsiyonel alanlar, modelde ilan edilen varsayilani vermeli.

    Olculem gercek davranis: bazi opsiyonel alanlar ``None`` degil, kendi
    varsayilan degerini tasir (``maintenance_history=[]``,
    ``hop_count=0``, ``compression_algo=DataCompression.NONE``) ve bir kismi
    ``default_factory`` ile uretilir (UUID). Opsiyonel bir alanin zorunluya
    cevrilmesi, istemcinin alani gondermeden islem yapmasini kirar.
    """
    model_cls = getattr(m, model_name)
    instance = model_cls(**PAYLOADS[model_name])
    for name, field in model_cls.model_fields.items():
        if field.is_required():
            continue
        actual = getattr(instance, name)
        if field.default_factory is not None:
            # default_factory (UUID4) her cagrida YENI deger uretir; bu yuzden
            # uretilen degeri degil, URETILDIGINI ve dogru tipi dogruluyoruz.
            assert actual is not None, f"{model_name}.{name} default_factory None dondu"
            assert (
                type(actual) is field.annotation
            ), f"{model_name}.{name} yanlis tip: {type(actual).__name__}"
        else:
            assert actual == field.get_default(
                call_default_factory=True
            ), f"{model_name}.{name} ilan edilen varsayilani vermedi: {actual!r}"


@pytest.mark.parametrize("model_name", MODEL_NAMES)
def test_optional_fields_accept_explicit_values(model_name):
    """Opsiyonel alanlar verildiginde saklanmali (yoksa veri kaybi olur).

    Opsiyonel alani hic bulunmayan model icin bu test bos gecmez: ayni
    sozlesmenin "kapali sema" yuzu dogrulanir — her alan zorunludur, yani
    eksik alanla kurulum reddedilir. Boylece opsiyonel alan eklenmeye
    baslayan model bu testte aninda yakalanir.
    """
    model_cls = getattr(m, model_name)
    optional = [k for k, f in model_cls.model_fields.items() if not f.is_required()]
    if not optional:
        # Kapali sema: hicbir alan opsiyonel degil. Bu durumda sozlesmenin
        # diger yuzunu dogrulariz — bir alan gercekten zorunlu, yani payload'dan
        # cikarilinca kurulum reddedilir. Boylece test bos gecmez; opsiyonel
        # alan eklenirse dallanma degistirir ve test yine ise yarar.
        payload = dict(PAYLOADS[model_name])
        required_in_payload = [k for k in payload if k in model_cls.model_fields]
        assert (
            required_in_payload
        ), f"{model_name} payload'i hicbir tanimli alana denk gelmiyor"
        for name in required_in_payload:
            broken = {k: v for k, v in payload.items() if k != name}
            with pytest.raises(ValidationError):
                model_cls(**broken)
        return
    # Ilk opsiyonel alan List/Dict/enum/datetime/bytes olabilir; her turu
    # annotation'a gore deger uretiyoruz (varsayilan "gonderilen-deger" yazmak
    # List[Dict] gibi alanlarda dogrulanamaz).
    checked = 0
    for name in optional:
        field = model_cls.model_fields[name]
        probe = _probe_for(
            field.annotation, field.get_default(call_default_factory=False)
        )
        if probe is _NO_PROBE:
            continue
        payload = dict(PAYLOADS[model_name])
        payload[name] = probe
        instance = model_cls(**payload)
        assert getattr(instance, name) == probe, f"{model_name}.{name} degeri kaybetti"
        checked += 1
    assert checked, f"{model_name} icin uygun probe bulunamadi"


# ---------------------------------------------------------------------------
# 5) Ortak alan (schema) tutarliligi
# ---------------------------------------------------------------------------
def test_all_declared_models_have_payloads():
    """Moduldeki her yerel model teste kapsanmis olmali (kapsam acigi yok)."""
    declared = {
        name
        for name in dir(m)
        if isinstance(getattr(m, name), type)
        and issubclass(getattr(m, name), BaseModel)
        and getattr(m, name).__module__ == m.__name__
    }
    assert declared == set(PAYLOADS), f"Kapsam disi: {sorted(declared - set(PAYLOADS))}"


def test_all_declared_enums_have_expectations():
    """Moduldeki her enum teste kapsanmis olmali."""
    import enum as _enum

    declared = {
        name
        for name in dir(m)
        if isinstance(getattr(m, name), type)
        and issubclass(getattr(m, name), _enum.Enum)
        and getattr(m, name).__module__ == m.__name__
    }
    assert declared == set(
        ENUM_EXPECTED
    ), f"Kapsam disi: {sorted(declared - set(ENUM_EXPECTED))}"


MODELS_WITHOUT_DEVICE_ID = [
    "ComponentHealthStatus",
    "DashboardWidget",
    "GatewayNode",
    "GatewayRedundancy",
    "MeshRoute",
    "MeshTopologySnapshot",
    "PerformanceBenchmark",
    "ReportGenerationJob",
    "SensorMetrics",
    "SystemMetrics",
]

MODELS_WITHOUT_TIMESTAMP = [
    "AnomalyAlert",
    "ComponentHealthStatus",
    "DashboardWidget",
    "EdgeComputeTask",
    "EncryptedPayload",
    "GatewayNode",
    "GatewayRedundancy",
    "KeyManagement",
    "MeshNode",
    "MeshRoute",
    "PredictiveAlert",
    "ReportGenerationJob",
]


def test_shared_id_and_time_fields_present():
    """Ortak alan kapsami degismisse toplu/panel sorgulari sessizce bozulur.

    `device_id` ve `timestamp` alanlarinin hangi modellerde bulunmadigi uretim
    kodundan olculerek burada sabitlendi. Liste degisirse, cihaz bazli veya
    zaman serisi bazli toplu islemler sessizce yanlis veri almaya baslar.
    """
    without_device = [
        name
        for name, cls in ((n, getattr(m, n)) for n in MODEL_NAMES)
        if "device_id" not in cls.model_fields
    ]
    without_ts = [
        name for name in MODEL_NAMES if "timestamp" not in getattr(m, name).model_fields
    ]
    assert without_device == MODELS_WITHOUT_DEVICE_ID
    assert without_ts == MODELS_WITHOUT_TIMESTAMP
