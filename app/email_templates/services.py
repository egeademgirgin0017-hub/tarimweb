"""
E-posta Şablon Servisi
======================
"""

from datetime import UTC, datetime
from typing import Any, Dict, List, Optional


class EmailTemplateService:
    """E-posta şablonu işlemlerini yöneten servis."""

    def __init__(self):
        self.templates = {}
        self.logs = []

    def create_template(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Şablon oluştur."""
        template_id = str(len(self.templates) + 1)
        template = {
            "id": template_id,
            "name": data.get("name"),
            "subject": data.get("subject"),
            "body_html": data.get("body_html", ""),
            "body_text": data.get("body_text", ""),
            "variables": data.get("variables", []),
            "category": data.get("category", "notification"),
            "enabled": data.get("enabled", True),
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            "updated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
        self.templates[template_id] = template
        return template

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Şablon getir."""
        return self.templates.get(template_id)

    def update_template(self, template_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Şablon güncelle."""
        template = self.templates.get(template_id)
        if not template:
            return None

        for key in ["name", "subject", "body_html", "body_text", "variables", "category", "enabled"]:
            if key in data:
                template[key] = data[key]

        template["updated_at"] = datetime.now(UTC).replace(tzinfo=None).isoformat()
        return template

    def delete_template(self, template_id: str) -> bool:
        """Şablon sil."""
        if template_id in self.templates:
            del self.templates[template_id]
            return True
        return False

    def list_templates(self, category: str = None, enabled: bool = None) -> List[Dict[str, Any]]:
        """Şablonları listele."""
        templates = list(self.templates.values())

        if category:
            templates = [t for t in templates if t.get("category") == category]
        if enabled is not None:
            templates = [t for t in templates if t.get("enabled") == enabled]

        return templates

    def send_email(self, template_id: str, recipient: str, variables: Dict[str, Any] = None) -> Dict[str, Any]:
        """E-posta gönder."""
        template = self.templates.get(template_id)
        if not template:
            return {"status": "failed", "message": "Şablon bulunamadı"}

        # E-posta gönderme simülasyonu
        log = {
            "template_id": template_id,
            "recipient": recipient,
            "subject": template.get("subject"),
            "status": "sent",
            "sent_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
        self.logs.append(log)
        return log

    def get_logs(self, template_id: str = None, limit: int = 50) -> List[Dict[str, Any]]:
        """E-posta loglarını getir."""
        logs = self.logs
        if template_id:
            logs = [l for l in logs if l.get("template_id") == template_id]
        return logs[-limit:]


email_template_service = EmailTemplateService()
