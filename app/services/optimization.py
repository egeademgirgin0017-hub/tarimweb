"""Database query optimization utilities."""

import logging
from functools import wraps
from typing import Any
from typing import List
from typing import Optional
from datetime import datetime

from pymongo import UpdateOne

logger = logging.getLogger(__name__)


class QueryOptimizer:
    """Optimized MongoDB query helpers."""

    @staticmethod
    def paginate(
        collection,
        query: dict,
        page: int = 1,
        per_page: int = 20,
        sort_by: str = "_id",
        sort_order: int = -1,
        projection: Optional[dict] = None,
    ) -> dict:
        """Cursor-based pagination with metadata."""
        skip = (page - 1) * per_page

        cursor = collection.find(query, projection)
        total = collection.count_documents(query)

        cursor = cursor.sort(sort_by, sort_order).skip(skip).limit(per_page)

        items = list(cursor)

        return {
            "items": items,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": (total + per_page - 1) // per_page,
                "has_next": page * per_page < total,
                "has_prev": page > 1,
            },
        }

    @staticmethod
    def bulk_upsert(collection, documents: List[dict], key_field: str = "_id") -> dict:
        """Perform bulk upsert operations."""
        if not documents:
            return {"matched": 0, "modified": 0, "upserted": 0}

        operations = []
        for doc in documents:
            key_value = doc.get(key_field)
            if key_value:
                operations.append(
                    UpdateOne({key_field: key_value}, {"$set": doc}, upsert=True)
                )

        if not operations:
            return {"matched": 0, "modified": 0, "upserted": 0}

        result = collection.bulk_write(operations, ordered=False)
        return {
            "matched": result.matched_count,
            "modified": result.modified_count,
            "upserted": result.upserted_count,
        }

    @staticmethod
    def get_user_entities(
        collection,
        user_id: str,
        entity_type: str | None = None,
        page: int = 1,
        per_page: int = 20,
        additional_query: dict | None = None,
    ) -> dict:
        """Get all entities belonging to a user with pagination."""
        query = {"user_id": user_id}
        if entity_type:
            query["type"] = entity_type
        if additional_query:
            query.update(additional_query)

        return QueryOptimizer.paginate(
            collection, query, page, per_page, sort_by="created_at", sort_order=-1
        )

    @staticmethod
    def search_text(
        collection,
        search_term: str,
        user_id: str | None = None,
        fields: List[str] | None = None,
        limit: int = 20,
    ) -> List[dict]:
        """Full-text search with optional user filter."""
        if fields is None:
            fields = ["name", "description"]

        query: dict[str, Any] = {"$text": {"$search": search_term}}
        if user_id:
            query["user_id"] = user_id

        projection = {"score": {"$meta": "textScore"}}

        cursor = collection.find(query, projection)
        cursor = cursor.sort([("score", {"$meta": "textScore"})]).limit(limit)

        return list(cursor)

    @staticmethod
    def aggregate_time_series(
        collection,
        field_id: str,
        metric: str,
        start_date: str | datetime,
        end_date: str | datetime,
        interval: str = "hour",
    ) -> List[dict]:
        """Aggregate sensor data by time interval."""
        interval_ms = {"minute": 60000, "hour": 3600000, "day": 86400000}.get(
            interval, 3600000
        )

        # Convert string dates to datetime objects if needed
        if isinstance(start_date, str):
            start_date = datetime.strptime(start_date, "%Y-%m-%dT%H:%M:%S")
        if isinstance(end_date, str):
            end_date = datetime.strptime(end_date, "%Y-%m-%dT%H:%M:%S")

        pipeline = [
            {
                "$match": {
                    "field_id": field_id,
                    "metric": metric,
                    "timestamp": {"$gte": start_date, "$lte": end_date},
                }
            },
            {
                "$group": {
                    "_id": {
                        "$subtract": [
                            {"$toLong": "$timestamp"},
                            {"$mod": [{"$toLong": "$timestamp"}, interval_ms]},
                        ]
                    },
                    "avg_value": {"$avg": "$value"},
                    "min_value": {"$min": "$value"},
                    "max_value": {"$max": "$value"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]

        return list(collection.aggregate(pipeline))


def timed_query(collection_name: str, operation: str):
    """Decorator to time database queries."""

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            import time

            from app.services.monitoring import metrics

            start = time.time()
            try:
                result = f(*args, **kwargs)
                return result
            finally:
                duration = time.time() - start
                if metrics._enabled:
                    metrics.increment(
                        "db_query_duration_seconds",
                        labels={"collection": collection_name, "operation": operation},
                    )

        return wrapper

    return decorator
