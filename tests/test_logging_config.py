"""app/core/logging.py — merkezi logging kurulumunun testleri.

Kritik davranışlar:
  * Format `%(correlation_id)s` içerir; filtre her handler'a eklenmezse logging
    her kayıtta 'Formatting field not found' hatası basar (log dosyası boş kalır).
  * init_logging idempotent olmalı: create_app() her çağrıldığında yeni handler
    eklenirse dosya tanıtıcıları birikir ve satırlar N kez yazılır.
"""

import logging
import re
from logging.handlers import RotatingFileHandler
from logging.handlers import TimedRotatingFileHandler

import pytest

from app.core.logging import _HANDLER_MARKER
from app.core.logging import _build_formatter
from app.core.logging import init_logging
from app.core.middleware import CorrelationIdFilter


@pytest.fixture()
def restore_root_logger():
    """init_logging global kök logger'ı değiştirir; test sonrası geri al."""
    root = logging.getLogger()
    saved_handlers = list(root.handlers)
    saved_level = root.level
    yield root
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARKER, False):
            root.removeHandler(handler)
            handler.close()
    for handler in saved_handlers:
        if handler not in root.handlers:
            root.addHandler(handler)
    root.setLevel(saved_level)


def _managed(root):
    return [h for h in root.handlers if getattr(h, _HANDLER_MARKER, False)]


class TestHandlerWiring:
    """Kurulumun temel sözleşmesi."""

    def test_creates_three_managed_handlers(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path))

        handlers = _managed(restore_root_logger)

        assert len(handlers) == 3
        kinds = {type(h) for h in handlers}
        assert kinds == {
            TimedRotatingFileHandler,
            RotatingFileHandler,
            logging.StreamHandler,
        }

    def test_every_handler_has_correlation_filter(self, tmp_path, restore_root_logger):
        """Regresyon: filtre yalnızca eski handler'lara ekleniyordu, yeniler eksikti."""
        init_logging(log_dir=str(tmp_path))

        for handler in _managed(restore_root_logger):
            assert any(isinstance(f, CorrelationIdFilter) for f in handler.filters), (
                f"{type(handler).__name__} correlation filtresi icermiyor — "
                "her log kaydinda 'Formatting field not found' hatasi olusur."
            )

    def test_formatter_uses_correlation_id(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path))

        for handler in _managed(restore_root_logger):
            assert "%(correlation_id)s" in handler.formatter._fmt

    def test_handler_level_follows_argument(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path), level="WARNING")

        assert all(h.level == logging.WARNING for h in _managed(restore_root_logger))
        assert restore_root_logger.level == logging.WARNING


class TestIdempotency:
    """Tekrarlanan create_app() çağrıları kaynak sızdırmamalı."""

    def test_repeated_calls_do_not_accumulate(self, tmp_path, restore_root_logger):
        """Regresyon: her create_app() 3 handler daha ekliyordu (9 handler/3 cagri)."""
        for _ in range(3):
            init_logging(log_dir=str(tmp_path))

        assert len(_managed(restore_root_logger)) == 3

    def test_previous_handlers_are_closed(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path))
        first = _managed(restore_root_logger)

        init_logging(log_dir=str(tmp_path))

        for handler in first:
            assert handler not in restore_root_logger.handlers
            assert handler._closed is True, "Eski handler kapatilmali."

    def test_previous_file_handles_are_released(self, tmp_path, restore_root_logger):
        """Dosya handler'lari kapaninca dosya taniticisi bırakılmalı (sızıntı yok)."""
        init_logging(log_dir=str(tmp_path))
        file_handlers = [
            h
            for h in _managed(restore_root_logger)
            if isinstance(h, logging.FileHandler)
        ]

        init_logging(log_dir=str(tmp_path))

        assert len(file_handlers) == 2
        assert all(h.stream is None for h in file_handlers)

    def test_console_stream_is_not_closed(self, tmp_path, restore_root_logger):
        """CPython sözleşmesi: StreamHandler stream'i kapatmaz (stdout/stderr olabilir).

        stderr kapatılırsa sonraki tüm çıktı ve test raporlaması bozulur.
        """
        init_logging(log_dir=str(tmp_path))
        console = [
            h
            for h in _managed(restore_root_logger)
            if not isinstance(h, logging.FileHandler)
        ]
        assert len(console) == 1

        init_logging(log_dir=str(tmp_path))

        stream = console[0].stream
        assert stream is not None
        assert getattr(stream, "closed", False) is False

    def test_foreign_handlers_are_preserved(self, tmp_path, restore_root_logger):
        """Uygulamaya ait olmayan (örn. test) handler'lar silinmemeli."""
        foreign = logging.StreamHandler()
        restore_root_logger.addHandler(foreign)

        init_logging(log_dir=str(tmp_path))

        assert foreign in restore_root_logger.handlers


class TestFormatting:
    """Gerçek kayıtların formatlanması (hata üretmeden)."""

    def test_build_formatter_includes_all_fields(self):
        fmt = _build_formatter()

        for field in (
            "%(asctime)s",
            "%(levelname)",
            "%(name)s",
            "%(correlation_id)s",
            "%(message)s",
        ):
            assert field in fmt._fmt

    def test_record_reaches_log_file(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path), level="INFO")

        logging.getLogger("app.logging_test").info("merhaba %s", "dunya")
        for handler in _managed(restore_root_logger):
            handler.flush()

        content = (tmp_path / "app.log").read_text(encoding="utf-8")
        assert "merhaba dunya" in content
        # correlation yokken alan bos olmali ama kolon düzeni korunmali
        assert re.search(r"\|\s+\|\s+merhaba dunya", content)

    def test_no_logging_error_on_formatting(
        self, tmp_path, restore_root_logger, capsys
    ):
        """Regresyon: eksik filtre yuzunden her kayitta 'Logging error' basiliyordu."""
        init_logging(log_dir=str(tmp_path))

        logging.getLogger("app.logging_test").warning("format kontrolu")
        for handler in _managed(restore_root_logger):
            handler.flush()

        captured = capsys.readouterr()
        assert "Logging error" not in captured.err
        assert "Formatting field not found" not in captured.err

    def test_correlation_id_from_context_is_written(
        self, tmp_path, restore_root_logger
    ):
        from app.core.middleware import correlation_context

        init_logging(log_dir=str(tmp_path))
        token = correlation_context.set("cid-abc-123")
        try:
            logging.getLogger("app.logging_test").info("corr testi")
        finally:
            correlation_context.reset(token)
        for handler in _managed(restore_root_logger):
            handler.flush()

        assert "cid-abc-123" in (tmp_path / "app.log").read_text(encoding="utf-8")

    def test_size_handler_written_separately(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path))

        logging.getLogger("app.logging_test").info("boyut dosyasi")
        for handler in _managed(restore_root_logger):
            handler.flush()

        assert "boyut dosyasi" in (tmp_path / "app_size.log").read_text(
            encoding="utf-8"
        )


class TestLogDir:
    """Log dizini yonetimi."""

    def test_creates_missing_directory(self, tmp_path, restore_root_logger):
        target = tmp_path / "derin" / "logs"

        init_logging(log_dir=str(target))

        assert target.is_dir()
        assert (target / "app.log").exists()

    def test_noise_loggers_are_quietened(self, tmp_path, restore_root_logger):
        init_logging(log_dir=str(tmp_path))

        assert logging.getLogger("werkzeug").level == logging.WARNING
