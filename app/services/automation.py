"""
Automation Workflows - Event-driven otomasyon
"""

import logging
from datetime import datetime
from datetime import timedelta
from typing import Callable
from typing import Dict
from typing import List
from typing import Optional

from bson import ObjectId
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError
from requests import RequestException

from app.database import db
from app.services.notifications import send_push_notification

logger = logging.getLogger(__name__)


class EventBus:
    """Olay tabanlı mesajlaşma sistemi"""

    _handlers: Dict[str, List[Callable]] = {}

    @classmethod
    def on(cls, event_name: str):
        """Event handler decorator"""

        def decorator(func):
            if event_name not in cls._handlers:
                cls._handlers[event_name] = []
            cls._handlers[event_name].append(func)
            return func

        return decorator

    @classmethod
    def emit(cls, event_name: str, data: dict):
        """Event tetikle"""
        handlers = cls._handlers.get(event_name, [])
        for handler in handlers:
            try:
                handler(data)
            except (PyMongoError, RedisError, RequestException) as exc:
                logger.warning("Event handler error for %s: %s", event_name, exc)


class AutomationRule:
    """Otomasyon kuralı"""

    def __init__(self, name: str, condition: Callable, action: Callable):
        self.name = name
        self.condition = condition
        self.action = action
        self.enabled = True
        self.last_triggered: Optional[datetime] = None

    def evaluate(self, data: dict) -> bool:
        """Koşulu değerlendir"""
        if not self.enabled:
            return False

        # Son tetiklenmeden sonra 1 dakika geçmeli
        if self.last_triggered:
            cooldown = timedelta(minutes=1)
            if datetime.now() - self.last_triggered < cooldown:
                return False

        return bool(self.condition(data))

    def execute(self, data: dict):
        """Aksiyonu çalıştır"""
        self.action(data)
        self.last_triggered = datetime.now()


class AutomationEngine:
    """Otomasyon motoru"""

    def __init__(self):
        self.rules: List[AutomationRule] = []
        self._load_default_rules()

    def _load_default_rules(self):
        """Varsayılan otomasyon kurallarını yükle"""

        # Kural 1: Toprak nem düşükse sulamayı başlat
        self.add_rule(
            name="auto_irrigation_low_moisture",
            condition=lambda d: d.get("moisture", 100) < 30,
            action=lambda d: self._trigger_irrigation(d, "Toprak nem düşük"),
        )

        # Kural 2: Sıcaklık çok yüksekse uyarı gönder
        self.add_rule(
            name="high_temperature_alert",
            condition=lambda d: d.get("temperature", 0) > 40,
            action=lambda d: self._send_alert(d, "Yüksek sıcaklık uyarısı!"),
        )

        # Kural 3: Sensor verisi 1 saatti güncellenmemişse uyarı
        self.add_rule(
            name="sensor_offline_alert",
            condition=lambda d: d.get("minutes_since_update", 0) > 60,
            action=lambda d: self._send_alert(d, "Sensör çevrimdışı!"),
        )

        # Kural 4: Hasat zamanı yaklaşıyorsa bildirim
        self.add_rule(
            name="harvest_reminder",
            condition=lambda d: d.get("days_to_harvest", 999) <= 7,
            action=lambda d: self._send_notification(d, "Hasat zamanı yaklaşıyor!"),
        )

    def add_rule(self, name: str, condition: Callable, action: Callable):
        """Yeni kural ekle"""
        rule = AutomationRule(name, condition, action)
        self.rules.append(rule)

    def evaluate_all(self, data: dict):
        """Tüm kuralları değerlendir"""
        for rule in self.rules:
            if rule.evaluate(data):
                rule.execute(data)

    def _trigger_irrigation(self, data: dict, reason: str):
        """Sulamayı tetikle"""
        farm_id = data.get("farm_id")
        field_id = data.get("field_id")

        # Sulama kaydı oluştur
        db.irrigation_logs.insert_one(
            {
                "farm_id": ObjectId(farm_id) if farm_id else None,
                "field_id": ObjectId(field_id) if field_id else None,
                "trigger_reason": reason,
                "triggered_at": datetime.now(),
                "status": "auto_triggered",
                "water_amount": 0,  # Hesaplanacak
                "duration": 0,  # Hesaplanacak
            }
        )

        # Event tetikle
        EventBus.emit(
            "irrigation_triggered",
            {"farm_id": farm_id, "field_id": field_id, "reason": reason},
        )

    def _send_alert(self, data: dict, message: str):
        """Uyarı gönder"""
        user_id = data.get("user_id")

        # Push bildirim gönder
        if user_id:
            send_push_notification(
                user_id=user_id,
                title="Toprak Uyarı",
                body=message,
                data={"type": "alert", "farm_id": data.get("farm_id")},
            )

        # Event tetikle
        EventBus.emit(
            "alert_sent", {"user_id": user_id, "message": message, "data": data}
        )

    def _send_notification(self, data: dict, message: str):
        """Bildirim gönder"""
        user_id = data.get("user_id")

        if user_id:
            send_push_notification(
                user_id=user_id,
                title="Toprak Bildirim",
                body=message,
                data={"type": "notification", "farm_id": data.get("farm_id")},
            )


# Singleton instance
automation_engine = AutomationEngine()


# Event handlers
@EventBus.on("sensor_data_received")
def handle_sensor_data(data):
    """Sensör verisi geldiğinde otomasyon kurallarını çalıştır"""
    automation_engine.evaluate_all(data)


@EventBus.on("irrigation_completed")
def handle_irrigation_completed(data):
    """Sulama tamamlandığında"""
    # Sensör verilerini kontrol et
    field_id = data.get("field_id")
    if field_id:
        latest_data = db.sensor_data.find_one(
            {"field_id": ObjectId(field_id)}, sort=[("timestamp", -1)]
        )
        if latest_data:
            automation_engine.evaluate_all(latest_data)


@EventBus.on("weather_updated")
def handle_weather_updated(data):
    """Hava durumu güncellendiğinde"""
    # Yağmur bekliyorsa sulamayı ertele
    if data.get("rain_probability", 0) > 70:
        EventBus.emit(
            "irrigation_postponed",
            {"reason": "Rain expected", "farm_id": data.get("farm_id")},
        )
