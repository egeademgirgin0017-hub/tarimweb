"""
Arama Servisi
=============
"""


class SearchService:
    """Arama işlemlerini yöneten servis."""

    def __init__(self):
        self.index = {}

    def search(
        self, query: str, search_type: str = "all", limit: int = 20, offset: int = 0
    ) -> dict:
        """
        Arama gerçekleştir.

        Args:
            query: Arama sorgusu
            search_type: Arama türü (all, devices, farms, fields, sensors, users, crops)
            limit: Maksimum sonuç sayısı
            offset: Başlangıç offset'i

        Returns:
            Arama sonuçları
        """
        return {
            "query": query,
            "results": [],
            "total": 0,
            "limit": limit,
            "offset": offset,
            "took_ms": 0,
        }

    def suggest(self, query: str) -> list:
        """Arama önerileri getir."""
        if not query or len(query) < 2:
            return []

        return [
            {"text": f"{query} cihazları", "type": "device"},
            {"text": f"{query} çiftlikleri", "type": "farm"},
        ]

    def index_item(
        self,
        item_id: str,
        item_type: str,
        title: str,
        description: str = "",
        metadata: dict | None = None,
    ):
        """Öğeyi indekse ekle."""
        self.index[item_id] = {
            "type": item_type,
            "title": title,
            "description": description,
            "metadata": metadata or {},
        }

    def remove_from_index(self, item_id: str):
        """Öğeyi indexten kaldır."""
        self.index.pop(item_id, None)

    def clear_index(self):
        """İndeksi temizle."""
        self.index.clear()


search_service = SearchService()
