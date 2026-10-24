"""
ESP32 Haberleşme API Endpoints.
Normal ölçümler, kritik eventler ve senkronizasyonu yönetir.
"""

import logging
from datetime import datetime

from flask import Blueprint
from flask import jsonify
from flask import request
from pymongo.errors import DuplicateKeyError
from pymongo.errors import PyMongoError
from werkzeug.exceptions import BadRequest

from app.core.security import device_auth_required
from app.database import db
from app.devices.service import VALID_DEVICE_STATUSES
from app.iot.models import SCHEMA_VERSION
from app.iot.models import CommunicationMethod
from app.storage.local_queue import LocalQueue

iot_bp = Blueprint("iot_comms", __name__, url_prefix="/api/iot")

logger = logging.getLogger(__name__)

# Kanonik okuma şeması (bkz. iot/routes.py:182-212). `sensor_data` paket
# arşivi olarak kalır; okuma değerleri ayrıca buraya da yazılır.
CANONICAL_TYPES = ("temperature", "humidity", "soil_moisture", "light")


def _result(message_id, status, error_code=None):
    """Mesaj bazlı kabul sonucu üret (§13.1).

    Sunucu her mesaj için tek tek kabul/ret bildirir; istemci hangi
    mesajların kuyrukta kalacağını bilir (kısmi başarı — Senaryo E).

    status: "accepted" | "duplicate" | "rejected"
    """
    entry = {"message_id": message_id, "status": status}
    if error_code:
        entry["error_code"] = error_code
    return entry


def _extract_message_id(payload):
    """Mesaj kimliğini eski/yeni alanlardan çıkar (§7 geri uyumluluk).

    Yeni istemciler `message_id` taşır; eskiler `packet_id`/`event_id`.
    Hiçbiri yoksa None — mükerrer koruması uygulanamaz (§9: kimlik yoksa
    tekil garanti verilemez).
    """
    return (
        payload.get("message_id") or payload.get("packet_id") or payload.get("event_id")
    )


def _write_canonical_reading(measurement, user_id, device_doc=None):
    """`sensor_data` paketinden kanonik `sensor_readings` satırı üretir.

    Cihaz paketi `{readings: [{type, value}, …]}` biçimindedir; kanonik şema
    `{metadata:{device_id,user_id}, temperature, humidity, soil_moisture,
    light, timestamp}` geniş satırıdır. Dönüşüm sessiz başarısız olmamalı:
    tanınmayan türler atlanır, geçerli hiçbiri yoksa kayıt yazılmaz.

    `device_id` kanonik kimliktir (`str(_id)`); `device_doc` verilirse o
    dokümandan alınır.
    """
    if device_doc is None:
        device_doc = request.device or {}
    canonical_id = str(device_doc.get("_id") or measurement.get("device_id") or "")

    values = {}
    for reading in measurement.get("readings") or []:
        if not isinstance(reading, dict):
            continue
        rtype = reading.get("type")
        value = reading.get("value")
        if rtype not in CANONICAL_TYPES:
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        values[rtype] = value

    if not values:
        return None

    document = {
        "timestamp": measurement.get("timestamp") or datetime.utcnow(),
        "metadata": {
            "device_id": canonical_id,
            "user_id": user_id,
            "source": "comms_api",
        },
        **{key: values.get(key) for key in CANONICAL_TYPES},
    }
    return db.sensor_readings.insert_one(document)


# ===== NORMAL ÖLÇÜM KAYITI =====


@iot_bp.route("/measurements", methods=["POST"])
@device_auth_required
def record_measurement():
    """
    Saatlik normal ölçüm verisi kayıt et.
    Tarihsel sensör verileri için kullanılır.
    """
    try:
        data = request.get_json()
        device_id = request.device_id
        farm_id = request.farm_id
        # Sahiplik zorunlu: `sensor_data` kaydı user_id taşımazsa GDPR dışa
        # aktarma (api/gdpr.py:70) ve hesap silme (satır 123) bu veriyi
        # göremez/silemez — kullanıcının verisiyle sonsuza kadar kalıyor.
        user_id = (request.device or {}).get("user_id")

        measurement = {
            "device_id": device_id,
            "farm_id": farm_id,
            "user_id": user_id,
            "packet_id": data.get("packet_id", str(datetime.utcnow().timestamp())),
            "packet_type": "measurement",
            "timestamp": datetime.fromisoformat(data["timestamp"]),
            "readings": data["readings"],
            "battery_level": data.get("battery_level"),
            "signal_strength": data.get("signal_strength"),
            "firmware_version": data.get("firmware_version"),
            "synced": True,
            "synced_at": datetime.utcnow(),
            "created_at": datetime.utcnow(),
        }

        result = db.sensor_data.insert_one(measurement)

        # AYRICA kanonik okuma satırı yaz: dashboard/istatistik/rapor/export
        # katmanları `sensor_readings` koleksiyonunu okuyor. `sensor_data`
        # bir paket arşividir (battery/firmware/signal taşır) ve bu
        # yüzeylerin hiçbiri onu okumuyordu — yani cihazın gönderdiği
        # ölçümler hiçbir yerde görünmüyordu (9.20 / P0-8 kök hastalığı).
        _write_canonical_reading(measurement, user_id)
        return jsonify({"status": "success", "id": str(result.inserted_id)}), 201

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== KUYRUK İSTATİSTİKLERİ =====


@iot_bp.route("/devices/<device_id>/queue-stats", methods=["GET"])
@device_auth_required
def get_queue_stats(device_id):
    """Cihazın yerel kuyruk istatistiklerini döner (§18)."""
    try:
        queue = LocalQueue(device_id)
        stats = queue.get_queue_stats()
        return jsonify(stats), 200
    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== İLETİŞİM YAPILANDIRMASI =====


_DEFAULT_PRIORITY_VALUES = [
    m.value
    for m in (
        CommunicationMethod.WIFI,
        CommunicationMethod.GSM,
        CommunicationMethod.LORA,
        CommunicationMethod.SATELLITE,
        CommunicationMethod.LOCAL_STORAGE,
    )
]


@iot_bp.route("/devices/<device_id>/communication-config", methods=["GET"])
@device_auth_required
def get_communication_config(device_id):
    """Cihazın iletişim öncelik yapılandırmasını döner."""
    try:
        config = db.communication_config.find_one({"device_id": device_id})
        if not config:
            config = {
                "device_id": device_id,
                "priority_order": _DEFAULT_PRIORITY_VALUES,
            }
        config["_id"] = str(config.get("_id", ""))
        return jsonify(config), 200
    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


@iot_bp.route("/devices/<device_id>/communication-config", methods=["PUT"])
@device_auth_required
def put_communication_config(device_id):
    """Cihazın iletişim öncelik yapılandırmasını günceller."""
    try:
        data = request.get_json(silent=True) or {}
        priority_order = data.get("priority_order")

        if priority_order is not None:
            valid_methods = {m.value for m in CommunicationMethod}
            if not isinstance(priority_order, list) or not all(
                p in valid_methods for p in priority_order
            ):
                return (
                    jsonify(
                        {
                            "status": "error",
                            "message": "priority_order geçersiz veya eksik",
                        }
                    ),
                    400,
                )

        db.communication_config.update_one(
            {"device_id": device_id},
            {
                "$set": {
                    "device_id": device_id,
                    "priority_order": priority_order or _DEFAULT_PRIORITY_VALUES,
                }
            },
            upsert=True,
        )
        return (
            jsonify({"status": "ok", "message": "Yapılandırma güncellendi"}),
            200,
        )
    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== KUYRUK İÇERİĞİ =====


@iot_bp.route("/devices/<device_id>/buffer", methods=["GET"])
@device_auth_required
def get_queue_buffer(device_id):
    """Cihazın yerel kuyruğundaki bekleyen mesajları listeler (§18)."""
    try:
        limit = request.args.get("limit", 50, type=int)
        limit = max(1, min(limit, 200))
        queue = LocalQueue(device_id)
        pending = queue.repository.get_pending(
            device_id, limit=limit, sort_by_priority=True
        )
        messages = []
        for entry in pending:
            entry["_id"] = str(entry["_id"])
            entry["created_at"] = (
                entry["created_at"].isoformat() + "Z"
                if hasattr(entry.get("created_at"), "isoformat")
                else entry.get("created_at")
            )
            messages.append(entry)
        return (
            jsonify(
                {"device_id": device_id, "count": len(messages), "messages": messages}
            ),
            200,
        )
    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== KRİTİK EVENT KAYITI =====


@iot_bp.route("/events/critical", methods=["POST"])
@device_auth_required
def record_critical_event():
    """
    Kritik olay kayıt et.
    Acil durum (yüksek sıcaklık, sensör kopması, etc.) için hızlı iletişim.
    WebSocket üzerinden web paneline gerçek zamanlı iletilir.
    """
    try:
        data = request.get_json()
        device_id = request.device_id
        farm_id = request.farm_id

        event = {
            "device_id": device_id,
            "farm_id": farm_id,
            "event_id": data.get("event_id", str(datetime.utcnow().timestamp())),
            "event_type": data["event_type"],
            "severity": data.get("severity", "critical"),
            "timestamp": datetime.fromisoformat(data["timestamp"]),
            "sensor_type": data.get("sensor_type"),
            "value": data.get("value"),
            "threshold": data.get("threshold"),
            "message": data["message"],
            "location": data.get("location"),
            "synced": True,
            "synced_at": datetime.utcnow(),
            "created_at": datetime.utcnow(),
        }

        result = db.critical_events.insert_one(event)

        # WebSocket üzerinden panele gönder (real-time notification)
        from app.services.websocket import socketio

        socketio.emit(
            "critical_event",
            {
                "device_id": device_id,
                "event_type": data["event_type"],
                "message": data["message"],
                "severity": data.get("severity"),
                "timestamp": datetime.utcnow().isoformat(),
            },
            room=f"farm_{farm_id}",
        )

        return jsonify({"status": "success", "id": str(result.inserted_id)}), 201

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== CİHAZ DURUMU GÜNCELLE =====


@iot_bp.route("/devices/<device_id>/status", methods=["PUT"])
@device_auth_required
def update_device_status(device_id):
    """
    Cihaz durumu güncelle: batarya, sinyal, bağlantı yöntemi, etc.
    """
    try:
        data = request.get_json()

        # Cihaz status'u her seferinde göndermeyebilir (sadece batarya/
        # sinyal telemetrisi). Doğrulama yalnızca gerçekten bir status
        # gönderildiğinde yapılır; aksi halde $set None ile geçerli
        # durumun üzerine yazılırdı.
        status = data.get("status")
        if status is not None and status not in VALID_DEVICE_STATUSES:
            return (
                jsonify({"status": "error", "message": "Geçersiz status"}),
                400,
            )

        status_update = {
            "battery_level": data.get("battery_level"),
            "signal_strength": data.get("signal_strength"),
            "communication_method": data.get("communication_method"),
            "pending_sync_count": data.get("pending_sync_count", 0),
            "firmware_version": data.get("firmware_version"),
            "uptime_seconds": data.get("uptime_seconds"),
            "local_storage_usage": data.get("local_storage_usage"),
            "last_communication": datetime.utcnow(),
        }
        if status is not None:
            status_update["status"] = status

        db.devices.update_one(
            {"device_id": device_id},
            {"$set": status_update},
            upsert=True,
        )

        return jsonify({"status": "success"}), 200

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== TOPLU SENKRONIZASYON =====


@iot_bp.route("/sync", methods=["POST"])
@device_auth_required
def sync_batch_data():
    """
    Toplu senkronizasyon: yerel tampondaki tüm bekleyen verileri gönder.
    İnternet geri geldiğinde çalışır.
    """
    try:
        data = request.get_json()
        device_id = request.device_id
        farm_id = request.farm_id
        # Bkz. record_measurement: user_id olmadan kayıt GDPR silme/dışa
        # aktarmasının dışında kalıyor.
        user_id = (request.device or {}).get("user_id")
        sync_id = str(datetime.utcnow().timestamp())

        measurements = data.get("measurements", [])
        events = data.get("events", [])

        processed_measurements = 0
        processed_events = 0
        failed_ids = []
        results = []  # mesaj bazlı kabul sonuçları (§13.1, kısmi başarı)

        # Ölçümleri kaydet
        for m in measurements:
            mid = _extract_message_id(m)
            try:
                m["device_id"] = device_id
                m["farm_id"] = farm_id
                m["user_id"] = user_id
                m["synced"] = True
                m["synced_at"] = datetime.utcnow()
                m["created_at"] = datetime.utcnow()
                if mid and "message_id" not in m:
                    m["message_id"] = mid
                db.sensor_data.insert_one(m)
                # Kanonik okuma satırı da yaz (bkz. _write_canonical_reading).
                _write_canonical_reading(m, user_id)
                processed_measurements += 1
                results.append(_result(mid, "accepted"))
            except DuplicateKeyError:
                # Mükerrer (§9, Senaryo D): message_id zaten kayıtlı. Yeniden
                # gönderim yeni ölçüm üRETMEZ; sadece istemciye "duplicate".
                processed_measurements += 1  # istemci için kabul sayılır
                results.append(_result(mid, "duplicate"))
            except (
                BadRequest,
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                PyMongoError,
            ) as e:
                failed_ids.append(m.get("packet_id", mid or "unknown"))
                results.append(_result(mid, "rejected", "INVALID_SCHEMA"))
                logger.warning("Measurement rejected: %s", e)

        # Olayları kaydet
        for event in events:
            mid = _extract_message_id(event)
            try:
                event["device_id"] = device_id
                event["farm_id"] = farm_id
                event["synced"] = True
                event["synced_at"] = datetime.utcnow()
                event["created_at"] = datetime.utcnow()
                if mid and "message_id" not in event:
                    event["message_id"] = mid
                db.critical_events.insert_one(event)
                processed_events += 1
                results.append(_result(mid, "accepted"))
            except DuplicateKeyError:
                processed_events += 1
                results.append(_result(mid, "duplicate"))
            except (
                BadRequest,
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                PyMongoError,
            ) as e:
                failed_ids.append(event.get("event_id", mid or "unknown"))
                results.append(_result(mid, "rejected", "INVALID_SCHEMA"))
                logger.warning("Event rejected: %s", e)

        # Senkronizasyon kaydı oluştur
        sync_record = {
            "sync_id": sync_id,
            "device_id": device_id,
            "farm_id": farm_id,
            "measurements_count": processed_measurements,
            "events_count": processed_events,
            "status": "success" if not failed_ids else "partial",
            "failed_ids": failed_ids,
            "timestamp": datetime.utcnow(),
        }
        db.sync_history.insert_one(sync_record)

        return (
            jsonify(
                {
                    "status": "success",
                    "sync_id": sync_id,
                    "processed_measurements": processed_measurements,
                    "processed_events": processed_events,
                    "failed_ids": failed_ids,
                    # Sunucunun desteklediği şema sürümü (§7, §13.1): istemci
                    # bundan sonraki paketleri bu sürüme göre üretir.
                    "schema_version": SCHEMA_VERSION,
                    # Mesaj bazlı kabul yanıtı (§13.1): istemci kuyruktan ne
                    # çıkaracağını kesin bilir; kısmi başarı desteklenir.
                    "results": results,
                }
            ),
            200,
        )

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== CİHAZ DURUMU SORGU =====


@iot_bp.route("/devices/<device_id>/status", methods=["GET"])
@device_auth_required
def get_device_status(device_id):
    """
    Cihaz durumu ve iletişim bilgisi sorgula.
    Web paneli son haberleşme zamanı, yöntemi, vs. görmek için kullanır.
    """
    try:
        device = db.devices.find_one({"device_id": device_id})

        if not device:
            return jsonify({"status": "error", "message": "Device not found"}), 404

        # Son kritik olay
        last_event = (
            db.critical_events.find_one(
                {"device_id": device_id}, sort=[("timestamp", -1)]
            )
            or None
        )
        if last_event:
            # ObjectId JSON'a serileştirilemez; stringleştirmezsen route
            # TypeError → 400 ile biter (kritik olayı olan cihazda durum
            # sorgusu hep başarısızdı).
            last_event["_id"] = str(last_event["_id"])

        return (
            jsonify(
                {
                    "device_id": device_id,
                    "status": device.get("status"),
                    "battery_level": device.get("battery_level"),
                    "signal_strength": device.get("signal_strength"),
                    "last_communication": device.get("last_communication"),
                    "communication_method": device.get("communication_method"),
                    "pending_sync_count": device.get("pending_sync_count", 0),
                    "last_critical_event": last_event,
                    "firmware_version": device.get("firmware_version"),
                    "uptime_seconds": device.get("uptime_seconds"),
                    "local_storage_usage": device.get("local_storage_usage"),
                }
            ),
            200,
        )

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== SENKRONIZASYON TARİHÇESİ =====


@iot_bp.route("/devices/<device_id>/sync-history", methods=["GET"])
@device_auth_required
def get_sync_history(device_id):
    """
    Cihazın senkronizasyon geçmişini sorgu.
    Web paneli başarılı/başarısız senkronizasyonları görmek için kullanır.
    """
    try:
        limit = request.args.get("limit", 50, type=int)
        syncs = list(
            db.sync_history.find({"device_id": device_id})
            .sort("timestamp", -1)
            .limit(limit)
        )

        for sync in syncs:
            sync["_id"] = str(sync["_id"])

        return jsonify({"syncs": syncs}), 200

    except (
        BadRequest,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        PyMongoError,
        RuntimeError,
    ) as e:
        return jsonify({"status": "error", "message": str(e)}), 400
