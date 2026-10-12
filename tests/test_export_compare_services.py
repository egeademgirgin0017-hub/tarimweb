"""`app/export/services.py` + `app/compare/services.py` dal kapsam testleri.

Dürüstlük notu: her iki servis de modül seviyesinde örneklenir
(`export_service`, `compare_service`) ancak **üretimde hiçbir route/servisten
import edilmez** — yani bağlı-olmayan (orphan) yardımcı sınıflardır. Yine de
her dal kapsanır ki ileride bağlanırlarsa davranış kanıtlı olsun.

İkisi de saf (DB'siz, bellek içi) sınıflar olduğundan fixture gerekmez.
"""

from app.compare.services import CompareService
from app.export.services import ExportService


class TestExportServiceCreate:
    """create_export — varsayılan alanlar + verilen alanlar."""

    def test_creates_with_defaults(self):
        svc = ExportService()
        export = svc.create_export({})

        assert export["id"] == "1"
        assert export["format"] == "json"  # varsayılan
        assert export["compress"] is False  # varsayılan
        assert export["device_ids"] == []
        assert export["include_fields"] == []
        assert export["filters"] == {}
        assert export["status"] == "pending"
        assert export["record_count"] == 0
        assert export["file_size"] == 0
        assert export["download_url"] is None
        assert export["completed_at"] is None
        assert export["data_type"] is None

    def test_creates_with_all_fields(self):
        svc = ExportService()
        export = svc.create_export(
            {
                "data_type": "sensor_data",
                "format": "csv",
                "date_from": "2024-01-01",
                "date_to": "2024-01-31",
                "device_ids": ["d1", "d2"],
                "farm_id": "f1",
                "field_id": "fld1",
                "include_fields": ["temp"],
                "filters": {"status": "online"},
                "compress": True,
            }
        )

        assert export["data_type"] == "sensor_data"
        assert export["format"] == "csv"
        assert export["date_from"] == "2024-01-01"
        assert export["device_ids"] == ["d1", "d2"]
        assert export["farm_id"] == "f1"
        assert export["field_id"] == "fld1"
        assert export["include_fields"] == ["temp"]
        assert export["filters"] == {"status": "online"}
        assert export["compress"] is True

    def test_ids_increment(self):
        svc = ExportService()
        e1 = svc.create_export({})
        e2 = svc.create_export({})
        assert e1["id"] == "1"
        assert e2["id"] == "2"


class TestExportServiceGet:
    """get_export — var / yok."""

    def test_get_existing(self):
        svc = ExportService()
        created = svc.create_export({"format": "xlsx"})
        assert svc.get_export(created["id"]) is created

    def test_get_missing_returns_none(self):
        svc = ExportService()
        assert svc.get_export("yok") is None


class TestExportServiceProcess:
    """process_export — bulunamadı / başarılı işleme."""

    def test_process_missing_export(self):
        svc = ExportService()
        result = svc.process_export("999")
        assert result == {"status": "failed", "message": "Export bulunamadı"}

    def test_process_completes_export(self):
        svc = ExportService()
        created = svc.create_export({})

        result = svc.process_export(created["id"])

        assert result["status"] == "completed"
        assert result["record_count"] == 1000
        assert result["file_size"] == 50000
        assert result["download_url"] == f"/api/export/download/{created['id']}"
        assert result["completed_at"] is not None


class TestExportServiceList:
    """list_exports — filtreler (data_type / status)."""

    def test_list_all(self):
        svc = ExportService()
        svc.create_export({"data_type": "a"})
        svc.create_export({"data_type": "b"})
        assert len(svc.list_exports()) == 2

    def test_filter_by_data_type(self):
        svc = ExportService()
        svc.create_export({"data_type": "sensor"})
        svc.create_export({"data_type": "other"})
        filtered = svc.list_exports(data_type="sensor")
        assert len(filtered) == 1
        assert filtered[0]["data_type"] == "sensor"

    def test_filter_by_status(self):
        svc = ExportService()
        created = svc.create_export({"data_type": "sensor"})
        svc.process_export(created["id"])  # pending → completed
        svc.create_export({"data_type": "sensor"})  # pending kalır

        completed = svc.list_exports(status="completed")
        assert len(completed) == 1

    def test_filter_by_both(self):
        svc = ExportService()
        created = svc.create_export({"data_type": "sensor"})
        svc.process_export(created["id"])
        # İki filtre birlikte uygulanır.
        both = svc.list_exports(data_type="sensor", status="completed")
        assert len(both) == 1
        # Eşleşmeyen kombinasyon boş.
        assert svc.list_exports(data_type="sensor", status="pending") == []


class TestExportServiceDelete:
    """delete_export — var (True) / yok (False)."""

    def test_delete_existing(self):
        svc = ExportService()
        created = svc.create_export({})
        assert svc.delete_export(created["id"]) is True
        assert svc.get_export(created["id"]) is None

    def test_delete_missing(self):
        svc = ExportService()
        assert svc.delete_export("yok") is False


class TestCompareServiceDevices:
    """compare_devices — döngü + sabit metrik sonuçları."""

    def test_compare_multiple_devices(self):
        svc = CompareService()
        result = svc.compare_devices(["d1", "d2"], ["soil_moisture"], "24h")

        assert len(result["results"]) == 2
        assert result["period"] == "24h"
        assert result["generated_at"] == "2024-01-01T00:00:00Z"

        first = result["results"][0]
        assert first["device_id"] == "d1"
        assert first["device_name"] == "Cihaz d1"
        assert first["avg_soil_moisture"] == 45.0
        assert first["avg_temperature"] == 25.0
        assert first["avg_humidity"] == 60.0
        assert first["min_value"] == 10.0
        assert first["max_value"] == 90.0
        assert first["readings_count"] == 100

    def test_compare_empty_device_list(self):
        svc = CompareService()
        result = svc.compare_devices([], [], "1h")
        assert result["results"] == []
        assert result["period"] == "1h"

    def test_compare_single_device(self):
        svc = CompareService()
        result = svc.compare_devices(["only"], ["temp"], "7d")
        assert len(result["results"]) == 1
        assert result["results"][0]["device_name"] == "Cihaz only"


class TestCompareServiceFields:
    """compare_fields — şablon boş sonuç."""

    def test_returns_empty_results_with_period(self):
        svc = CompareService()
        result = svc.compare_fields(["f1", "f2"], ["yield"], "30d")
        assert result["results"] == []
        assert result["period"] == "30d"
        assert result["generated_at"] == "2024-01-01T00:00:00Z"


class TestCompareServiceTimePeriods:
    """compare_time_periods — iki dönem karşılaştırma iskeleti."""

    def test_returns_period_placeholders(self):
        svc = CompareService()
        result = svc.compare_time_periods("d1", "24h", "7d")

        assert result["device_id"] == "d1"
        assert result["period1"] == "24h"
        assert result["period2"] == "7d"
        assert result["comparison"] == {}
