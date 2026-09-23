"""
Otomasyon Servisi
=================
"""

from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import cast


class AutomationService:
    """Otomasyon işlemlerini yöneten servis."""

    def __init__(self):
        self.rules = {}
        self.logs = []

    def create_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Otomasyon kuralı oluştur."""
        rule_id = str(len(self.rules) + 1)
        rule = {
            "id": rule_id,
            "name": data.get("name"),
            "description": data.get("description", ""),
            "trigger_type": data.get("trigger_type"),
            "trigger_config": data.get("trigger_config", {}),
            "action_type": data.get("action_type"),
            "action_config": data.get("action_config", {}),
            "enabled": data.get("enabled", True),
            "farm_id": data.get("farm_id"),
            "field_id": data.get("field_id"),
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            "updated_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
        self.rules[rule_id] = rule
        return rule

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        """Kural getir."""
        return cast(Optional[Dict[str, Any]], self.rules.get(rule_id))

    def update_rule(
        self, rule_id: str, data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Kural güncelle."""
        rule = self.rules.get(rule_id)
        if not rule:
            return None

        for key in [
            "name",
            "description",
            "trigger_type",
            "trigger_config",
            "action_type",
            "action_config",
            "enabled",
        ]:
            if key in data:
                rule[key] = data[key]

        rule["updated_at"] = datetime.now(UTC).replace(tzinfo=None).isoformat()
        return cast(Dict[str, Any], rule)

    def delete_rule(self, rule_id: str) -> bool:
        """Kural sil."""
        if rule_id in self.rules:
            del self.rules[rule_id]
            return True
        return False

    def list_rules(
        self, farm_id: str | None = None, enabled: bool | None = None
    ) -> List[Dict[str, Any]]:
        """Kuralları listele."""
        rules = list(self.rules.values())

        if farm_id:
            rules = [r for r in rules if r.get("farm_id") == farm_id]
        if enabled is not None:
            rules = [r for r in rules if r.get("enabled") == enabled]

        return rules

    def execute_rule(self, rule_id: str) -> Dict[str, Any]:
        """Kuralı çalıştır."""
        rule = self.rules.get(rule_id)
        if not rule:
            return {"status": "failed", "message": "Kural bulunamadı"}

        if not rule.get("enabled"):
            return {"status": "skipped", "message": "Kural devre dışı"}

        # Çalıştırma logu
        log = {
            "rule_id": rule_id,
            "rule_name": rule.get("name"),
            "trigger_type": rule.get("trigger_type"),
            "action_type": rule.get("action_type"),
            "status": "success",
            "message": "Kural başarıyla çalıştırıldı",
            "executed_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
        self.logs.append(log)
        return log

    def get_logs(
        self, rule_id: str | None = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Çalıştırma loglarını getir."""
        logs = self.logs
        if rule_id:
            logs = [l for l in logs if l.get("rule_id") == rule_id]
        return cast(List[Dict[str, Any]], logs[-limit:])

    def get_stats(self) -> Dict[str, Any]:
        """İstatistikleri getir."""
        rules = list(self.rules.values())
        total = len(rules)
        active = sum(1 for r in rules if r.get("enabled"))
        executions = len(self.logs)
        successes = sum(1 for l in self.logs if l.get("status") == "success")

        return {
            "total_rules": total,
            "active_rules": active,
            "total_executions": executions,
            "success_rate": (successes / executions * 100) if executions > 0 else 0,
            "last_execution": self.logs[-1]["executed_at"] if self.logs else None,
        }


automation_service = AutomationService()
