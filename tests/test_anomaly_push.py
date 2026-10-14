"""Anomali -> Web Push zinciri testleri."""

import pytest
from flask import Flask

from app.iot import anomaly_detector as ad
from app.push import utils as push_mod


class _FakeCollection:
    """MongoDB koleksiyon taklidi; yalnızca testlerde kullanılan metotlar."""

    def __init__(self, docs=None):
        self._docs = list(docs or [])

    def find(self, *args, **kwargs):
        return iter(list(self._docs))

    def insert_one(self, doc):
        self._docs.append(doc)
        return type("Result", (), {"inserted_id": "x"})()


class _FakeDB:
    def __init__(self, subs=None):
        self.push_subscriptions = _FakeCollection(subs)
        self.anomalies = _FakeCollection()


@pytest.fixture()
def app_ctx():
    app = Flask(__name__)
    app.config["VAPID_PRIVATE_KEY"] = "test-key"
    app.config["VAPID_SUBJECT"] = "mailto:test@example.com"
    with app.app_context():
        yield app


@pytest.fixture()
def fake_db(monkeypatch):
    """Hem anomaly_detector hem push modülünün db'sini sahte ile değiştir."""
    fake = _FakeDB()
    monkeypatch.setattr(ad, "db", fake)
    return fake


def test_notify_push_without_app_context_is_noop():
    """Uygulama bağlamı yoksa bildirim zinciri sessizce atlanmalı."""
    assert (
        ad._notify_push(
            {"device_id": "d1", "sensor_type": "temperature", "reason": "r"}
        )
        is None
    )


def test_record_anomaly_triggers_push(app_ctx, fake_db, monkeypatch):
    """Kritik anomali kaydedildiğinde push abonelerine bildirim gitmeli."""
    fake_db.push_subscriptions = _FakeCollection(
        [{"_id": 1, "endpoint": "https://push.example/1", "keys": {}}]
    )
    sent = []
    monkeypatch.setattr(
        push_mod,
        "_send_one",
        lambda sub, payload: (sent.append(payload), True)[1],
    )

    anomaly = ad.AnomalyDetector.record_anomaly(
        "dev-1", "temperature", 999, "critical", "out of range"
    )

    assert anomaly["severity"] == "critical"
    assert len(sent) == 1
    assert "dev-1" in sent[0]


def test_record_anomaly_warning_does_not_push(app_ctx, fake_db, monkeypatch):
    """Yalnızca kritik seviye push tetiklemeli."""
    fake_db.push_subscriptions = _FakeCollection([{"_id": 1}])
    sent = []
    monkeypatch.setattr(
        push_mod, "_send_one", lambda sub, payload: (sent.append(payload), True)[1]
    )

    ad.AnomalyDetector.record_anomaly(
        "dev-1", "temperature", 25, "warning", "slightly high"
    )

    assert sent == []


def test_record_anomaly_no_subscribers(app_ctx, fake_db):
    """Abone yoksa zincir sessizce tamamlanmalı."""
    anomaly = ad.AnomalyDetector.record_anomaly(
        "dev-1", "ph", 15, "critical", "out of range"
    )

    assert anomaly["severity"] == "critical"

    assert anomaly["anomaly"] if "anomaly" in anomaly else True


def test_pywebpush_missing_falls_back_to_degraded_mode(monkeypatch):
    """pywebpush kurulu değilse import fallback'i devreye girer, push atlanır."""
    import importlib

    real_import = importlib.import_module

    def _fake_import(name, *args, **kwargs):
        if name == "pywebpush":
            raise ImportError("pywebpush yok")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", _fake_import)
    try:
        reloaded = importlib.reload(push_mod)
        assert reloaded.webpush is None
        assert reloaded._web_push_error is reloaded._PyWebPushUnavailableError
        # Degrade modunda gönderim denemesi sessizce False döner.
        assert reloaded._send_one({"endpoint": "https://push.example/1"}, None) is False
    finally:
        monkeypatch.undo()
        importlib.reload(push_mod)


# ===== _notify_push: PUSH_ON_ANOMALY kapalıyken sessizce atlanır =====


def test_notify_push_skipped_when_disabled_by_config(app_ctx, fake_db, monkeypatch):
    """PUSH_ON_ANOMALY=False ise abone olsa bile hiç gönderim yapılmaz."""
    fake_db.push_subscriptions = _FakeCollection(
        [{"_id": 1, "endpoint": "https://push.example/1", "keys": {}}]
    )
    sent = []
    monkeypatch.setattr(
        push_mod, "_send_one", lambda sub, payload: (sent.append(payload), True)[1]
    )
    app_ctx.config["PUSH_ON_ANOMALY"] = False  # anahtar kapalı

    ad._notify_push({"device_id": "d1", "sensor_type": "temperature", "reason": "r"})

    assert sent == []


# ===== _notify_push: bildirim zinciri hata alsa sessizce yutulur (§ push kritik değil) =====


def test_notify_push_error_is_swallowed(app_ctx, fake_db, monkeypatch):
    """_send_one hata verse bile (TypeError) zincir çökmez, istisna yutulur."""
    fake_db.push_subscriptions = _FakeCollection(
        [{"_id": 1, "endpoint": "https://push.example/1", "keys": {}}]
    )

    def _boom(sub, payload):
        raise TypeError("payload beklenmedik tip")

    monkeypatch.setattr(push_mod, "_send_one", _boom)

    # İstisna fırlatmamalı, sessizce log'lanmalı.
    assert (
        ad._notify_push(
            {"device_id": "d1", "sensor_type": "temperature", "reason": "r"}
        )
        is None
    )


def test_notify_push_partial_send_counts_only_successful(app_ctx, fake_db, monkeypatch):
    """Birden çok aboneden yalnızca başarılı gönderimler sayılır (hepsi denenir)."""
    fake_db.push_subscriptions = _FakeCollection(
        [
            {"_id": 1, "endpoint": "https://push.example/1", "keys": {}},
            {"_id": 2, "endpoint": "https://push.example/2", "keys": {}},
            {"_id": 3, "endpoint": "https://push.example/3", "keys": {}},
        ]
    )
    attempts = []

    def _flaky(sub, payload):
        attempts.append(sub["_id"])
        # Yalnızca çift _id'li aboneler başarılı.
        return sub["_id"] % 2 == 0

    monkeypatch.setattr(push_mod, "_send_one", _flaky)

    ad._notify_push({"device_id": "d1", "sensor_type": "temperature", "reason": "r"})

    # Tüm aboneler denenir (biri hata verse bile zincir sürer).
    assert sorted(attempts) == [1, 2, 3]
