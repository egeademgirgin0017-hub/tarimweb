"""TOPRAK - Merkezi Logging Yapılandırması.

Log rotation (günlük döndürme) + boyut tabanlı döndürme sağlar.
- Günlük loglar: logs/app.log (30 gün boyunca tutulur, app.log.<tarih> olarak döner)
- Boyut tabanlı yedek: logs/app_size.log (10 MB'a ulaşınca rotasyon, 5 dosya)
- Konsol output'u da aynı düzeyde çalışır

ÖNEMLİ: Format `%(correlation_id)s` alanını içerir. Bu alan yalnızca
`CorrelationIdFilter` bir handler'a ekli olduğunda log record'unda bulunur.
Bu yüzden HER handler'a filtre eklenir (bkz. `_configure_handler`).
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

# Bu uygulamaya ait handler'ları sonraki init_logging çağrılarında ayırt etmek
# için kullanılan işaret (idempotent kurulum).
_HANDLER_MARKER = "_toprak_managed"


def _ensure_log_dir(log_dir: str) -> Path:
    """Log dizininin var olduğundan emin ol; yoksa oluştur."""
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _build_formatter() -> logging.Formatter:
    """Correlation ID içeren ortak log formatı."""
    return logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(correlation_id)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _configure_handler(
    handler: logging.Handler, fmt: logging.Formatter, level: str
) -> logging.Handler:
    """Handler'a format + seviye + correlation filtresi uygular.

    Filtre handler bazında eklenir: logger bazında eklenen filtreler başka
    logger'lardan propagate edilen kayıtlara uygulanmaz, dolayısıyla format
    alanı boş kalır ve logging 'Formatting field not found' hatası verir.
    """
    # Import burada: middleware logging'i import ettiği için döngüsel import olmasın.
    from app.core.middleware import CorrelationIdFilter

    handler.setFormatter(fmt)
    handler.setLevel(level.upper())
    if not any(isinstance(f, CorrelationIdFilter) for f in handler.filters):
        handler.addFilter(CorrelationIdFilter())
    setattr(handler, _HANDLER_MARKER, True)
    return handler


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

    fmt = _build_formatter()

    # Idempotent kurulum: önceki init_logging çağrılarında eklenen handler'ları
    # kaldır. create_app() her çağrıldığında (özellikle test suite'inde) yeni
    # handler eklenirse dosya tanıtıcıları birikir ve her log satırı N kez yazılır.
    for old_handler in list(root_logger.handlers):
        if getattr(old_handler, _HANDLER_MARKER, False):
            root_logger.removeHandler(old_handler)
            old_handler.close()

    # 1) Genel uygulama log dosyası (günlük rotasyon)
    daily_handler = TimedRotatingFileHandler(
        filename=str(log_path / "app.log"),
        when="midnight",
        interval=1,
        backupCount=daily_days,
        encoding="utf-8",
    )
    daily_handler.suffix = "%Y-%m-%d"

    # 2) Süreç boyut tabanlı rotasyon (konuşkan modüller için yedek güvence)
    size_handler = RotatingFileHandler(
        filename=str(log_path / "app_size.log"),
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )

    # 3) Konsol handler - geliştirme / systemd / docker görünürlüğü
    console_handler = logging.StreamHandler()

    # Her handler'a format + seviye + correlation filtresi uygulanır. Filtre
    # eklenmezse formattaki %(correlation_id)s alanı bulunamaz ve logging her
    # kayıtta '--- Logging error ---' basar; log dosyaları boş kalır.
    for handler in (daily_handler, size_handler, console_handler):
        _configure_handler(handler, fmt, level)
        root_logger.addHandler(handler)

    # 4) SQL/verbose kütüphaneleri gürültüyü azalt
    for noisy in ("urllib3", "requests", "werkzeug", "socketio", "engineio"):
        noisy_logger = logging.getLogger(noisy)
        noisy_logger.setLevel(
            getattr(logging, os.getenv("LOG_LEVEL_NOISY", "WARNING").upper())
        )
