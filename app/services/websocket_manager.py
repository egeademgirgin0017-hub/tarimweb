"""
WebSocket Bağlantı Yöneticisi

Gerçek zamanlı:
- Sensör verisi yayını
- Cihaz durumu güncellemeleri
- Bildirim gönderimi
- Sulama uyarıları
"""

import logging
from collections import defaultdict
from datetime import UTC
from datetime import datetime
from threading import Lock
from typing import Any
from typing import Dict
from typing import List
from typing import Set

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Socket.IO bağlantı yönetimi"""

    def __init__(self):
        self._user_rooms: Dict[str, Set[str]] = defaultdict(set)  # user_id -> room'lar
        self._device_subscribers: Dict[str, Set[str]] = defaultdict(
            set
        )  # device_id -> user_id'ler
        self._online_users: Dict[str, dict] = {}  # user_id -> {sid, connected_at}
        self._lock = Lock()

    def connect(self, user_id: str, sid: str):
        """Kullanıcı bağlantısı"""
        with self._lock:
            self._online_users[user_id] = {
                "sid": sid,
                "connected_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            }
        logger.info(f"Kullanıcı bağlandı: {user_id}")

    def disconnect(self, user_id: str):
        """Kullanıcı bağlantısı kesildi"""
        with self._lock:
            if user_id in self._online_users:
                del self._online_users[user_id]
            # Abonelikleri temizle
            for device_id, subscribers in self._device_subscribers.items():
                subscribers.discard(user_id)
        logger.info(f"Kullanıcı ayrıldı: {user_id}")

    def subscribe_to_device(self, user_id: str, device_id: str):
        """Cihaz aboneliği"""
        with self._lock:
            self._device_subscribers[device_id].add(user_id)
        logger.debug(f"{user_id} -> {device_id} abone oldu")

    def unsubscribe_from_device(self, user_id: str, device_id: str):
        """Cihaz aboneliği iptal"""
        with self._lock:
            if device_id in self._device_subscribers:
                self._device_subscribers[device_id].discard(user_id)

    def subscribe_to_farm(self, user_id: str, farm_id: str):
        """Çiftlik aboneliği"""
        with self._lock:
            self._user_rooms[user_id].add(f"farm:{farm_id}")

    def unsubscribe_from_farm(self, user_id: str, farm_id: str):
        """Çiftlik aboneliği iptal"""
        with self._lock:
            room = f"farm:{farm_id}"
            if room in self._user_rooms.get(user_id, set()):
                self._user_rooms[user_id].discard(room)

    def is_online(self, user_id: str) -> bool:
        """Kullanıcı çevrimiçi mi?"""
        return user_id in self._online_users

    def get_online_users(self) -> List[str]:
        """Çevrimiçi kullanıcı listesi"""
        return list(self._online_users.keys())

    def get_subscribers(self, device_id: str) -> Set[str]:
        """Cihazı takip eden kullanıcılar"""
        return self._device_subscribers.get(device_id, set())

    def broadcast_sensor_data(self, socketio, device_id: str, data: Dict[str, Any]):
        """Sensör verisini aboneye yayınla"""
        subscribers = self.get_subscribers(device_id)
        room = f"device:{device_id}"

        event_data = {
            "device_id": device_id,
            **data,
            "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }

        # Cihaz odasına yayın
        socketio.emit("sensor_data", event_data, room=room)

        # Aboneye yayın
        for user_id in subscribers:
            user_room = f"user:{user_id}"
            socketio.emit("sensor_data", event_data, room=user_room)

    def broadcast_device_status(self, socketio, device_id: str, status: str, **kwargs):
        """Cihaz durumu güncellemesi yayınla"""
        event_data = {
            "device_id": device_id,
            "status": status,
            "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            **kwargs,
        }

        room = f"device:{device_id}"
        socketio.emit("device_status", event_data, room=room)

        # Farm odasına da yayını bul
        subscribers = self.get_subscribers(device_id)
        for user_id in subscribers:
            socketio.emit("device_status", event_data, room=f"user:{user_id}")

    def send_notification(self, socketio, user_id: str, notification: Dict):
        """Kullanıcıya bildirim gönder"""
        room = f"user:{user_id}"
        socketio.emit(
            "notification",
            {
                **notification,
                "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            },
            room=room,
        )

    def broadcast_irrigation_alert(
        self, socketio, farm_id: str, field_id: str, alert_type: str, value: float
    ):
        """Sulama uyarısı yayınla"""
        event_data = {
            "farm_id": farm_id,
            "field_id": field_id,
            "alert_type": alert_type,
            "value": value,
            "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }

        room = f"farm:{farm_id}"
        socketio.emit("irrigation_alert", event_data, room=room)

    def get_stats(self) -> Dict[str, Any]:
        """WebSocket istatistikleri"""
        return {
            "online_users": len(self._online_users),
            "device_subscriptions": {
                device_id: len(subs)
                for device_id, subs in self._device_subscribers.items()
            },
            "total_subscriptions": sum(
                len(subs) for subs in self._device_subscribers.values()
            ),
        }


# Global instance
ws_manager = WebSocketManager()
