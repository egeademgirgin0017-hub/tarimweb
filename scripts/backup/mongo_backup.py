#!/usr/bin/env python3
"""MongoDB backup script - Günlük otomatik yedekleme.

Kullanım:
    python scripts/backup/mongo_backup.py
    
Cron örneği (her gün saat 03:00):
    0 3 * * * cd /app && python scripts/backup/mongo_backup.py >> /var/log/mongo_backup.log 2>&1
"""
import os
import sys
import subprocess
import gzip
import shutil
from datetime import datetime, timedelta
from pathlib import Path

# Proje kökünü path'e ekle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app.core.config import Config


BACKUP_DIR = Path(os.getenv("BACKUP_DIR", "/app/backups"))
RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "30"))


def create_backup():
    """MongoDB backup oluştur."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"mongo_backup_{timestamp}"
    backup_path = BACKUP_DIR / backup_name
    
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    
    print(f"[{datetime.now()}] Backup başlatılıyor: {backup_name}")
    
    try:
        # mongodump komutu
        cmd = [
            "mongodump",
            "--uri", Config.MONGO_URI,
            "--db", Config.MONGO_DB_NAME,
            "--out", str(backup_path),
            "--gzip"
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300  # 5 dakika timeout
        )
        
        if result.returncode != 0:
            print(f"HATA: mongodump başarısız: {result.stderr}")
            return False
        
        # Backup'ı sıkıştır
        archive_path = backup_path.with_suffix(".tar.gz")
        with open(archive_path, "wb") as f:
            subprocess.run(
                ["tar", "-czf", "-", "-C", str(backup_path.parent), backup_name],
                stdout=f,
                check=True
            )
        
        # Geçici dizini sil
        shutil.rmtree(backup_path)
        
        # Boyut bilgisi
        size_mb = archive_path.stat().st_size / (1024 * 1024)
        print(f"[{datetime.now()}] Backup tamamlandı: {archive_path.name} ({size_mb:.1f} MB)")
        
        return True
        
    except subprocess.TimeoutExpired:
        print(f"HATA: Backup timeout (5 dk)")
        return False
    except Exception as e:
        print(f"HATA: Backup başarısız: {e}")
        return False


def cleanup_old_backups():
    """Eski backup'ları sil."""
    cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
    deleted = 0
    
    for backup_file in BACKUP_DIR.glob("mongo_backup_*.tar.gz"):
        # Tarihi dosya adından çıkar
        try:
            date_str = backup_file.stem.split("_")[2:4]
            file_date = datetime.strptime("_".join(date_str), "%Y%m%d_%H%M%S")
            
            if file_date < cutoff:
                backup_file.unlink()
                deleted += 1
                print(f"Silindi: {backup_file.name}")
        except (ValueError, IndexError):
            continue
    
    if deleted:
        print(f"[{datetime.now()}] {deleted} eski backup silindi")


def main():
    """Ana fonksiyon."""
    print(f"\n{'='*60}")
    print(f"MongoDB Backup - {datetime.now()}")
    print(f"{'='*60}")
    
    if create_backup():
        cleanup_old_backups()
        print(f"[{datetime.now()}] Backup işlemi başarılı ✓")
    else:
        print(f"[{datetime.now()}] Backup işlemi BAŞARISIZ ✗")
        sys.exit(1)


if __name__ == "__main__":
    main()
