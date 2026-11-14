#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys

sys.path.insert(0, ".")

# Read existing file
with open("tests/test_coverage_zero_full.py", "r", encoding="utf-8") as f:
    content = f.read()

# New test class to insert before TestTimedQuery
new_class = """

# ═══ app.services.optimization ═══

class TestQueryOptimizer:
    def test_paginate_empty(self, mongodb):
        from app.services.optimization import QueryOptimizer
        result = QueryOptimizer.paginate(mongodb.test_collection, {}, page=1, per_page=10)
        assert result['items'] == []
        assert result['pagination']['has_prev'] is False
        assert result['pagination']['has_next'] is False

    def test_paginate_with_items(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.test_collection.insert_many([{'_id': i, 'data': f'item_{i}'} for i in range(5)])
        result = QueryOptimizer.paginate(mongodb.test_collection, {}, page=1, per_page=10)
        assert len(result['items']) == 5
        assert result['pagination']['has_prev'] is False
        assert result['pagination']['has_next'] is False

    def test_paginate_page2_skip(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.test_collection.insert_many([{'_id': i, 'data': f'item_{i}'} for i in range(25)])
        result = QueryOptimizer.paginate(mongodb.test_collection, {}, page=2, per_page=10)
        assert len(result['items']) == 10
        assert result['pagination']['has_prev'] is True
        assert result['pagination']['has_next'] is True

    def test_bulk_upsert_empty(self, mongodb):
        from app.services.optimization import QueryOptimizer
        result = QueryOptimizer.bulk_upsert(mongodb.test_collection, [])
        assert result == {'matched': 0, 'modified': 0, 'upserted': 0}

    def test_bulk_upsert_normal(self, mongodb):
        from app.services.optimization import QueryOptimizer
        docs = [{'_id': i, 'name': f'test_{i}'} for i in range(3)]
        result = QueryOptimizer.bulk_upsert(mongodb.test_collection, docs)
        assert result['upserted'] > 0 or result['modified'] > 0

    def test_search_text_with_user(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.test_collection.insert_one({'name': 'test', 'description': 'desc', 'user_id': 'user1'})
        results = QueryOptimizer.search_text(mongodb.test_collection, 'test', user_id='user1')
        assert len(results) >= 1

    def test_search_text_without_user(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.test_collection.insert_one({'name': 'test', 'description': 'desc'})
        results = QueryOptimizer.search_text(mongodb.test_collection, 'test')
        assert len(results) >= 1

    def test_aggregate_time_series_hour(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.sensor_readings.insert_many([
            {'field_id': 'f1', 'metric': 'temp', 'timestamp': __import__('datetime').datetime(2024, 1, 1, 10, 0), 'value': 25},
            {'field_id': 'f1', 'metric': 'temp', 'timestamp': __import__('datetime').datetime(2024, 1, 1, 10, 30), 'value': 28},
        ])
        result = QueryOptimizer.aggregate_time_series(
            mongodb.sensor_readings, 'f1', 'temp',
            '2024-01-01T00:00:00', '2024-01-01T12:00:00', 'hour'
        )
        assert len(result) > 0

    def test_aggregate_time_series_day(self, mongodb):
        from app.services.optimization import QueryOptimizer
        mongodb.sensor_readings.insert_many([
            {'field_id': 'f1', 'metric': 'temp', 'timestamp': __import__('datetime').datetime(2024, 1, 1, 10, 0), 'value': 25},
        ])
        result = QueryOptimizer.aggregate_time_series(
            mongodb.sensor_readings, 'f1', 'temp',
            '2024-01-01T00:00:00', '2024-01-02T00:00:00', 'day'
        )
        assert len(result) > 0


"""

# Insert before TestTimedQuery
marker = "class TestTimedQuery:"
idx = content.find(marker)
if idx >= 0:
    new_content = content[:idx] + new_class + content[idx:]
    with open("tests/test_coverage_zero_full.py", "w", encoding="utf-8") as f:
        f.write(new_content)
    print("Inserted successfully at position", idx)
else:
    print("Marker not found, appending at end")
    with open("tests/test_coverage_zero_full.py", "a", encoding="utf-8") as f:
        f.write(new_class)
    print("Appended")
