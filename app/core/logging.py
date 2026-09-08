"""TOPRAK - Merkezi Logging Yapılandırması.

Log rotation (günlük döndürme) + boyut tabanlı döndürme sağlar.
- Günlük loglar: logs/app_<tarih>.log (30 gün boyunca tutulur)
- Ağır/üniform loglar: logs/<modul>.log (10 MB'a ulaşınca rotasyon, 5 dosya)
- Konsol output'u da aynı düzeyde çalışır
"""

import logging
import logging.handlers
import os
from pathlib import Path
from logging.handlers import TimedRotatingFileHandler, RotatingFileHandler


def _ensure_log_dir(log_dir: str) -> Path:
    """Log dizininin var olduğundan emin ol; yoksa oluştur."""
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _formatter() -> logging.Formatter:
    """Ortak log formatını döndürür."""
    return logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


class _NoOpProcessor(logging.Filter):
    """Yapılandırma esnasında çıktıyı sessize almak için kullanılmaz; yedek."""


def init_logging(
    log_dir: str = "logs",
    level: str = "INFO",
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
    daily_days: int = 30,
):
    """Uygulama genelinde logging'i tek seferlik yapılandırır.

    Argümanlar:
        log_dir: Log dosyalarının tutulacağı dizin.
        level: Minimum log seviyesi (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        max_bytes: RotatingFileHandler için dosya boyutu eşiği.
        backup_count: RotatingFileHandler için korunacak eski dosya sayısı.
        daily_days: TimedRotatingFileHandler için korunacak gün sayısı.
    """
    log_path = _ensure_log_dir(log_dir)

    root_logger = logging.getLogger()
    # Flask/SocketIO/Werkzeug log seviyeleri kendi üreticileriyle yönetilir;
    # burada kök logger'ın yeniden yapılandırılmamasına özen gösterilir.
    root_logger.setLevel(level.upper())

    fmt = _formatter()

    # Zaten eklenmiş handler'ları tekrar ekleme (idempotent)
    if any(
        isinstance(h, (RotatingFileHandler, TimedRotatingFileHandler))
        for h in root_logger.handlers
    ):
        return

    # 1) Genel uygulama log dosyası (günlük rotasyon)
    daily_handler = TimedRotatingFileHandler(
        filename=str(log_path / "app.log"),
        when="midnight",
        interval=1,
        backupCount=daily_days,
        encoding="utf-8",
    )
    daily_handler.suffix = "%Y-%m-%d"
    daily_handler.setFormatter(fmt)
    daily_handler.setLevel(level.upper())
    root_logger.addHandler(daily_handler)

    # 2) Süreç boyut tabanlı rotasyon (konuşkan modüller için yedek güvence)
    size_handler = RotatingFileHandler(
        filename=str(log_path / "app_size.log"),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    size_handler.setFormatter(fmt)
    size_handler.setLevel(level.upper())
    root_logger.addHandler(size_handler)

    # 3) Konsol handler - geliştirme / systemd / docker görünürlüğü
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    console_handler.setLevel(level.upper())
    root_logger.addHandler(console_handler)

    # 4) SQL/verbose kütüphaneleri gürültüyü azalt
    for noisy in ("urllib3", "requests", "werkzeug", "socketio", "engineio"):
        noisy_logger = logging.getLogger(noisy)
        noisy_logger.setLevel(
            getattr(logging, os.getenv("LOG_LEVEL_NOISY", "WARNING").upper())
        )

    # Rotasyona takılmayan kritik modüller için ayrı hata logu
    error_log = logging.getLogger("error")
    error_log.propagate = False
    if not error_log.handlers:
        error_handler = RotatingFileHandler(
            filename=str(log_path / "errors.log"),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        error_handler.setFormatter(fmt)
        error_handler.setLevel(logging.ERROR)
        error_log.addHandler(error_handler)

    return root_logger
