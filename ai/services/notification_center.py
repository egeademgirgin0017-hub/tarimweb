"""
Şablon Tabanlı Bildirim Merkezi
===============================

E-posta, SMS ve uygulama içi bildirimleri şablon üzerinden yönetir.
Kuyruk tabanlı, tekrar deneme desteği sunar. Tüm mantık `ai/` modülü içinde.
"""

import logging
import os
import smtplib
from datetime import UTC
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

logger = logging.getLogger(__name__)


class NotificationCenter:
    """
    Şablon tabanlı bildirim servisi.

    Örnek şablonlar:
        - irrigation_alert: Sulama uyarısı
        - anomaly_alert: Sensör anomali uyarısı
        - yield_report: Verim tahmini raporu
        - system_alert: Sistem uyarısı

    Kullanım:
        center = NotificationCenter()
        center.send(
            template_id="irrigation_alert",
            to="iftah@ciftlik.com",
            context={"device_id": "D1", "minutes": 30, "reason": "Toprak kuru"},
        )
    """

    def __init__(self):
        self.templates: dict[str, dict] = self._load_default_templates()
        self.queue: list[dict] = []
        self.sent_history: list[dict] = []

        # SMTP yapılandırması (örnek)
        self.smtp_host = os.getenv("SMTP_HOST", "localhost")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_pass = os.getenv("SMTP_PASS", "")
        self.smtp_use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
        self.sender_email = os.getenv("SENDER_EMAIL", "no-reply@ciftlik.local")
        self.sender_name = os.getenv("SENDER_NAME", "TOPRAK AI")

    def _load_default_templates(self) -> dict[str, dict]:
        """Varsayılan bildirim şablonlarını yükler."""
        return {
            "irrigation_alert": {
                "subject": "🚰 Sulama Uyarısı - {device_id}",
                "body": """
Merhaba {owner},

{device_id} cihazlı araziniz icin sulama önerisi olusturuldu:

  - Önerilen sure: {minutes} dakika
  - Gerekce: {reason}
  - Guven skoru: {confidence}
  - Zaman: {timestamp}

Bu komut cihaza kuyruga alindi.

Iyi calismalar,
TOPRAK AI Bildirim Merkezi
""",
            },
            "anomaly_alert": {
                "subject": "⚠️ Sensör Anomali - {device_id}",
                "body": """
Merhaba {owner},

{device_id} cihazinda sensör anomali tespit edildi:

  - Alan: {field}
  - Deger: {value}
  - Tur: {anomaly_type}
  - Onem derecesi: {severity}
  - Zaman: {timestamp}

Lutfen cihazi kontrol ediniz.

Iyi calismalar,
TOPRAK AI Bildirim Merkezi
""",
            },
            "yield_report": {
                "subject": "🌾 Verim Tahmin Raporu - {crop_type}",
                "body": """
Merhaba {owner},

{crop_type} icin verim tahmini hazirlandi:

  - Tahmini verim: {predicted_yield_kg_da} kg/da
  - Toplu tahmini: {predicted_yield_total_kg} kg
  - Alan: {field_area_da} da
  - Guven skoru: {confidence}
  - Zaman: {timestamp}

Risk faktori sayisi: {risk_count}

Iyi calismalar,
TOPRAK AI Bildirim Merkezi
""",
            },
            "system_alert": {
                "subject": "🔧 Sistem Uyarısı - {title}",
                "body": """
Merhaba {owner},

Sistemden bir uyarı olustu:

  - Baslik: {title}
  - Aciklama: {message}
  - Onem: {severity}
  - Zaman: {timestamp}

Iyi calismalar,
TOPRAK AI Bildirim Merkezi
""",
            },
        }

    def register_template(self, template_id: str, subject: str, body: str) -> None:
        """Yeni bir bildirim şablonu kaydeder."""
        self.templates[template_id] = {
            "subject": subject,
            "body": body,
            "created_at": datetime.now(UTC).isoformat(),
        }
        logger.info("Yeni bildirim sablonu kaydedildi: %s", template_id)

    def _render(self, template_id: str, context: dict[str, Any]) -> dict[str, str]:
        """Şablonu verilen context ile doldurur."""
        if template_id not in self.templates:
            raise ValueError(f"Bilinmeyen bildirim sablonu: {template_id}")

        template = self.templates[template_id]
        subject = template["subject"].format(**context)
        body = template["body"].format(**context)
        return {"subject": subject, "body": body}

    def send(
        self,
        template_id: str,
        to: str,
        context: dict[str, Any] | None = None,
        channel: str = "email",
        priority: str = "normal",
    ) -> dict[str, Any]:
        """
        Bildirim gönderir (kuyruğa ekler ve göndermeye çalışır).

        Args:
            template_id: Kullanılacak şablon kimliği
            to: Alıcı (e-posta veya telefon)
            context: Şablona doldurulacak değişkenler
            channel: "email" veya "sms"
            priority: "low", "normal", "high"

        Returns:
            Gönderim sonucu dict'i
        """
        context = context or {}
        context.setdefault("owner", "Değerli Kullanıcı")
        context.setdefault("timestamp", datetime.now(UTC).isoformat())

        rendered = self._render(template_id, context)

        record = {
            "template_id": template_id,
            "to": to,
            "channel": channel,
            "priority": priority,
            "subject": rendered["subject"],
            "body": rendered["body"],
            "status": "queued",
            "created_at": datetime.now(UTC).isoformat(),
            "attempts": 0,
            "error": None,
        }

        self.queue.append(record)
        logger.info("Bildirim kuyruğa eklendi: %s -> %s", template_id, to)

        # Hemen göndermeye çalış
        return self._send_record(record)

    def _send_record(self, record: dict) -> dict[str, Any]:
        """Kuyruktaki bir kaydı göndermeye çalışır."""
        attempts = record.get("attempts", 0) + 1
        record["attempts"] = attempts
        max_attempts = 3 if record["priority"] == "high" else 2

        try:
            if record["channel"] == "email":
                self._send_email(record["to"], record["subject"], record["body"])
            elif record["channel"] == "sms":
                self._send_sms(record["to"], record["body"])
            else:
                raise ValueError(f"Desteklenmeyen kanal: {record['channel']}")

            record["status"] = "sent"
            record["sent_at"] = datetime.now(UTC).isoformat()
            self.sent_history.append(record)
            self.queue.remove(record)
            logger.info(
                "Bildirim gönderildi: %s -> %s", record["template_id"], record["to"]
            )
        except (
            smtplib.SMTPException,
            ConnectionError,
            TimeoutError,
            OSError,
        ) as exc:  # gönderim hatası yakalanıp yeniden denenir
            record["error"] = str(exc)
            if attempts >= max_attempts:
                record["status"] = "failed"
                record["failed_at"] = datetime.now(UTC).isoformat()
                self.queue.remove(record)
                logger.error(
                    "Bildirim gonderilemedi (%d deneme sonu): %s",
                    attempts,
                    record["template_id"],
                )
            else:
                logger.warning(
                    "Bildirim gonderim hatasi (deneme %d/%d): %s",
                    attempts,
                    max_attempts,
                    exc,
                )

        return record

    def _send_email(self, to: str, subject: str, body: str) -> None:
        """E-posta gönderir (SMTP)."""
        if not self.smtp_user or not self.smtp_pass:
            # SMTP yapılandırılmamışsa sadece logla (test modu)
            logger.info(
                "[TEST MODU] E-posta gonderilmedi (SMTP yapilandirilmamis):\n"
                "  To: %s\n  Subject: %s\n  Body: %s",
                to,
                subject,
                body,
            )
            return

        msg = MIMEMultipart()
        msg["From"] = f"{self.sender_name} <{self.sender_email}>"
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain", "utf-8"))

        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            if self.smtp_use_tls:
                server.starttls()
            if self.smtp_user and self.smtp_pass:
                server.login(self.smtp_user, self.smtp_pass)
            server.send_message(msg)

    def _send_sms(self, to: str, body: str) -> None:
        """SMS gönderir (placeholder - GSM modem / API entegrasyonu için)."""
        logger.info(
            "[TEST MODU] SMS gonderilmedi (API entegrasyonu yok):\n"
            "  To: %s\n  Body: %s",
            to,
            body,
        )

    def process_queue(self) -> dict[str, int]:
        """Kuyruktaki tüm bekleyen bildirimleri göndermeye çalışır."""
        results = {"sent": 0, "failed": 0, "remaining": len(self.queue)}
        queue_snapshot = list(self.queue)

        for record in queue_snapshot:
            if record["status"] == "queued":
                self._send_record(record)
                if record["status"] == "sent":
                    results["sent"] += 1
                elif record["status"] == "failed":
                    results["failed"] += 1

        results["remaining"] = len(self.queue)
        return results

    def get_queue_status(self) -> dict[str, Any]:
        """Kuyruk durumunu döner."""
        return {
            "queued": len(self.queue),
            "sent_total": len(self.sent_history),
            "templates": list(self.templates.keys()),
            "queue": [
                {
                    "template_id": r["template_id"],
                    "to": r["to"],
                    "channel": r["channel"],
                    "priority": r["priority"],
                    "status": r["status"],
                    "attempts": r["attempts"],
                    "created_at": r["created_at"],
                }
                for r in self.queue
            ],
        }

    def get_sent_history(self, limit: int = 50) -> list[dict]:
        """Gönderim geçmişini döner (en yeniden doğru)."""
        return list(reversed(self.sent_history))[:limit]


# Modul seviyesinde tek instance (singleton-like)
notification_center = NotificationCenter()
