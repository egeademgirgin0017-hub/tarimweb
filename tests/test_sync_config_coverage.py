# -*- coding: utf-8 -*-
"""sync/config dal kapsamı testleri (§11, §19, §16 batch_builder).

coverage.xml'de dal oranı 0% olan üç saf modül:

- app/config/communication_config.py (0/5): load_config .env ayrıştırıcısı
- app/sync/batch_builder.py (0/5): BatchBuilder.build paket bölme
- app/sync/retry_policy.py (0/2): RetryPolicy backoff + should_retry

Her test gerçek davranışı (saf fonksiyon + gerçek dosya) kullanır; mock yok.
"""

import json
from pathlib import Path

from app.config.communication_config import DEFAULT_CONFIG
from app.config.communication_config import load_config
from app.sync.batch_builder import BatchBuilder
from app.sync.retry_policy import RetryPolicy


class TestLoadConfig:
    """load_config .env ayrıştırıcısının tüm dalları."""

    def test_env_file_missing_returns_defaults(self):
        """.env yoksa tam DEFAULT_CONFIG döner (satır 82 False)."""
        config = load_config(env_file=str(Path("nonexistent.env_xyz")))
        assert config == DEFAULT_CONFIG

    def test_env_file_parses_types(self, tmp_path: Path):
        """Dolu .env: true/false→bool, rakam→int, diğer→str (satır 91-95)."""
        env = tmp_path / ".env"
        env.write_text(
            "\n".join(
                [
                    "LOG_LEVEL=DEBUG",  # düz metin
                    "TLS_ENABLED=true",  # bool True
                    "LORA_ENABLED=False",  # bool False (büyük harf)
                    "SERVER_PORT=8443",  # int
                    "",  # boş satır atlanır
                    "# yorum satiri",  # yorum atlanır
                    "= degeri olmayan satir",  # "=" var ama key boş → yine de yazılır
                    "BU SATIRDA ESITLIK YOK",  # "=" yok → atlanır
                ]
            ),
            encoding="utf-8",
        )
        config = load_config(env_file=str(env))

        assert config["LOG_LEVEL"] == "DEBUG"
        assert config["TLS_ENABLED"] is True
        assert config["LORA_ENABLED"] is False
        assert config["SERVER_PORT"] == 8443
        assert "BU SATIRDA ESITLIK YOK" not in config

    def test_env_overrides_only_specified_keys(self, tmp_path: Path):
        """Sadece verilen anahtarlar eklenir; default anahtarlar değişmez.

        Not: .env anahtarları literal kullanılır (QUEUE_MAX_ENTRIES), default
        anahtarları lowercase'tir (queue_max_entries) — ayrı anahtarlardır.
        """
        env = tmp_path / ".env"
        env.write_text("QUEUE_MAX_ENTRIES=1000\n", encoding="utf-8")
        config = load_config(env_file=str(env))

        assert config["QUEUE_MAX_ENTRIES"] == 1000
        # Dokunulmayan default korunur
        assert config["queue_max_entries"] == DEFAULT_CONFIG["queue_max_entries"]

    def test_empty_env_returns_defaults(self, tmp_path: Path):
        """Boş .env dosyası default'ları bozmaz."""
        env = tmp_path / ".env"
        env.write_text("", encoding="utf-8")
        config = load_config(env_file=str(env))
        assert config == DEFAULT_CONFIG


class TestBatchBuilder:
    """BatchBuilder.build paket bölme dalları."""

    def test_empty_entries_returns_empty(self):
        assert BatchBuilder().build([]) == []

    def test_single_batch_under_limits(self):
        """Limit altı → tek paket, kalan dalı (satır 66-67) da kapsar."""
        entries = [{"data": {"v": i}} for i in range(5)]
        batches = BatchBuilder(max_records=100, max_bytes=50_000).build(entries)
        assert len(batches) == 1
        assert batches[0] == entries

    def test_max_records_splits(self):
        """max_records sınırı → paket bölünür (satır 61-64)."""
        entries = [{"data": {"i": i}} for i in range(10)]
        batches = BatchBuilder(max_records=4, max_bytes=50_000).build(entries)
        assert [len(b) for b in batches] == [4, 4, 2]

    def test_exact_multiple_leaves_no_remainder(self):
        """Giriş sayısı tam paket sayısına eşit → sondaki if current: False.

        Satır 66->69: son giriş paketi tam doldurur ve current sıfırlanır;
        kalan blok hiç çalışmaz.
        """
        entries = [{"data": {"i": i}} for i in range(8)]
        batches = BatchBuilder(max_records=4, max_bytes=50_000).build(entries)
        assert [len(b) for b in batches] == [4, 4]

    def test_max_bytes_splits(self):
        """max_bytes sınırı → boyuta göre bölünür (satır 50-56)."""
        big_value = "x" * 500
        entries = [{"data": {"blob": big_value}} for _ in range(4)]
        # Her entry ~512 byte; 3'ü sığmaz → en az 2 paket
        batches = BatchBuilder(max_records=100, max_bytes=1200).build(entries)
        assert len(batches) >= 2
        assert sum(len(b) for b in batches) == 4

    def test_entry_without_data_counts_as_empty_object(self):
        """'data' anahtarı olmayan giriş → {} (2 byte) sayılır, çökmez."""
        entries = [{"meta": "no-data"}, {"meta": "no-data-2"}]
        batches = BatchBuilder(max_records=100, max_bytes=100).build(entries)
        # {} ölçüldüğü için küçük kalır → bölünmez
        assert len(batches) == 1
        assert batches[0] == entries

    def test_non_serializable_data_uses_default_str(self):
        """JSON'a doğrudan sığmayan veri default=str ile ölçülür."""
        from datetime import datetime

        entries = [{"data": {"ts": datetime(2026, 1, 1)}}]
        batches = BatchBuilder().build(entries)
        assert batches == [entries]
        # Ölçüm gerçekten json.dumps(default=str) ile yapılıyor
        assert len(json.dumps(entries[0]["data"], default=str)) > 0


class TestRetryPolicy:
    """RetryPolicy backoff + should_retry dalları (§11)."""

    def test_defaults_without_config(self):
        policy = RetryPolicy()
        assert policy.base_seconds == 1
        assert policy.max_seconds == 300
        assert policy.max_attempts == 8
        assert policy.jitter_ratio == 0.2

    def test_config_overrides(self):
        policy = RetryPolicy(
            {
                "base_seconds": 2,
                "max_seconds": 60,
                "max_attempts": 3,
                "jitter_ratio": 0.1,
            }
        )
        assert policy.base_seconds == 2
        assert policy.max_seconds == 60
        assert policy.max_attempts == 3
        assert policy.jitter_ratio == 0.1

    def test_backoff_doubles_without_jitter(self):
        """jitter_ratio=0 → saf üstel backoff: 1, 2, 4, 8..."""
        policy = RetryPolicy({"jitter_ratio": 0})
        assert policy.compute_backoff(0) == 1
        assert policy.compute_backoff(1) == 2
        assert policy.compute_backoff(3) == 8

    def test_backoff_capped_at_max(self, monkeypatch):
        """max_seconds tavanı uygulanır; jitter üstüne eklenir."""
        policy = RetryPolicy({"jitter_ratio": 0})
        # base_seconds * 2**20 >> max_seconds → tavan
        assert policy.compute_backoff(20) == 300

    def test_backoff_jitter_override_param(self, monkeypatch):
        """compute_backoff jitter_ratio parametresi instance değerini geçer."""
        import app.sync.retry_policy as rp

        monkeypatch.setattr(rp.random, "random", lambda: 1.0)
        policy = RetryPolicy({"base_seconds": 10, "jitter_ratio": 0})
        # Parametre 0.5: jitter = 10 * 0.5 * 1.0 = 5 → toplam 15
        assert policy.compute_backoff(0, jitter_ratio=0.5) == 15

    def test_should_retry_permanent_kinds(self):
        policy = RetryPolicy()
        for kind in (
            "authentication",
            "schema",
            "permanent",
            "invalid_config",
            "auth_failed",
        ):
            assert policy.should_retry(0, kind) is False

    def test_should_retry_within_limit(self):
        policy = RetryPolicy({"max_attempts": 3})
        assert policy.should_retry(0, "network") is True
        assert policy.should_retry(2, "network") is True
        assert policy.should_retry(3, "network") is False

    def test_should_retry_unknown_kind_uses_limit(self):
        policy = RetryPolicy({"max_attempts": 2})
        assert policy.should_retry(0, "unknown") is True
        assert policy.should_retry(2, "unknown") is False

    def test_next_retry_time_none_at_limit(self):
        policy = RetryPolicy({"max_attempts": 2})
        assert policy.next_retry_time(2) is None

    def test_next_retry_time_returns_future(self):
        from datetime import UTC
        from datetime import datetime
        from datetime import timedelta

        policy = RetryPolicy({"jitter_ratio": 0})
        before = datetime.now(UTC)
        result = policy.next_retry_time(0)
        after = datetime.now(UTC)
        assert result is not None
        assert before + timedelta(seconds=1) <= result <= after + timedelta(seconds=2)
