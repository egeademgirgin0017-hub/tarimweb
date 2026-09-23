"""
Export Servisi
==============
"""

from datetime import UTC
from datetime import datetime
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import cast


class ExportService:
    """Export işlemlerini yöneten servis."""

    def __init__(self):
        self.exports = {}

    def create_export(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Export oluştur."""
        export_id = str(len(self.exports) + 1)
        export = {
            "id": export_id,
            "data_type": data.get("data_type"),
            "format": data.get("format", "json"),
            "date_from": data.get("date_from"),
            "date_to": data.get("date_to"),
            "device_ids": data.get("device_ids", []),
            "farm_id": data.get("farm_id"),
            "field_id": data.get("field_id"),
            "include_fields": data.get("include_fields", []),
            "filters": data.get("filters", {}),
            "compress": data.get("compress", False),
            "status": "pending",
            "record_count": 0,
            "file_size": 0,
            "download_url": None,
            "created_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
            "completed_at": None,
        }
        self.exports[export_id] = export
        return export

    def get_export(self, export_id: str) -> Optional[Dict[str, Any]]:
        """Export getir."""
        return cast(Optional[Dict[str, Any]], self.exports.get(export_id))

    def process_export(self, export_id: str) -> Dict[str, Any]:
        """Export işle."""
        export = self.exports.get(export_id)
        if not export:
            return {"status": "failed", "message": "Export bulunamadı"}

        export["status"] = "processing"
        export["record_count"] = 1000
        export["file_size"] = 50000
        export["download_url"] = f"/api/export/download/{export_id}"
        export["status"] = "completed"
        export["completed_at"] = datetime.now(UTC).replace(tzinfo=None).isoformat()

        return cast(Dict[str, Any], export)

    def list_exports(
        self, data_type: str | None = None, status: str | None = None
    ) -> List[Dict[str, Any]]:
        """Exportları listele."""
        exports = list(self.exports.values())

        if data_type:
            exports = [e for e in exports if e.get("data_type") == data_type]
        if status:
            exports = [e for e in exports if e.get("status") == status]

        return exports

    def delete_export(self, export_id: str) -> bool:
        """Export sil."""
        if export_id in self.exports:
            del self.exports[export_id]
            return True
        return False


export_service = ExportService()
