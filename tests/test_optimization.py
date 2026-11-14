"""Tests for QueryOptimizer class in app/services/optimization.py"""

"""Database optimization tests - QueryOptimizer API tests"""

from unittest.mock import MagicMock
from unittest.mock import patch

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

    @patch("app.services.monitoring.metrics")
    def test_timed_query_decorator_no_metrics(self, mock_metrics):
        """Test timed query decorator when metrics are disabled."""
        mock_metrics._enabled = False

        @timed_query("users", "find")
        def my_func(x):
            return x * 2

        result = my_func(5)
        assert result == 10
        mock_metrics.increment.assert_not_called()

    @patch("app.services.monitoring.metrics")
    def test_timed_query_decorator_zero_duration(self, mock_metrics):
        """Test timed query decorator with zero duration."""
        mock_metrics._enabled = True

        @timed_query("users", "find")
        def my_func(x):
            return x * 2

        result = my_func(5)
        assert result == 10
        # Should still call increment even with zero duration
        mock_metrics.increment.assert_called_once()


class TestQueryOptimizerGetUserEntities:
    """Tests for QueryOptimizer.get_user_entities method."""

    def test_get_user_entities_basic(self):
        """Test basic user entities retrieval with pagination."""
        mock_collection = MagicMock()
        mock_collection.count_documents.return_value = 3

        result = QueryOptimizer.get_user_entities(
            mock_collection,
            user_id="user_123",
            entity_type="sensor",
        )

        mock_collection.find.assert_called_once()
        # find is called with positional args: collection.find(query, projection)
        call_args = mock_collection.find.call_args
        query = call_args[0][0]  # first positional arg is the query
        assert query["user_id"] == "user_123"
        assert query["type"] == "sensor"

    def test_get_user_entities_with_additional_query(self):
        """Test user entities with additional query filter."""
        mock_collection = MagicMock()
        mock_collection.count_documents.return_value = 1

        result = QueryOptimizer.get_user_entities(
            mock_collection,
            user_id="user_123",
            additional_query={"status": "active"},
        )

        mock_collection.find.assert_called_once()
        call_args = mock_collection.find.call_args
        query = call_args[0][0]  # first positional arg is the query
        assert query["user_id"] == "user_123"
        assert query["status"] == "active"

    def test_get_user_entities_pagination(self):
        """Test user entities with pagination."""
        mock_collection = MagicMock()
        mock_collection.count_documents.return_value = 5

        result = QueryOptimizer.get_user_entities(
            mock_collection,
            user_id="user_123",
            page=2,
            per_page=10,
        )

        assert result["pagination"]["page"] == 2
        assert result["pagination"]["per_page"] == 10


class TestQueryOptimizerSearchText:
    """Tests for QueryOptimizer.search_text method."""

    def test_search_text_basic(self):
        """Test basic full-text search."""
        mock_collection = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__iter__ = MagicMock(
            return_value=iter(
                [
                    {"_id": 1, "name": "Test Item", "score": {"$meta": "textScore"}},
                ]
            )
        )
        # Set up the sort().limit() chain to return a cursor with __iter__
        mock_cursor.sort.return_value = mock_cursor
        mock_cursor.limit.return_value = mock_cursor
        mock_collection.find.return_value = mock_cursor

        result = QueryOptimizer.search_text(
            mock_collection,
            search_term="test",
            user_id="user_123",
        )

        assert len(result) == 1
        mock_collection.find.assert_called_once()
        # find is called with positional args
        call_args = mock_collection.find.call_args
        query = call_args[0][0]
        assert "$text" in query
        assert "$search" in query["$text"]
        assert query["user_id"] == "user_123"

    def test_search_text_default_fields(self):
        """Test search text with default fields."""
        mock_collection = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__iter__ = MagicMock(return_value=iter([]))
        # Set up the sort().limit() chain to return a cursor with __iter__
        mock_cursor.sort.return_value = mock_cursor
        mock_cursor.limit.return_value = mock_cursor
        mock_collection.find.return_value = mock_cursor

        result = QueryOptimizer.search_text(
            mock_collection,
            search_term="test",
        )

        mock_collection.find.assert_called_once()
        call_args = mock_collection.find.call_args
        query = call_args[0][0]
        assert "$text" in query


class TestQueryOptimizerAggregateTimeSeries:
    """Tests for QueryOptimizer.aggregate_time_series method."""

    def test_aggregate_time_series_basic(self):
        """Test basic time series aggregation."""
        mock_collection = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__iter__ = MagicMock(
            return_value=iter(
                [
                    {
                        "_id": 1609459200000,
                        "avg_value": 25.5,
                        "min_value": 20.0,
                        "max_value": 30.0,
                        "count": 10,
                    }
                ]
            )
        )
        mock_collection.aggregate.return_value = mock_cursor

        result = QueryOptimizer.aggregate_time_series(
            mock_collection,
            field_id="sensor_1",
            metric="temperature",
            start_date="2024-01-01T00:00:00",
            end_date="2024-01-02T00:00:00",
        )

        assert len(result) == 1
        mock_collection.aggregate.assert_called_once()
        pipeline = mock_collection.aggregate.call_args[0][0]
        assert pipeline[0]["$match"]["field_id"] == "sensor_1"
        assert pipeline[0]["$match"]["metric"] == "temperature"

    def test_aggregate_time_series_with_interval(self):
        """Test time series aggregation with day interval."""
        mock_collection = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__iter__ = MagicMock(
            return_value=iter(
                [
                    {
                        "_id": 1609459200000,
                        "avg_value": 25.5,
                        "count": 10,
                    }
                ]
            )
        )
        mock_collection.aggregate.return_value = mock_cursor

        result = QueryOptimizer.aggregate_time_series(
            mock_collection,
            field_id="sensor_1",
            metric="temperature",
            start_date="2024-01-01T00:00:00",
            end_date="2024-01-02T00:00:00",
            interval="day",
        )

        assert len(result) == 1
        mock_collection.aggregate.assert_called_once()
