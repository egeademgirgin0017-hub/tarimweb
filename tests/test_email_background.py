"""E-posta gonderim arka plan testleri.

Sorun: kayit/forgot-password akislarinda welcome ve sifre-sifirlama e-postasi
dogrudan (senkron) gonderiliyordu. SMTP baglantisi yavassa (retry/timeout)
istek saniyelerce bekliyordu; SMTP hatasi istegi 500'e cevirebiliyordu.
E-posta iyileshtirme pesinen gecen bir islem asla kullanici akisini
yavaslatabilmeli veya 500 uretebilmeli. Duzeltme: gonderim arka plan
parcacigina devredildi (`app.email_templates.send_email_in_background`).
"""

import logging
import threading
import time

from app.email_templates import send_email_in_background
from tests.conftest import register_user


def unique_email(prefix="bgmail"):
    return f"{prefix}{int(time.time() * 1000)}@example.com"


class TestRegisterEmailInBackground:
    def test_register_does_not_wait_for_smtp(self, client, monkeypatch):
        """Kayit, yavas SMTP'yi beklemeden tamamlanmali."""
        import app.email_templates as et

        started = threading.Event()
        release = threading.Event()
        sent = []

        def _slow_send_welcome(email, name):
            started.set()
            release.wait(timeout=10)  # yavas SMTP benzetimi
            sent.append(email)

        # register, send_welcome_email'i yerel import ile alir; yerel import
        # her cagirida modul attribute'unu okurdugu icin modul uzerinden patch
        # yeterlidir.
        monkeypatch.setattr(et, "send_welcome_email", _slow_send_welcome)

        t0 = time.monotonic()
        resp = client.post(
            "/api/users/register",
            json={
                "name": "Arka Plan",
                "email": unique_email(),
                "password": "Sifre1234!",
                "phone": "+905551112233",
                "city": "Ankara",
            },
        )
        elapsed = time.monotonic() - t0
        assert resp.status_code == 201, resp.get_data(as_text=True)
        # SMTP serbest birakilmadan donmeli (fonksiyon submit edilmis olmali)
        assert elapsed < 3, f"register SMTP'yi bekledi: {elapsed:.2f}s"

        # E-posta gercekten arka planda gonderiliyor olmali
        assert started.wait(timeout=5), "e-posta parcacigi baslamadi"
        release.set()
        deadline = time.monotonic() + 5
        while not sent and time.monotonic() < deadline:
            time.sleep(0.05)
        assert sent, "e-posta hic gonderilmedi"

    def test_background_runner_never_raises_outside_request(self, caplog):
        """Runner istek disinda app context'i kendisi kurar; hata yutulur."""
        from app import create_app

        app = create_app()
        seen = {}

        def _fn():
            from flask import current_app

            seen["ctx"] = current_app.config.get("TESTING")

        with caplog.at_level(logging.WARNING):
            t = send_email_in_background(_fn, label="unit", app=app)
            t.join(timeout=5)
        assert not t.is_alive()
        assert seen.get("ctx") is True, "runner app context kurmadi"

        # E-posta yolundaki her hata 500'e tasinmaz (loglanir, yutulur)
        def _boom():
            raise RuntimeError("smtp patladi")

        t2 = send_email_in_background(_boom, label="unit", app=app)
        t2.join(timeout=5)
        assert not t2.is_alive()
        assert any("gonderilemedi" in r.message for r in caplog.records)


class TestForgotPasswordEmailInBackground:
    def test_forgot_password_does_not_wait_for_smtp(self, client, monkeypatch):
        """Sifre sifirlama da e-postayi beklememeli; akis hep ayni donebilmeli."""
        import app.email_templates as et

        calls = []

        def _slow_send_reset(email, name, code, *a, **kw):
            time.sleep(0.2)
            calls.append(email)

        monkeypatch.setattr(et, "send_password_reset", _slow_send_reset)

        email = unique_email("fgt")
        register_user(client, email=email)

        t0 = time.monotonic()
        resp = client.post("/api/authentication/forgot", json={"email": email})
        elapsed = time.monotonic() - t0
        # E-posta gonderimi basilmi olsa bile akis her zaman ayni donebilmeli
        assert resp.status_code in (200, 201), resp.get_data(as_text=True)
        assert elapsed < 2, f"forgot-password e-postayi bekledi: {elapsed:.2f}s"
        # Simulasyonda e-posta arkada gonderilmis olmali
        deadline = time.monotonic() + 5
        while not calls and time.monotonic() < deadline:
            time.sleep(0.05)
        assert calls, "e-posta arka planda gonderilmedi"

    def test_forgot_password_identical_response_when_email_fails(
        self, client, monkeypatch
    ):
        """E-posta yolu patlasa bile akis asla 500 donmemeli."""
        import app.email_templates as et

        def _boom(*args, **kw):
            raise RuntimeError("smtp patladi")

        monkeypatch.setattr(et, "send_password_reset", _boom)
        register_user(client)

        resp = client.post(
            "/api/authentication/forgot", json={"email": unique_email("nof")}
        )
        assert resp.status_code in (200, 201), resp.get_data(as_text=True)


class TestBackgroundQueueHygiene:
    """Arka plan e-posta kuyrugu bellek sizintisi yapmamali (biten thread atilir)."""

    def test_finished_threads_are_pruned(self, monkeypatch):
        """Cok sayida gonderimden sonra kuyruk biten thread'leri tutmaz."""
        import app.email_templates as et

        et._BACKGROUND_EMAILS.clear()

        def _noop(*args, **kwargs):
            return None

        started = [
            et.send_email_in_background(_noop, label=f"prune{i}") for i in range(12)
        ]
        for thread in started:
            thread.join(timeout=5)
            assert not thread.is_alive()

        # Yeni bir gonderim, bitenleri temizlemeli
        et.send_email_in_background(_noop, label="prune-son")
        for thread in et._BACKGROUND_EMAILS:
            thread.join(timeout=5)

        assert len(et._BACKGROUND_EMAILS) <= 2, (
            "biten thread'ler kuyruktan atilmadi: "
            f"{len(et._BACKGROUND_EMAILS)} kayit birikiyor"
        )

    def test_prune_keeps_running_threads(self, monkeypatch):
        """Calisan thread prune sirasinda korunur (yanlisl pozitif atilamaz)."""
        import threading as _th

        import app.email_templates as et

        et._BACKGROUND_EMAILS.clear()
        gate = _th.Event()
        holder = []

        def _blocking(*args, **kwargs):
            holder.append(gate.wait(timeout=5))

        threads = [
            et.send_email_in_background(_blocking, label=f"live{i}") for i in range(3)
        ]
        try:
            assert len(et._BACKGROUND_EMAILS) == 3
            et._prune_finished_emails()
            assert len(et._BACKGROUND_EMAILS) == 3, "calisan thread atildi"
        finally:
            gate.set()
            for thread in threads:
                thread.join(timeout=5)
            et._BACKGROUND_EMAILS.clear()
