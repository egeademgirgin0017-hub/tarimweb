#!/usr/bin/env python3
"""
Database optimization script.
Creates indexes, analyzes queries, and provides optimization recommendations.
"""
import sys
import os
import logging
from datetime import datetime, timedelta

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def create_indexes():
    """Create all database indexes."""
    from app.models import init_db_indexes
    
    logger.info("MongoDB indeksleri olusturuluyor...")
    count = init_db_indexes()
    logger.info("%s indeks olusturuldu/kontrol edildi", count)


def analyze_collections():
    """Analyze collection statistics."""
    from app.models import get_collection_stats
    
    logger.info("Koleksiyon istatistikleri analiz ediliyor...")
    stats = get_collection_stats()
    
    for collection_name, coll_stats in stats.items():
        if "error" in coll_stats:
            logger.warning("%s: Hata - %s", collection_name, coll_stats["error"])
        else:
            size_mb = coll_stats["size_bytes"] / (1024 * 1024)
            logger.info(
                "%s: %d dokuman, %.2f MB, %d indeks (%.2f MB)",
                collection_name,
                coll_stats["document_count"],
                size_mb,
                coll_stats["index_count"],
                coll_stats["total_index_size"] / (1024 * 1024),
            )


def find_slow_queries():
    """Find slow queries from profiler."""
    from app.database import db
    from app.services.optimization import QueryOptimizer
    
    logger.info("Yavas sorgular analiz ediliyor...")
    slow_queries = QueryOptimizer.get_slow_queries(db, threshold_ms=100)
    
    if not slow_queries:
        logger.info("Yavas sorgu bulunamadi")
        return
    
    for query in slow_queries[:5]:
        logger.warning(
            "Yavas sorgu: %s ms - %s",
            query.get("millis", "?"),
            query.get("ns", "?"),
        )


def cleanup_expired_data():
    """Clean up expired data."""
    from app.database import db
    from datetime import UTC
    
    logger.info="Suresi dolmus veriler temizleniyor..."
    
    now = datetime.now(UTC).replace(tzinfo=None)
    
    # Clean expired email tokens
    result = db.email_tokens.delete_many({"expires_at": {"$lt": now}})
    logger.info("Suresi dolmus e-posta tokenleri: %d silindi", result.deleted_count)
    
    # Clean expired revoked tokens
    result = db.revoked_tokens.delete_many({"expires_at": {"$lt": now}})
    logger.info("Suresi dolmus iptal edilmis tokenler: %d silindi", result.deleted_count)
    
    # Clean old notifications (older than 90 days)
    cutoff = now - timedelta(days=90)
    result = db.notifications.delete_many({"created_at": {"$lt": cutoff}})
    logger.info("Eski bildirimler: %d silindi", result.deleted_count)


def reindex_collections():
    """Rebuild all indexes."""
    from app.database import db
    from app.models import COLLECTIONS
    
    logger.info("Indeksler yeniden olusturuluyor...")
    
    for collection_name in COLLECTIONS:
        try:
            db[collection_name].reindex()
            logger.info("%s: Indeksler yeniden olusturuldu", collection_name)
        except Exception as e:
            logger.error("%s: Indeks olusturma hatasi - %s", collection_name, e)


def main():
    """Main optimization routine."""
    logger.info("=== Veritabanı optimizasyonu baslatildi ===")
    
    create_indexes()
    analyze_collections()
    find_slow_queries()
    cleanup_expired_data()
    
    logger.info("=== Veritabanı optimizasyonu tamamlandi ===")


if __name__ == "__main__":
    main()
