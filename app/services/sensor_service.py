"""TOPRAK - Sensör hizmeti (services/sensor_service.py).

Normal ölçümleri işleyen hizmet katmanı. Mesaj oluşturma,
önceliklandırma ve kalıcı kuyruğa ekleme görevi görür.

Not: Gerçek sensör okuma cihaz katmanında calisir; bu modül
soyutlar (normal calisan) - henuz gerçek donanim yok.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from app.communication.packet_protocol import SCHEMA_VERSION
from app.communication.packet_protocol import build_message
from app.iot.models import Priority
from app.storage.local_queue import LocalQueue

logger = logging.getLogger(__name__)


class SensorService:
    """
    Sensör hizmeti.

    Görevler:
      - Normal ölçüm paketi oluşturma
      - Önceliği (P0-P3) belirleme
      - Mesajı kalıcı kuyruğa ekleme
      - Deneyimli otomasyon için durum tutma
    """

    # Örnek ölçüm alanları (tensekt); gerçek endpointlerde genişletilir.
    MEASUREMENT_TYPES = {
        "temperature": {"unit": "celsius", "range": (-40, 85)},
        "humidity": {"unit": "%", "range": (0, 100)},
        "soil_moisture": {"unit": "%", "range": (0, 100)},
        "light": {"unit": "lux", "range": (0, 100000)},
    }

    def __init__(self, device_id: str, queue: LocalQueue | None = None):
        self.device_id = device_id
        self._queue = queue

    def create_measurement_packet(
        self,
        sensor_type: str,
        value: float,
        *,
        timestamp: Optional[datetime] = None,
        sequence_number: int = 0,
    ) -> Dict[str, Any]:
        """
        Normal measurement mesajı oluşturur.
        """
        if sensor_type not in self.MEASUREMENT_TYPES:
            raise ValueError(f"bilinmeyen sensor_type: {sensor_type}")

        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError("value float veya int olmali")

        max_val = float(self.MEASUREMENT_TYPES[sensor_type]["range"][1])
        if value > max_val:
            raise ValueError(f"{sensor_type} nasil {value} > {max_val}")

        payload: Dict[str, Any] = {
            "sensor_type": sensor_type,
            "value": float(value),
            "timestamp": timestamp or datetime.utcnow().isoformat() + "Z",
        }

        message = build_message(
            device_id=self.device_id,
            message_type="sensor_measurement",
            payload=payload,
            priority="P2",
            sequence_number=sequence_number,
            metadata={"firmware_version": "1.0.0"},
        )
        return message

    def create_critical_event(
        self,
        event_type: str,
        message: str,
        *,
        value: Optional[float] = None,
        threshold: Optional[float] = None,
        location: Optional[Dict[str, float]] = None,
        priority: Priority = Priority.P0_CRITICAL,
    ) -> Dict[str, Any]:
        """
        Kritik olay mesajı oluşturur (P0).
        """
        payload: Dict[str, Any] = {
            "event_type": event_type,
            "message": message,
            "value": value,
            "threshold": threshold,
            "location": location,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        return build_message(
            device_id=self.device_id,
            message_type="critical_event",
            payload=payload,
            priority=priority.value,
            metadata={"firmware_version": "1.0.0"},
        )

    def enqueue(self, message: Dict[str, Any], data_type: str = "measurement") -> str:
        """
        Mesaji kuyruğa ekler. Return: entry_id
        """
        q = self._queue
        if q is None:
            from app.storage.local_queue import LocalQueue

            q = LocalQueue(self.device_id)
            self._queue = q
        msg_id = message["message_id"]
        entry_id = q.enqueue(
            message_id=msg_id,
            data_type=data_type,
            data=message,
            priority=(
                Priority.P2_MEASUREMENT.rank if data_type == "measurement" else 1
            ),
            priority_level=None,
        )
        logger.info("SensorService enqueue: type=%s id=%s", data_type, msg_id)
        return entry_id

    def create_batch(
        self,
        measurements: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Normal ölçümleri pokelere ayırır.
        Return: {"batch_id": str, "messages": [mesaj], "total": int}
        """
        batch_id = f"batch-{datetime.utcnow().timestamp()}"
        messages: List[Dict[str, Any]] = []
        for i, m in enumerate(measurements):
            msg = self.create_measurement_packet(
                sensor_type=m["type"],
                value=m["value"],
                timestamp=m.get("timestamp"),
                sequence_number=i,
            )
            messages.append(msg)

        return {
            "batch_id": batch_id,
            "messages": messages,
            "total": len(messages),
        }
