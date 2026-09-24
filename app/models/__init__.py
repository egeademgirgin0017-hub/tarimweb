"""MongoDB indexes and collection schemas."""

import logging

from pymongo.errors import PyMongoError

from app.database import db

logger = logging.getLogger(__name__)


def init_db_indexes():
    """Create all required MongoDB indexes.

    Tek kaynak: app.models.indexes.INDEX_DEFINITIONS (owner_id semasina gore).
    Bu fonksiyon idempotent'tir; modul seviyesindeki sozlugu bozmaz.
    """
    from app.models.indexes import init_db_indexes as _init_canonical

    return _init_canonical()


def get_index_stats():
    """Get statistics about all indexes."""
    stats = {}
    for collection_name in db.list_collection_names():
        try:
            collection = db[collection_name]
            index_info = collection.index_information()
            stats[collection_name] = {
                "index_count": len(index_info),
                "indexes": list(index_info.keys()),
            }
        except (PyMongoError, TypeError, ValueError) as exc:
            stats[collection_name] = {"error": str(exc)}
    return stats
