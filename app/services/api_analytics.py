"""
API Analytics - Track API usage patterns, latency, and error rates.
"""

import logging
import time
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import Optional

from pymongo.errors import PyMongoError

from app.database import db

logger = logging.getLogger(__name__)


class APIAnalytics:
    """Track and analyze API usage patterns."""

    @staticmethod
    def record_request(
        endpoint: str,
        method: str,
        status_code: int,
        duration_ms: float,
        user_id: Optional[str] = None,
    ):
        """Record an API request for analytics."""
        try:
            db.api_logs.insert_one(
                {
                    "endpoint": endpoint,
                    "method": method,
                    "status_code": status_code,
                    "duration_ms": round(duration_ms, 2),
                    "user_id": user_id,
                    "timestamp": datetime.now(UTC).replace(tzinfo=None),
                }
            )
        except (PyMongoError, TypeError, ValueError) as exc:
            logger.debug("API analytics recording failed: %s", exc)

    @staticmethod
    def get_usage_stats(hours: int = 24) -> dict:
        """Get API usage statistics."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        pipeline = [
            {"$match": {"timestamp": {"$gte": cutoff}}},
            {
                "$group": {
                    "_id": {
                        "endpoint": "$endpoint",
                        "method": "$method",
                    },
                    "count": {"$sum": 1},
                    "avg_duration_ms": {"$avg": "$duration_ms"},
                    "error_count": {
                        "$sum": {"$cond": [{"$gte": ["$status_code", 400]}, 1, 0]}
                    },
                }
            },
        ]

        stats = list(db.api_logs.aggregate(pipeline))

        return {
            "period_hours": hours,
            "endpoints": [
                {
                    "endpoint": s["_id"]["endpoint"],
                    "method": s["_id"]["method"],
                    "requests": s["count"],
                    "avg_duration_ms": round(s["avg_duration_ms"], 2),
                    "error_count": s["error_count"],
                    "error_rate": (
                        round(s["error_count"] / s["count"] * 100, 2)
                        if s["count"] > 0
                        else 0
                    ),
                }
                for s in stats
            ],
        }

    @staticmethod
    def get_slow_endpoints(threshold_ms: float = 1000, hours: int = 24) -> list:
        """Find endpoints that are slower than threshold."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        pipeline = [
            {
                "$match": {
                    "timestamp": {"$gte": cutoff},
                    "duration_ms": {"$gte": threshold_ms},
                }
            },
            {
                "$group": {
                    "_id": "$endpoint",
                    "avg_duration_ms": {"$avg": "$duration_ms"},
                    "max_duration_ms": {"$max": "$duration_ms"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"avg_duration_ms": -1}},
            {"$limit": 10},
        ]

        return list(db.api_logs.aggregate(pipeline))

    @staticmethod
    def get_error_summary(hours: int = 24) -> dict:
        """Get error rate summary."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)

        pipeline = [
            {"$match": {"timestamp": {"$gte": cutoff}, "status_code": {"$gte": 400}}},
            {
                "$group": {
                    "_id": "$status_code",
                    "count": {"$sum": 1},
                    "endpoints": {"$addToSet": "$endpoint"},
                }
            },
        ]

        errors = list(db.api_logs.aggregate(pipeline))

        total_requests = db.api_logs.count_documents({"timestamp": {"$gte": cutoff}})
        total_errors = sum(e["count"] for e in errors)

        return {
            "period_hours": hours,
            "total_requests": total_requests,
            "total_errors": total_errors,
            "error_rate": (
                round(total_errors / total_requests * 100, 2)
                if total_requests > 0
                else 0
            ),
            "by_status_code": {
                str(e["_id"]): {
                    "count": e["count"],
                    "endpoints": list(e["endpoints"]),
                }
                for e in errors
            },
        }

    @staticmethod
    def trim_old_logs(days: int = 30):
        """Remove API logs older than specified days."""
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
        result = db.api_logs.delete_many({"timestamp": {"$lt": cutoff}})
        logger.info(
            f"Trimmed {result.deleted_count} API analytics logs (older than {days} days)"
        )
        return result.deleted_count


class APIMiddleware:
    """Flask middleware for automatic API analytics."""

    def __init__(self, app=None):
        self.app = app
        if app:
            self.init_app(app)

    def init_app(self, app):
        """Initialize middleware with Flask app."""

        @app.before_request
        def start_timer():
            from flask import g

            g._start_time = time.time()

        @app.after_request
        def log_request(response):
            from flask import g
            from flask import request

            if hasattr(g, "_start_time"):
                duration_ms = (time.time() - g._start_time) * 1000

                # Skip static files and health checks
                if (
                    not request.path.startswith("/static/")
                    and request.path != "/health"
                ):
                    from flask_login import current_user

                    user_id = (
                        str(current_user.get("_id"))
                        if hasattr(current_user, "get")
                        else None
                    )

                    APIAnalytics.record_request(
                        endpoint=request.endpoint or request.path,
                        method=request.method,
                        status_code=response.status_code,
                        duration_ms=duration_ms,
                        user_id=user_id,
                    )

            return response
