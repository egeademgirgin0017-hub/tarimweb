"""
Backup & Restore API - Veritabanı yedekleme ve geri yükleme endpoint'leri.
"""

import os
import re

# gerekce: B404 - asagidaki subprocess cagrilari sabit argumanlarla calisir
import subprocess  # nosec B404
from datetime import UTC
from datetime import datetime

from flask import Blueprint
from flask import current_app
from flask import request

from app import limiter
from app.core.auth import token_required
from app.schemas.response import error_response
from app.schemas.response import success_response

backup_bp = Blueprint("backup", __name__, url_prefix="/api/backup")

BACKUP_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "backups"
)

# Sadece bizim ürettiğimiz dosya adlarına izin ver (path traversal engeli)
_BACKUP_FILENAME_RE = re.compile(r"^backup_\d{8}_\d{6}\.archive$")


def _safe_backup_path(filename: str) -> str | None:
    """Kullanıcı girdisini BACKUP_DIR içine hapseder, geçersizse None döner."""
    if not filename or not _BACKUP_FILENAME_RE.match(filename):
        return None
    path = os.path.abspath(os.path.join(BACKUP_DIR, filename))
    if not path.startswith(os.path.abspath(BACKUP_DIR) + os.sep):
        return None
    return path


@backup_bp.route("", methods=["POST"])
@token_required
@limiter.limit("5 per hour")
def create_backup():
    """Yeni yedek oluştur."""
    from flask import g

    user = g.current_user
    if user.get("role") != "admin":
        return error_response("Yetkisiz erişim", 403)

    os.makedirs(BACKUP_DIR, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = f"backup_{timestamp}.archive"
    filepath = os.path.join(BACKUP_DIR, filename)

    try:
        mongo_uri = current_app.config.get("MONGO_URI", "mongodb://localhost:27017/")
        # 9.98: yalnizca uygulamanin kullandigi DB dump edilir. Eski davranis
        # URI'de db adi olmadigi icin TUM sunucuyu (prod + test + admin/config
        # db'leri) tek arsivde topluyordu: yedek kapsami tanimsiz, restore ise
        # --drop ile tum sunucuyu silip geri yukleyebiliyordu.
        db_name = current_app.config.get("MONGO_DB_NAME", "tarim_web")
        # gerekce: B603/B607 - sabit argumanlar + regex ile dogrulanmis dosya yolu
        result = subprocess.run(  # nosec B603 B607
            [
                "mongodump",
                "--uri",
                mongo_uri,
                f"--db={db_name}",
                f"--archive={filepath}",
                "--gzip",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if result.returncode != 0:
            return error_response(f"Yedekleme başarısız: {result.stderr[:200]}", 500)

        # Eski yedekleri temizle (son 7 adet tut)
        backups = sorted([f for f in os.listdir(BACKUP_DIR) if f.startswith("backup_")])
        for old in backups[:-7]:
            os.remove(os.path.join(BACKUP_DIR, old))

        return success_response(
            message="Yedek oluşturuldu", data={"filename": filename, "path": filepath}
        )
    except subprocess.TimeoutExpired:
        return error_response("Yedekleme zaman aşımına uğradı", 504)
    except FileNotFoundError:
        # mongodump binary'si kurulu degil. Bu KULLANICI hatasi degil,
        # sunucunun yapilandirma eksigidir: 500 donmek "sunucu cokt"
        # yanlis yorumlatir. 503 + kurulum yonlendirmesi dogru sinyal.
        # Not: bu modulda logger tanimli degil; app_logger uzerinden logla.
        current_app.logger.error(
            "mongodump bulunamadi - MongoDB Database Tools kurulu degil"
        )
        return error_response(
            "Yedekleme araci (mongodump) sunucuda kurulu degil. "
            "MongoDB Database Tools kurulmali.",
            503,
        )
    except OSError as e:
        return error_response(f"Hata: {str(e)}", 500)


@backup_bp.route("", methods=["GET"])
@token_required
@limiter.limit("30 per minute")
def list_backups():
    """Mevcut yedekleri listele."""
    from flask import g

    user = g.current_user
    if user.get("role") != "admin":
        return error_response("Yetkisiz erişim", 403)

    os.makedirs(BACKUP_DIR, exist_ok=True)

    backups = []
    for filename in sorted(os.listdir(BACKUP_DIR), reverse=True):
        if filename.startswith("backup_"):
            filepath = os.path.join(BACKUP_DIR, filename)
            stat = os.stat(filepath)
            backups.append(
                {
                    "filename": filename,
                    "size_mb": round(stat.st_size / (1024 * 1024), 2),
                    "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                }
            )

    return success_response(data=backups)


@backup_bp.route("/restore", methods=["POST"])
@token_required
@limiter.limit("2 per hour")
def restore_backup():
    """Yedekten geri yükle."""
    from flask import g

    user = g.current_user
    if user.get("role") != "admin":
        return error_response("Yetkisiz erişim", 403)

    data = request.get_json(silent=True) or {}
    filename = data.get("filename")

    if not filename:
        return error_response("filename gerekli", 400)

    filepath = _safe_backup_path(filename)
    if not filepath or not os.path.isfile(filepath):
        return error_response("Yedek dosyası bulunamadı", 404)

    try:
        mongo_uri = current_app.config.get("MONGO_URI", "mongodb://localhost:27017/")
        # 9.98: --db ile hedef db kisitlanir; boylece --drop artik yalnizca
        # uygulamanin DB'sini dusurur (tum sunucu degil). Arshiv 9.98 oncesi
        # tum-sunucu dump'i olsa bile restore tek db'ye yapilir.
        db_name = current_app.config.get("MONGO_DB_NAME", "tarim_web")
        # gerekce: B603/B607 - sabit argumanlar + regex ile dogrulanmis dosya yolu
        result = subprocess.run(  # nosec B603 B607
            [
                "mongorestore",
                "--uri",
                mongo_uri,
                f"--db={db_name}",
                f"--archive={filepath}",
                "--gzip",
                "--drop",
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )

        if result.returncode != 0:
            return error_response(f"Geri yükleme başarısız: {result.stderr[:200]}", 500)

        return success_response(message="Geri yükleme tamamlandı")
    except subprocess.TimeoutExpired:
        return error_response("Geri yükleme zaman aşımına uğradı", 504)
    except FileNotFoundError:
        # Aynı gerekçe create_backup'teyle aynı (bkz. oradaki yorum): bu durum
        # sunucunun yapılandırma eksigidir, kullanıcı hatası değil. 500 dönmek
        # "sunucu çöktü" sinyali verir; 503 + kurulum yönlendirmesi doğrudur.
        # 9.97: restore ucu create_backup ile tutarlı hâle getirildi.
        current_app.logger.error(
            "mongorestore bulunamadi - MongoDB Database Tools kurulu degil"
        )
        return error_response(
            "Geri yükleme aracı (mongorestore) sunucuda kurulu değil. "
            "MongoDB Database Tools kurulmalı.",
            503,
        )
    except OSError as e:
        return error_response(f"Hata: {str(e)}", 500)
