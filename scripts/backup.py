"""
MongoDB Backup Sistemi
Kullanim: python scripts/backup.py [--list|--restore|--file FILE]
"""

from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))
BACKUP_DIR = Path(__file__).parent.parent / "backups"
MAX_BACKUPS = 7


def get_mongo_uri():
    from dotenv import load_dotenv

    load_dotenv()
    return os.getenv("MONGO_URI", "mongodb://localhost:27017/")


def create_backup():
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"backup_{ts}"
    path = BACKUP_DIR / name
    path.mkdir(parents=True, exist_ok=True)
    try:
        cmd = ["mongodump", f"--uri={get_mongo_uri()}", f"--out={path}", "--gzip"]
        print(f"Backup: {name}")
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            archive = shutil.make_archive(str(path), "gztar", path)
            shutil.rmtree(path)
            size = Path(archive).stat().st_size / 1024 / 1024
            print(f"OK: {Path(archive).name} ({size:.1f} MB)")
            cleanup()
            return archive
        print(f"Hata: {r.stderr}")
        shutil.rmtree(path, ignore_errors=True)
    except Exception as e:
        print(f"Hata: {e}")
        shutil.rmtree(path, ignore_errors=True)
    return None


def cleanup():
    backups = sorted(BACKUP_DIR.glob("backup_*.tar.gz"))
    for b in backups[:-MAX_BACKUPS]:
        print(f"Siliniyor: {b.name}")
        b.unlink()


def list_backups():
    backups = sorted(BACKUP_DIR.glob("backup_*.tar.gz"))
    if not backups:
        print("Backup yok.")
        return
    print(f"{len(backups)} backup:")
    for b in backups:
        ts = b.stem.replace("backup_", "")
        dt = datetime.strptime(ts, "%Y%m%d_%H%M%S").strftime("%d.%m.%Y %H:%M")
        size = b.stat().st_size / 1024 / 1024
        print(f"  {dt} - {size:.1f} MB - {b.name}")


def restore_backup(filepath=None):
    backups = sorted(BACKUP_DIR.glob("backup_*.tar.gz"))
    if not backups:
        print("Geri yuklenecek yok.")
        return False
    src = Path(filepath) if filepath else backups[-1]
    temp = BACKUP_DIR / "temp_restore"
    temp.mkdir(parents=True, exist_ok=True)
    try:
        shutil.unpack_archive(src, temp, "gztar")
        cmd = [
            "mongorestore",
            f"--uri={get_mongo_uri()}",
            "--gzip",
            "--drop",
            str(temp),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            print("Geri yukleme OK!")
            return True
        print(f"Hata: {r.stderr}")
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    return False


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--list", action="store_true")
    p.add_argument("--restore", action="store_true")
    p.add_argument("--file", type=str)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    a = p.parse_args()
    if a.list:
        list_backups()
    elif a.restore:
        restore_backup(a.file)
    else:
        create_backup()
