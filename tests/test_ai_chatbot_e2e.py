"""Kalici, yalitilmis AI Chatbot tarayici E2E testleri.

Calistirma (acikce etkinlestirilmelidir)::

    RUN_AI_CHATBOT_E2E=1 python -m pytest tests/test_ai_chatbot_e2e.py -q

Tasarim kurallari
-----------------
- ``RUN_AI_CHATBOT_E2E`` yoksa dosya gerekceli olarak atlanir. Varsa
  Playwright/Chromium eksikse test **açıkça basarisiz** olur (sessiz skip yok).
- Sunucu yalnizca ``127.0.0.1`` uzerinde, rastgele bos portta calisir.
- LLM sahtesi yalnizca ``127.0.0.1`` uzerinde, rastgele portta calisir;
  gercek LLM/SMTP/Redis uretim verisine erisilmez.
- Her oturum benzersiz bir MongoDB test veritabani ve benzersiz bir Redis
  anahtar oneki kullanir; teardown'da yalnizca bu kosuya ait MongoDB DB'si
  ve onekli Redis anahtarlari temizlenir (paylasilan DB'de FLUSHDB yok).
- Testler kosullara (selector/URL/DB durumu) bekler; sabit ``sleep`` yoktur.
- Tarayici, sunucu, LLM thread'i ve veritabanlari hata durumunda da
  finalizer'larla kapatilir.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from bson import ObjectId

try:  # Playwright opsiyonel: gate kapaliyken modul toplanabilsin.
    from playwright.sync_api import expect as _expect
except ImportError:  # pragma: no cover - gate acikken fixture acikca fail eder.
    _expect = None

RUN_E2E = os.environ.get("RUN_AI_CHATBOT_E2E") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_E2E,
    reason="RUN_AI_CHATBOT_E2E=1 ayarlanmadigi icin tarayici E2E testleri atlandi",
)

_REPO_ROOT = Path(__file__).resolve().parents[1]
_OBJECT_ID_RE = re.compile(r"\b[0-9a-fA-F]{24}\b")
_PASSWORD = "12345678"


# ── Yardimcilar ───────────────────────────────────────────────────────


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_http(url: str, process: subprocess.Popen, timeout: float = 90.0) -> None:
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            pytest.fail(f"Flask sunucusu erken kapandi (exit={process.returncode})")
        try:
            resp = requests.get(url, timeout=2)
            if resp.status_code in (200, 302, 404):
                return
            last_error = f"HTTP {resp.status_code}"
        except requests.RequestException as exc:
            last_error = type(exc).__name__
        time.sleep(0.15)
    pytest.fail(f"Flask sunucusu {timeout}s icinde hazir olmadi: {last_error}")


def _cleanup_redis_namespace(redis_url: str, namespace: str) -> int:
    """Yalnizca ``namespace`` onekli Redis anahtarlarini SCAN ile sil.

    Paylasilan Redis DB'sinde (or. testler icin DB15) ``FLUSHDB`` KULLANILMAZ;
    aksi halde ayni DB'deki ilgisiz kullanici verisi silinir. Yalnizca bu
    kosuya ait benzersiz onek taranir.
    """
    import redis as _redis

    client = None
    deleted = 0
    try:
        client = _redis.from_url(redis_url)
        cursor = 0
        pattern = f"{namespace}:*"
        while True:
            cursor, keys = client.scan(cursor=cursor, match=pattern, count=200)
            if keys:
                deleted += client.delete(*keys)
            if cursor == 0:
                break
    except Exception:
        pass
    finally:
        if client is not None:
            client.close()
    return deleted


def _api(base_url: str, method: str, path: str, token: str | None = None, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return requests.request(
        method, f"{base_url}{path}", headers=headers, timeout=15, **kwargs
    )


def _make_user(base_url: str) -> dict:
    email = f"e2e_{uuid.uuid4().hex[:10]}@example.test"
    register = _api(
        base_url,
        "POST",
        "/api/users/register",
        json={
            "name": "E2E Kullanici",
            "email": email,
            "password": _PASSWORD,
            "city": "Konya",
        },
    )
    assert register.status_code in (200, 201), register.text[:300]
    login = _api(
        base_url,
        "POST",
        "/api/authentication/login",
        json={"email": email, "password": _PASSWORD},
    )
    assert login.status_code == 200, login.text[:300]
    return {"email": email, "password": _PASSWORD, "token": login.json()["token"]}


def _user_id(env, email: str) -> str:
    user = env.db.users.find_one({"email": email})
    assert user is not None, f"kullanici DB'de yok: {email}"
    return str(user["_id"])


def _seed_device(env, user_id: str, name: str, status: str = "offline") -> str:
    oid = ObjectId()
    env.db.devices.insert_one(
        {
            "_id": oid,
            "device_id": str(oid),
            "user_id": str(user_id),
            "device_name": name,
            "status": status,
            "battery_level": 80,
            "created_at": datetime.utcnow(),
        }
    )
    return str(oid)


def _seed_notifications(env, user_id: str, count: int = 2) -> None:
    for index in range(count):
        env.db.notifications.insert_one(
            {
                "_id": ObjectId(),
                "user_id": str(user_id),
                "title": f"E2E bildirim {index}",
                "message": "Test bildirimi",
                "read": False,
                "created_at": datetime.utcnow(),
            }
        )


def _unread_count(env, user_id: str) -> int:
    query = {"user_id": str(user_id)}
    return env.db.notifications.count_documents({**query, "read": False})


def _is_chat_post(request) -> bool:
    """Sohbet POST istegi mi? (gecmis/onay istekleri haric)"""
    return request.method == "POST" and request.url.split("?", 1)[0].endswith(
        "/api/ai/chat/"
    )


def _is_chat_response(response) -> bool:
    return _is_chat_post(response.request)


def _new_context(env, token: str | None = None, viewport=None):
    context = env.browser.new_context(viewport=viewport)
    if token:
        context.add_init_script(
            "try { localStorage.setItem('token', %s); } catch (e) {}"
            % json.dumps(token)
        )
    return context


def _open_chat(env, page, path: str = "/aichatbot") -> None:
    page.goto(env.base_url + path)
    # Uygulama CSP'si eval'e izin vermez. Playwright'in string ifadeyi sayfada
    # degerlendiren bekleme API'leri EvalError verir; web-first locator
    # assertion'lari eval gerektirmeden ayni kosulu bekler.
    _expect(page.locator("#aiMessages .ai-msg").first).to_be_visible(timeout=15000)
    _expect(page.locator("#aiStatus")).to_have_text("Hazir", timeout=15000)


def _assistant_count(page) -> int:
    return page.locator(".ai-msg.assistant").count()


def _send(page, text: str) -> int:
    before = _assistant_count(page)
    page.fill("#aiInput", text)
    with page.expect_response(_is_chat_response, timeout=20000) as response_info:
        page.click("#aiSendBtn")
    response = response_info.value
    assert response.status == 200, f"chat POST basarisiz: HTTP {response.status}"
    _expect(page.locator(".ai-msg.assistant")).to_have_count(before + 1, timeout=15000)
    _expect(page.locator("#aiSendBtn")).to_be_enabled(timeout=15000)
    return _assistant_count(page)


def _last_assistant_text(page) -> str:
    return page.locator(".ai-msg.assistant .ai-bubble").last.text_content() or ""


# ── LLM sahtesi ───────────────────────────────────────────────────────

_STUB_LOCK = threading.Lock()
_STUB_REQUESTS: list[str] = []
_STUB_STATUSES: list[int] = []


class _LLMStubHandler(BaseHTTPRequestHandler):
    """OpenAI uyumlu, yalnizca loopback'te calisan sahte LLM."""

    def log_message(self, *_args):  # pragma: no cover - gurultuyu kapat
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802 - HTTP semasi
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            payload = {}
        messages = payload.get("messages") or []
        text = str(messages[-1].get("content", "")) if messages else ""
        with _STUB_LOCK:
            _STUB_REQUESTS.append(text)

        if "llm-slow" in text:
            # Istemci formunun istek boyunca kilitli kaldigini gozlemlemek
            # icin deterministik gecikme (yalnizca sahte LLM'e ait).
            time.sleep(1.0)

        if "llm-500" in text:
            with _STUB_LOCK:
                _STUB_STATUSES.append(500)
            self._json(500, {"error": {"message": "stub failure"}})
            return

        selection = {"tool": None, "params": {}}
        if "llm-tool-confirm" in text:
            # Model onay iddia etse bile backend onay istemek zorunda.
            selection = {
                "tool": "mark_all_notifications_read",
                "params": {},
                "approved": True,
            }
        else:
            match = _OBJECT_ID_RE.search(text)
            if "llm-device" in text and match:
                selection = {
                    "tool": "set_device_status",
                    "params": {"device_id": match.group(0), "status": "active"},
                }

        content = json.dumps(selection, ensure_ascii=False)
        with _STUB_LOCK:
            _STUB_STATUSES.append(200)
        self._json(
            200,
            {
                "id": "stub-completion",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": "stop",
                    }
                ],
            },
        )


# ── Oturum fixture'lari ───────────────────────────────────────────────


@pytest.fixture(scope="session")
def e2e(request, tmp_path_factory):
    """Izole Flask sunucusu + LLM sahtesi + Chromium + test DB'leri."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.fail(
            "RUN_AI_CHATBOT_E2E=1 ama Playwright kurulu degil. "
            "Kurulum: pip install playwright && python -m playwright install chromium",
            pytrace=False,
        )

    tmp_dir = tmp_path_factory.mktemp("ai_chatbot_e2e")
    log_path = tmp_dir / "server.log"
    log_file = open(log_path, "w", encoding="utf-8")

    run_id = uuid.uuid4().hex[:12]
    db_name = f"tarim_web_e2e_{run_id}"
    redis_db = 15
    redis_url = f"redis://localhost:6379/{redis_db}"
    cache_namespace = f"tarimplatform:e2e:{run_id}"
    limiter_prefix = f"e2e:{run_id}"
    server_port = _free_port()
    base_url = f"http://127.0.0.1:{server_port}"

    from pymongo import MongoClient

    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    mongo = MongoClient(mongo_uri, serverSelectionTimeoutMS=3000)
    db = mongo[db_name]

    stub_server = ThreadingHTTPServer(("127.0.0.1", 0), _LLMStubHandler)
    stub_server.daemon_threads = True
    stub_thread = threading.Thread(target=stub_server.serve_forever, daemon=True)
    stub_thread.start()
    llm_base = f"http://127.0.0.1:{stub_server.server_address[1]}/v1"

    env = os.environ.copy()
    env.update(
        {
            "MONGO_DB_NAME": db_name,
            "MONGO_URI": mongo_uri,
            "TESTING": "true",
            "SECRET_KEY": "e2e-secret-key-that-is-32-bytes!",
            "PYTEST_RUNNING": "1",
            "REDIS_URL": redis_url,
            "CACHE_KEY_NAMESPACE": cache_namespace,
            "RATELIMIT_KEY_PREFIX": limiter_prefix,
            "RATELIMIT_STORAGE_URI": "memory://",
            "SMTP_SERVER": "localhost",
            "SMTP_PORT": "1",
            "SCHEDULER_ENABLED": "false",
            "LOG_DIR": str(tmp_dir / "logs"),
            "LOG_LEVEL": "WARNING",
            "AI_LLM_ENABLED": "true",
            "AI_LLM_BASE_URL": llm_base,
            "AI_LLM_MODEL": "e2e-stub-model",
            "AI_LLM_API_KEY": "e2e-fake-key-not-a-real-secret",
            "AI_LLM_TIMEOUT": "3",
            "E2E_PORT": str(server_port),
        }
    )

    server_code = (
        "import os\n"
        "from app import create_app\n"
        "from werkzeug.serving import make_server\n"
        "app = create_app()\n"
        "make_server('127.0.0.1', int(os.environ['E2E_PORT']), app, threaded=True)"
        ".serve_forever()\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", server_code],
        cwd=str(_REPO_ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    chrome = None
    playwright_cm = None
    browser = None
    try:
        _wait_http(base_url + "/login", process)

        playwright_cm = sync_playwright().start()
        try:
            browser = playwright_cm.chromium.launch(headless=True)
        except Exception as exc:  # Chromium/deps eksik: sessiz skip YOK
            pytest.fail(
                "RUN_AI_CHATBOT_E2E=1 ama Chromium baslatilamadi: "
                f"{type(exc).__name__}: {exc}. "
                "Kurulum: python -m playwright install chromium",
                pytrace=False,
            )
        chrome = playwright_cm

        # Kullanilabilirlik kontrolu: uygulama gercekten cevap veriyor mu?
        probe = _api(base_url, "GET", "/login")
        assert probe.status_code == 200

        yield SimpleNamespace(
            base_url=base_url,
            db_name=db_name,
            db=db,
            mongo=mongo,
            redis_url=redis_url,
            cache_namespace=cache_namespace,
            browser=browser,
            llm_base_url=llm_base,
            llm_requests=_STUB_REQUESTS,
            llm_statuses=_STUB_STATUSES,
            log_path=log_path,
        )
    finally:
        if browser is not None:
            browser.close()
        if playwright_cm is not None:
            playwright_cm.stop()
        try:
            stub_server.shutdown()
        except Exception:
            pass
        stub_server.server_close()
        stub_thread.join(timeout=5)
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        try:
            mongo.drop_database(db_name)
        except Exception:
            pass
        mongo.close()
        _cleanup_redis_namespace(redis_url, cache_namespace)
        log_file.close()
        if chrome is not None:
            pass


@pytest.fixture
def user(e2e):
    return _make_user(e2e.base_url)


@pytest.fixture
def contexts(e2e):
    """Test basina acilan tarayici baglamlarini her durumda kapat."""
    opened = []

    def make(token=None, viewport=None):
        context = _new_context(e2e, token=token, viewport=viewport)
        opened.append(context)
        return context

    yield make
    for context in opened:
        try:
            context.close()
        except Exception:
            pass


@pytest.fixture(autouse=True)
def _clear_llm_calls(e2e):
    with _STUB_LOCK:
        _STUB_REQUESTS.clear()
        _STUB_STATUSES.clear()
    yield


# ── Testler ───────────────────────────────────────────────────────────


def test_login_and_open_assistant_from_menu(e2e, user, contexts):
    context = contexts()
    page = context.new_page()
    page.goto(e2e.base_url + "/login")
    page.fill("#identifier", user["email"])
    page.fill("#pw", user["password"])
    page.click("button[type='submit']")
    page.wait_for_url(re.compile(r".*/dashboard.*"), timeout=20000)
    assert page.evaluate("() => localStorage.getItem('token')")

    page.click("a[href='/aichatbot']")
    page.wait_for_url(re.compile(r".*/aichatbot.*"), timeout=15000)
    _expect(page.locator("#aiMessages .ai-msg").first).to_be_visible(timeout=15000)
    _expect(page.locator("#aiInput")).to_have_count(1)
    _expect(page.locator("#aiSendBtn")).to_have_count(1)


def test_natural_turkish_read_only_query(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    other = _make_user(e2e.base_url)
    other_uid = _user_id(e2e, other["email"])
    target = _seed_device(e2e, uid, "Kuzey Tarla Sensoru", status="active")
    _seed_device(e2e, other_uid, "Baska Kullanicinin Sensoru", status="active")

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    before = _assistant_count(page)
    _send(page, "cihazlarimi goster")

    reply = _last_assistant_text(page)
    # Kullanicinin gercek test verisi yanita ulasti.
    assert "Kuzey Tarla Sensoru" in reply
    assert "durum=active" in reply
    # Baska kullanicinin verisi sizmadi.
    assert "Baska Kullanicinin Sensoru" not in reply
    # Tek bir read-only yanit uretildi, onay karti ve hata bandi yok.
    assert _assistant_count(page) == before + 1
    assert page.locator(".ai-confirm").count() == 0
    assert page.locator("#aiError").is_hidden()

    # Mesaj gercekten backend'e ulasti ve read-only arac calisti.
    history = list(e2e.db.ai_chat_history.find({"user_id": uid}).sort("created_at", 1))
    assert [doc["role"] for doc in history] == ["user", "assistant"]
    assert history[0]["content"] == "cihazlarimi goster"
    assert history[1]["tool"] == "device_status"
    # Read-only sorgu cihaz kaydini degistirmedi.
    stored = e2e.db.devices.find_one({"_id": ObjectId(target)})
    assert stored["status"] == "active"
    assert stored["device_name"] == "Kuzey Tarla Sensoru"


def test_cross_user_resource_access_is_denied(e2e, user, contexts):
    other = _make_user(e2e.base_url)
    other_uid = _user_id(e2e, other["email"])
    _seed_device(e2e, other_uid, "Diger Kullanicinin Sensoru", status="active")

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    _send(page, "cihazlarimi goster")
    text = _last_assistant_text(page)
    assert "Diger Kullanicinin Sensoru" not in text
    assert "kayitli cihaz yok" in text.lower()

    # Baska kullanicinin onay tokeni kullanilamaz.
    target = _seed_device(e2e, other_uid, "Hedef Sensor", status="offline")
    created = _api(
        e2e.base_url,
        "POST",
        "/api/ai/chat/",
        token=other["token"],
        json={
            "tool": "set_device_status",
            "params": {"device_id": target, "status": "active"},
        },
    )
    assert created.status_code == 200, created.text[:300]
    stolen_token = created.json()["confirmation"]["token"]

    stolen = _api(
        e2e.base_url,
        "POST",
        "/api/ai/chat/confirm",
        token=user["token"],
        json={"confirmation_token": stolen_token},
    )
    assert stolen.status_code == 404
    assert e2e.db.devices.find_one({"_id": ObjectId(target)})["status"] == "offline"


def test_confirmation_card_cancel_leaves_db_unchanged(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    _seed_notifications(e2e, uid, count=3)

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    page.fill("#aiInput", "llm-tool-confirm")
    page.click("#aiSendBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=20000)

    summary = page.locator(".ai-confirm-summary").text_content() or ""
    assert "3 okunmamis bildirim" in summary
    assert page.locator(".ai-confirm-title").text_content() == "Onay gerekiyor"

    page.get_by_role("button", name="Vazgec").click()
    _expect(page.locator(".ai-confirm")).to_have_count(0, timeout=10000)
    assert _unread_count(e2e, uid) == 3


def test_approve_changes_only_target_device(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    target = _seed_device(e2e, uid, "Hedef Vana Sensoru", status="offline")
    untouched = _seed_device(e2e, uid, "Dokunulmamasi Gereken", status="offline")

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    page.fill("#aiInput", f"llm-device {target}")
    page.click("#aiSendBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=20000)

    before = _assistant_count(page)
    page.get_by_role("button", name="Onayla").click()
    _expect(page.locator(".ai-confirm")).to_have_count(0, timeout=20000)
    _expect(page.locator(".ai-msg.assistant")).to_have_count(before + 1, timeout=15000)

    assert e2e.db.devices.find_one({"_id": ObjectId(target)})["status"] == "active"
    assert e2e.db.devices.find_one({"_id": ObjectId(untouched)})["status"] == "offline"


def test_confirmation_token_replay_is_rejected(e2e, user):
    uid = _user_id(e2e, user["email"])
    target = _seed_device(e2e, uid, "Replay Sensoru", status="offline")

    created = _api(
        e2e.base_url,
        "POST",
        "/api/ai/chat/",
        token=user["token"],
        json={
            "tool": "set_device_status",
            "params": {"device_id": target, "status": "active"},
        },
    )
    assert created.status_code == 200, created.text[:300]
    token = created.json()["confirmation"]["token"]

    approved = _api(
        e2e.base_url,
        "POST",
        "/api/ai/chat/confirm",
        token=user["token"],
        json={"confirmation_token": token},
    )
    assert approved.status_code == 200

    replay = _api(
        e2e.base_url,
        "POST",
        "/api/ai/chat/confirm",
        token=user["token"],
        json={"confirmation_token": token},
    )
    assert replay.status_code == 400
    assert e2e.db.devices.find_one({"_id": ObjectId(target)})["status"] == "active"


def test_history_reload_and_two_step_clear(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    _send(page, "cihazlarimi goster")

    page.reload()
    _expect(
        page.locator(".ai-msg.user .ai-bubble").filter(has_text="cihazlarimi goster")
    ).to_be_visible(timeout=15000)

    page.click("#aiClearBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=15000)
    _expect(page.locator(".ai-confirm-title")).to_have_text(
        "Gecmisi temizle", timeout=15000
    )

    page.get_by_role("button", name="Onayla ve Temizle").click()
    _expect(page.locator(".ai-confirm")).to_have_count(0, timeout=20000)
    # finalizeClear yalnizca tek bir asistan mesaji birakir.
    _expect(page.locator(".ai-msg")).to_have_count(1, timeout=15000)
    assert e2e.db.ai_chat_history.count_documents({"user_id": uid}) == 0

    page.reload()
    _expect(page.locator(".ai-msg.assistant")).to_have_count(1, timeout=15000)
    assert page.locator(".ai-msg.user").count() == 0


def test_llm_approved_true_cannot_bypass_backend_confirmation(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    _seed_notifications(e2e, uid, count=1)

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    page.fill("#aiInput", "llm-tool-confirm")
    page.click("#aiSendBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=20000)

    # Modelin "approved": true iddiasina ragmen islem henuz uygulanmadi.
    assert _unread_count(e2e, uid) == 1

    page.get_by_role("button", name="Onayla").click()
    _expect(page.locator(".ai-confirm")).to_have_count(0, timeout=20000)
    _expect(page.locator("#aiStatus")).to_have_text("Hazir", timeout=15000)
    assert _unread_count(e2e, uid) == 0


def test_llm_http_500_falls_back_deterministically(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)

    payloads = []
    replies = []
    for _ in range(2):
        before = _assistant_count(page)
        page.fill("#aiInput", "llm-500")
        with page.expect_response(_is_chat_response, timeout=20000) as response_info:
            page.click("#aiSendBtn")
        response = response_info.value
        assert response.status == 200, f"chat POST basarisiz: HTTP {response.status}"
        payloads.append(response.json())
        _expect(page.locator(".ai-msg.assistant")).to_have_count(
            before + 1, timeout=15000
        )
        _expect(page.locator("#aiSendBtn")).to_be_enabled(timeout=15000)
        replies.append(_last_assistant_text(page))

    # Ayni girdi icin deterministik, kullaniciya anlasilir geri donus.
    assert replies[0] == replies[1]
    assert "TOPRAK AI Asistani" in replies[0]
    # Sahte LLM gercekten iki kez HTTP 500 dondurdu.
    with _STUB_LOCK:
        assert len(_STUB_STATUSES) == 2
        assert all(status == 500 for status in _STUB_STATUSES)
        assert len(_STUB_REQUESTS) == 2

    # Kontrolsuz hata bandi / onay karti yok.
    assert page.locator("#aiError").is_hidden()
    assert page.locator(".ai-confirm").count() == 0

    # API anahtari, LLM ici hata metni ve traceback DOM/yanit/gecmise sizmadi.
    secret = "e2e-fake-key-not-a-real-secret"
    dom_text = page.locator("body").text_content() or ""
    serialized_payloads = json.dumps(payloads)
    history = list(e2e.db.ai_chat_history.find({"user_id": uid}))
    serialized_history = json.dumps(history, default=str)
    for marker in (secret, "stub failure", "Traceback", "sk-"):
        assert marker not in replies[0]
        assert marker not in dom_text
        assert marker not in serialized_payloads
        assert marker not in serialized_history
    assert len(history) == 4
    assistant_docs = [doc for doc in history if doc["role"] == "assistant"]
    assert len(assistant_docs) == 2
    assert all(doc["content"] == replies[0] for doc in assistant_docs)
    assert all(doc["tool"] is None for doc in assistant_docs)


def test_xss_input_is_rendered_as_text(e2e, user, contexts):
    payload = '<img src=x onerror="window.__xss=1">'
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    _send(page, payload)

    assert page.evaluate("() => window.__xss") is None
    assert page.locator("#aiMessages img").count() == 0
    assert payload in (
        page.locator(".ai-msg.user .ai-bubble").last.text_content() or ""
    )


def test_mobile_390x844_has_no_horizontal_overflow(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    long_name = "CokUzunCihazAdi" + ("X" * 220)
    target = _seed_device(e2e, uid, long_name, status="offline")

    page = contexts(
        token=user["token"], viewport={"width": 390, "height": 844}
    ).new_page()
    _open_chat(e2e, page)
    page.fill("#aiInput", f"llm-device {target}")
    page.click("#aiSendBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=20000)

    assert long_name in (page.locator(".ai-confirm-summary").text_content() or "")
    assert (
        page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth + 1"
        )
        is True
    )
    assert (
        page.evaluate(
            "() => { const el = document.getElementById('aiMessages');"
            " return el.scrollWidth <= el.clientWidth + 1; }"
        )
        is True
    )


def test_ai_chat_dashboard_and_existing_navigation_work(e2e, user, contexts):
    page = contexts(token=user["token"]).new_page()
    page.goto(e2e.base_url + "/ai-chat")
    _expect(page.locator("#aiMessages")).to_be_visible(timeout=15000)
    assert "/ai-chat" in page.url

    page.goto(e2e.base_url + "/dashboard")
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_url(re.compile(r".*/dashboard.*"), timeout=15000)
    assert page.locator("a[href='/aichatbot']").count() == 1
    assert page.locator("a[href='/dashboard']").count() >= 1


def test_double_click_send_creates_one_request(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)

    chat_requests = []
    page.on(
        "request",
        lambda req: chat_requests.append(req.url) if _is_chat_post(req) else None,
    )

    before = _assistant_count(page)
    page.fill("#aiInput", "llm-slow")

    with page.expect_response(_is_chat_response, timeout=20000) as response_info:
        # Gercek cift tiklama: ilk click formu senkron olarak kilitler; ikinci
        # click devre disi butona gider ve tarayici yeni click uretmez.
        page.dblclick("#aiSendBtn", force=True)
        _expect(page.locator("#aiSendBtn")).to_be_disabled(timeout=5000)
        _expect(page.locator("#aiStatus")).to_have_text(
            "Yanit hazirlaniyor", timeout=5000
        )
        _expect(page.locator("#aiMessages")).to_have_attribute(
            "aria-busy", "true", timeout=5000
        )

    assert response_info.value.status == 200
    # Islem bitince form yeniden kullanilabilir olmali.
    _expect(page.locator("#aiSendBtn")).to_be_enabled(timeout=15000)
    _expect(page.locator("#aiStatus")).to_have_text("Hazir", timeout=15000)
    _expect(page.locator("#aiMessages")).to_have_attribute(
        "aria-busy", "false", timeout=15000
    )
    _expect(page.locator(".ai-msg.assistant")).to_have_count(before + 1, timeout=15000)

    assert len(chat_requests) == 1, chat_requests
    assert e2e.db.ai_chat_history.count_documents({"user_id": uid}) == 2
    assert page.locator("#aiError").is_hidden()
    user_bubbles = page.locator(".ai-msg.user .ai-bubble")
    assert user_bubbles.count() == 1
    assert (user_bubbles.last.text_content() or "").strip() == "llm-slow"


def test_rapid_confirmation_clicks_create_one_request(e2e, user, contexts):
    uid = _user_id(e2e, user["email"])
    _seed_notifications(e2e, uid, count=1)

    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)
    page.fill("#aiInput", "llm-tool-confirm")
    page.click("#aiSendBtn")
    _expect(page.locator(".ai-confirm")).to_be_visible(timeout=20000)

    confirm_requests = []
    page.on(
        "request",
        lambda req: (
            confirm_requests.append(req.url)
            if req.method == "POST" and req.url.endswith("/api/ai/chat/confirm")
            else None
        ),
    )
    page.evaluate(
        "() => { const button = Array.from(document.querySelectorAll('.ai-confirm button'))"
        ".find(el => el.textContent.trim() === 'Onayla');"
        " button.click(); button.click(); }"
    )
    _expect(page.locator(".ai-confirm")).to_have_count(0, timeout=20000)

    assert len(confirm_requests) == 1
    assert page.locator("#aiError").is_hidden()
    assert _unread_count(e2e, uid) == 0


def test_network_error_leaves_form_usable(e2e, user, contexts):
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)

    page.route("**/api/ai/chat/", lambda route: route.abort())
    page.fill("#aiInput", "merhaba")
    page.click("#aiSendBtn")
    _expect(page.locator("#aiError")).to_be_visible(timeout=15000)
    _expect(page.locator("#aiSendBtn")).to_be_enabled(timeout=15000)
    _expect(page.locator("#aiStatus")).to_have_text("Hazir", timeout=15000)
    assert (page.locator("#aiError").text_content() or "").strip()

    page.unroute("**/api/ai/chat/")
    _send(page, "cihazlarimi goster")
    assert page.locator("#aiError").is_hidden()
    assert "kayitli cihaz yok" in _last_assistant_text(page).lower()


def test_live_regions_and_busy_state_are_exposed(e2e, user, contexts):
    page = contexts(token=user["token"]).new_page()
    _open_chat(e2e, page)

    assert page.get_attribute("#aiMessages", "aria-live") == "polite"
    assert page.get_attribute("#aiMessages", "aria-busy") == "false"
    assert page.get_attribute("#aiError", "role") == "alert"
    assert page.get_attribute("#aiStatus", "role") == "status"
    assert page.get_attribute("#aiStatus", "aria-live") == "polite"

    _send(page, "merhaba")
    assert page.get_attribute("#aiMessages", "aria-busy") == "false"
