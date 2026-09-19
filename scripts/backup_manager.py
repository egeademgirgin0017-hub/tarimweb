#!/usr/bin/env python
"""
Veritabanı yedekleme otomasyonu (APScheduler entegrasyonu).
Projeye entegre edilir: app/core/scheduler.py
"""

import os
import subprocess
import gzip
import shutil
from datetime import datetime, timedelta
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class BackupManager:
    """MongoDB ve Redis veritabanlarını yedekler."""
    
    BACKUP_DIR = Path("backups")
    MONGO_BACKUP_DIR = BACKUP_DIR / "mongo"
    REDIS_BACKUP_DIR = BACKUP_DIR / "redis"
    RETENTION_DAYS = 30
    
    @classmethod
    def init_dirs(cls):
        """Yedekleme dizinlerini oluştur."""
        cls.MONGO_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        cls.REDIS_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def backup_mongodb(cls):
        """MongoDB veritabanını yedekle."""
        try:
            cls.init_dirs()
            
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
            db_name = os.getenv("MONGO_DB_NAME", "tarim_web")
            
            dump_dir = cls.MONGO_BACKUP_DIR / f"dump_{timestamp}"
            archive_path = cls.MONGO_BACKUP_DIR / f"mongo_{timestamp}.tar.gz"
            
            # MongoDB dump yap
            cmd = [
                "mongodump",
                f"--uri={mongo_uri}",
                f"--db={db_name}",
                f"--out={dump_dir}"
            ]
            
            logger.info(f"🔄 Starting MongoDB backup: {timestamp}")
            subprocess.run(cmd, check=True, capture_output=True)
            
            # Zip'le
            with gzip.open(archive_path, 'wb') as f_out:
                with open(dump_dir, 'rb') as f_in:
                    shutil.copyfileobj(f_in, f_out)
            
            # Temp dump dir'i sil
            shutil.rmtree(dump_dir, ignore_errors=True)
            
            size_mb = archive_path.stat().st_size / (1024 * 1024)
            logger.info(f"✅ MongoDB backup completed: {archive_path} ({size_mb:.2f} MB)")
            
            # Eski yedekleri sil
            cls._cleanup_old_backups(cls.MONGO_BACKUP_DIR)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ MongoDB backup failed: {e}")
            return False
    
    @classmethod
    def backup_redis(cls):
        """Redis veritabanını yedekle (BGSAVE)."""
        try:
            cls.init_dirs()
            
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
            redis_password = os.getenv("REDIS_PASSWORD", None)
            
            # Redis BGSAVE komutunu çalıştır
            cmd = ["redis-cli"]
            
            # Password varsa ekle
            if redis_password:
                cmd.extend(["-a", redis_password])
            
            # URL'den host:port çıkar
            if "://" in redis_url:
                connection = redis_url.split("://")[1].split("/")[0]
                if ":" in connection:
                    host, port = connection.rsplit(":", 1)
                    cmd.extend(["-h", host, "-p", port])
            
            cmd.append("BGSAVE")
            
            logger.info(f"🔄 Starting Redis background save: {timestamp}")
            subprocess.run(cmd, check=True, capture_output=True)
            
            # Redis dump file'ı (genelde /data/dump.rdb) yedekleme dizinine kopyala
            # Not: Docker'da /data/dump.rdb, host'ta bulunması gerekir
            redis_dump = Path("/data/dump.rdb")
            if redis_dump.exists():
                backup_file = cls.REDIS_BACKUP_DIR / f"redis_{timestamp}.rdb"
                shutil.copy2(redis_dump, backup_file)
                logger.info(f"✅ Redis backup completed: {backup_file}")
            else:
                logger.warning("⚠️  Redis dump file not found (normal if using Docker volume)")
            
            # Eski yedekleri sil
            cls._cleanup_old_backups(cls.REDIS_BACKUP_DIR)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Redis backup failed: {e}")
            return False
    
    @classmethod
    def backup_all(cls):
        """Tüm veritabanlarını yedekle."""
        logger.info("=" * 60)
        logger.info("🔄 Starting backup cycle...")
        
        mongo_ok = cls.backup_mongodb()
        redis_ok = cls.backup_redis()
        
        logger.info("=" * 60)
        if mongo_ok and redis_ok:
            logger.info("✅ Backup cycle completed successfully")
        else:
            logger.warning("⚠️  Backup cycle completed with errors")
    
    @classmethod
    def _cleanup_old_backups(cls, backup_dir):
        """Belirtilen gün sayısından eski yedekleri sil."""
        cutoff_date = datetime.utcnow() - timedelta(days=cls.RETENTION_DAYS)
        
        for backup_file in backup_dir.glob("*"):
            if backup_file.is_file():
                file_time = datetime.fromtimestamp(backup_file.stat().st_mtime)
                if file_time < cutoff_date:
                    backup_file.unlink()
                    logger.info(f"🗑️  Deleted old backup: {backup_file}")
    
    @classmethod
    def restore_mongodb(cls, backup_filename):
        """MongoDB yedeklemesinden geri yükle."""
        try:
            archive_path = cls.MONGO_BACKUP_DIR / backup_filename
            if not archive_path.exists():
                raise FileNotFoundError(f"Backup file not found: {archive_path}")
            
            mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
            db_name = os.getenv("MONGO_DB_NAME", "tarim_web")
            
            # Zip'i aç
            extract_dir = cls.MONGO_BACKUP_DIR / "restore_temp"
            extract_dir.mkdir(exist_ok=True)
            
            with gzip.open(archive_path, 'rb') as f_in:
                with open(extract_dir / "dump.tar", 'wb') as f_out:
                    shutil.copyfileobj(f_in, f_out)
            
            # Restore yap
            cmd = [
                "mongorestore",
                f"--uri={mongo_uri}",
                f"--db={db_name}",
                "--drop",
                str(extract_dir / "dump" / db_name)
            ]
            
            logger.info(f"🔄 Restoring MongoDB from: {backup_filename}")
            subprocess.run(cmd, check=True, capture_output=True)
            
            # Temp dir'i sil
            shutil.rmtree(extract_dir, ignore_errors=True)
            
            logger.info("✅ MongoDB restore completed")
            return True
            
        except Exception as e:
            logger.error(f"❌ MongoDB restore failed: {e}")
            return False


if __name__ == "__main__":
    # Test: python scripts/backup.py
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )
    
    BackupManager.backup_all()
