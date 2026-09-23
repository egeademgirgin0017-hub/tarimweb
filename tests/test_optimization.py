"""
Database optimization tests - mevcut QueryOptimizer API'sine göre.
"""

from unittest.mock import MagicMock

from bson import ObjectId

from app.services.optimization import QueryOptimizer
from app.services.optimization import timed_query


class TestPagination:
    """Test pagination utilities"""

    def test_paginate(self):
        items = [{"_id": ObjectId(), "name": f"item_{i}"} for i in range(20)]

        mock_cursor = MagicMock()
        mock_cursor.sort.return_value = mock_cursor
        mock_cursor.skip.return_value = mock_cursor
        mock_cursor.limit.return_value = mock_cursor
        mock_cursor.__iter__ = MagicMock(return_value=iter(items))

        mock_collection = MagicMock()
        mock_collection.find.return_value = mock_cursor
        mock_collection.count_documents.return_value = 50

        result = QueryOptimizer.paginate(
            mock_collection, {"user_id": "abc"}, page=2, per_page=20
        )

        assert result["pagination"]["page"] == 2
        assert result["pagination"]["total"] == 50
        assert result["pagination"]["pages"] == 3
        assert result["pagination"]["has_next"] is True
        assert result["pagination"]["has_prev"] is True
        assert len(result["items"]) == 20

    def test_paginate_first_page_no_prev(self):
        items = [{"_id": ObjectId()} for _ in range(10)]

        mock_cursor = MagicMock()
        mock_cursor.sort.return_value = mock_cursor
        mock_cursor.skip.return_value = mock_cursor
        mock_cursor.limit.return_value = mock_cursor
        mock_cursor.__iter__ = MagicMock(return_value=iter(items))

        mock_collection = MagicMock()
        mock_collection.find.return_value = mock_cursor
        mock_collection.count_documents.return_value = 10

        result = QueryOptimizer.paginate(mock_collection, {}, page=1, per_page=20)
        assert result["pagination"]["has_prev"] is False
        assert result["pagination"]["has_next"] is False

    def test_paginate_last_page_no_next(self):
        mock_cursor = MagicMock()
        mock_cursor.sort.return_value = mock_cursor
        mock_cursor.skip.return_value = mock_cursor
        mock_cursor.limit.return_value = mock_cursor
        mock_cursor.__iter__ = MagicMock(
            return_value=iter(ObjectId() for _ in range(5))
        )

        mock_collection = MagicMock()
        mock_collection.find.return_value = mock_cursor
        mock_collection.count_documents.return_value = 5

        result = QueryOptimizer.paginate(mock_collection, {}, page=1, per_page=10)
        assert result["pagination"]["total"] == 5
        assert result["pagination"]["pages"] == 1


class TestBatchOperations:
    """Test batch operations"""

    def test_bulk_upsert(self):
        mock_bulk_result = MagicMock()
        mock_bulk_result.matched_count = 2
        mock_bulk_result.modified_count = 2
        mock_bulk_result.upserted_count = 3

        mock_collection = MagicMock()
        mock_collection.bulk_write.return_value = mock_bulk_result

        documents = [{"_id": i, "name": f"doc_{i}"} for i in range(5)]
        result = QueryOptimizer.bulk_upsert(mock_collection, documents, "_id")

        assert result["matched"] == 2
        assert result["modified"] == 2
        assert result["upserted"] == 3
        mock_collection.bulk_write.assert_called_once()

    def test_bulk_upsert_empty(self):
        mock_collection = MagicMock()
        result = QueryOptimizer.bulk_upsert(mock_collection, [], "_id")
        assert result == {"matched": 0, "modified": 0, "upserted": 0}
        mock_collection.bulk_write.assert_not_called()

    def test_bulk_upsert_missing_keys(self):
        """key_field değeri olmayan dokümanlar işleme alınmaz (bulk_write çağrılmaz)."""
        mock_collection = MagicMock()
        documents = [{"name": "no_key1"}, {"name": "no_key2"}]
        result = QueryOptimizer.bulk_upsert(mock_collection, documents, "_id")
        assert result == {"matched": 0, "modified": 0, "upserted": 0}
        mock_collection.bulk_write.assert_not_called()


class TestTimedQuery:
    """Test timed_query decorator"""

    def test_timed_query_calls_function(self):
        calls = []

        @timed_query("users", "find")
        def my_func(x):
            calls.append(x)
            return x * 2

        result = my_func(5)
        assert result == 10
        assert calls == [5]
