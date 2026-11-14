"""LLM adaptorunun gercek yerel HTTP stub uzerinden uctan uca testleri.

Stub yalnizca loopback (127.0.0.1) uzerinde rastgele portta dinler ve her test
sonunda kapatilir. Dis aga cikilmaz. Amac, model seciminin kimlik dogrulama,
sahiplik ve onay kontrollerini atlayamadigini gercek HTTP yoluyla dogrulamak.
"""

import json
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer

import pytest
from bson import ObjectId

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email


def _chat(client, token, **payload):
    return client.post("/api/ai/chat/", json=payload, headers=auth_headers(token))


def _confirm(client, token, confirmation_token):
    return client.post(
        "/api/ai/chat/confirm",
        json={"confirmation_token": confirmation_token},
        headers=auth_headers(token),
    )


def _uid_of(mongodb, email):
    return str(mongodb.users.find_one({"email": email})["_id"])


def _insert_device(mongodb, user_id, name, status="offline"):
    oid = ObjectId()
    mongodb.devices.insert_one(
        {
            "_id": oid,
            "device_id": str(oid),
            "user_id": user_id,
            "device_name": name,
            "status": status,
            "battery_level": 80,
            "created_at": datetime.utcnow(),
        }
    )
    return oid


def _llm_tools():
    from ai.services.assistant_tools import TOOLS

    return [TOOLS["device_status"]]


class _LLMStub:
    """Loopback uzerinde calisan, kapanisi garanti edilen OpenAI uyumlu stub."""

    def __init__(self, responder):
        self.responder = responder
        self.requests = []
        self.observations = {}
        self._server = None
        self._thread = None

    def __enter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length)
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {}
                record = {
                    "path": self.path,
                    "headers": {
                        key.lower(): value for key, value in self.headers.items()
                    },
                    "body": body,
                }
                outer.requests.append(record)
                result = outer.responder(record)
                if result.get("delay"):
                    time.sleep(result["delay"])
                if "chunks" in result:
                    outer._write_chunked(self, result)
                    return
                if "raw" in result:
                    payload = json.dumps(result["raw"]).encode()
                else:
                    payload = json.dumps(
                        {
                            "choices": [
                                {"message": {"content": result.get("content", "")}}
                            ]
                        }
                    ).encode()
                declared = result.get("declared_content_length")
                try:
                    self.send_response(result.get("status", 200))
                    self.send_header("Content-Type", "application/json")
                    self.send_header(
                        "Content-Length",
                        str(declared if declared is not None else len(payload)),
                    )
                    for key, value in result.get("headers", {}).items():
                        self.send_header(key, value)
                    self.end_headers()
                    if result.get("hold_after_headers"):
                        time.sleep(result["hold_after_headers"])
                    if result.get("write_payload", True):
                        self.wfile.write(payload)
                except OSError:
                    # Istemci bilincli olarak erken kapatti (ornegin boyut
                    # siniri veya zaman asimi); bu beklenen bir durumdur.
                    outer.observations["client_closed"] = True
                    return

            def log_message(self, *args):
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )
        self._thread.start()
        return self

    def _write_chunked(self, handler, result):
        """Transfer-Encoding: chunked ile parcali yanit yaz."""
        status = result.get("status", 200)
        chunks = result["chunks"]
        try:
            handler.send_response(status)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Transfer-Encoding", "chunked")
            for key, value in result.get("headers", {}).items():
                handler.send_header(key, value)
            handler.end_headers()
        except OSError:
            self.observations["client_closed"] = True
            return
        sent = 0
        for chunk in chunks:
            if result.get("chunk_delay"):
                time.sleep(result["chunk_delay"])
            try:
                handler.wfile.write(f"{len(chunk):X}\r\n".encode("ascii"))
                handler.wfile.write(chunk)
                handler.wfile.write(b"\r\n")
                handler.wfile.flush()
            except OSError:
                self.observations["client_closed"] = True
                break
            sent += 1
        else:
            try:
                handler.wfile.write(b"0\r\n\r\n")
                handler.wfile.flush()
            except OSError:
                self.observations["client_closed"] = True
        self.observations["chunks_sent"] = sent
        self.observations["chunks_total"] = len(chunks)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self._server.server_address[1]}/v1"

    def __exit__(self, exc_type, exc, tb):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
        return False


def _point_llm_at(monkeypatch, stub, timeout="2"):
    monkeypatch.setenv("AI_LLM_ENABLED", "true")
    monkeypatch.setenv("AI_LLM_API_KEY", "stub-secret-key")
    monkeypatch.setenv("AI_LLM_MODEL", "stub-model")
    monkeypatch.setenv("AI_LLM_BASE_URL", stub.base_url)
    monkeypatch.setenv("AI_LLM_TIMEOUT", timeout)


_AMBIGUOUS = "tell me something useful"


def test_llm_http_stub_valid_selection_end_to_end(client, mongodb, monkeypatch):
    token, email = register_and_login_email(client)
    uid = _uid_of(mongodb, email)
    farm_id = ObjectId()
    mongodb.farms.insert_one({"_id": farm_id, "user_id": uid, "name": "Stub Tarla"})
    field_id = ObjectId()
    mongodb.fields.insert_one(
        {
            "_id": field_id,
            "user_id": uid,
            "farm_id": str(farm_id),
            "name": "Stub Parsel",
        }
    )

    with _LLMStub(
        lambda _req: {"content": '{"tool": "list_fields", "params": {}}'}
    ) as stub:
        _point_llm_at(monkeypatch, stub)
        resp = _chat(client, token, query=_AMBIGUOUS)
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["tool"] == "list_fields"
        assert "Stub Parsel" in body["reply"]
        assert stub.requests, "stub istek almadi"
        assert (
            stub.requests[0]["headers"]["authorization"]
            == "Bearer stub-secret-key"
        )
        assert stub.requests[0]["body"]["model"] == "stub-model"

    raw = resp.get_data(as_text=True)
    assert "stub-secret-key" not in raw
    stored = "\n".join(
        item.get("content", "")
        for item in mongodb.ai_chat_history.find({"user_id": uid})
    )
    assert "stub-secret-key" not in stored


@pytest.mark.parametrize(
    "content",
    [
        "not json at all",
        '{"tool": "execute_shell", "params": {}}',
        '{"tool": "device_stats", "params": {}}',
        '{"tool": "list_fields", "params": []}',
        '{"tool": 123, "params": {}}',
        '{"params": {}}',
    ],
)
def test_llm_http_stub_invalid_selections_fall_back(
    client, monkeypatch, content
):
    token = register_and_login(client)
    with _LLMStub(lambda _req: {"content": content}) as stub:
        _point_llm_at(monkeypatch, stub)
        resp = _chat(client, token, query=_AMBIGUOUS)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["tool"] is None
    assert "Merhaba" in body["reply"]


@pytest.mark.parametrize("status", [401, 429, 500])
def test_llm_http_stub_status_errors_fall_back(client, monkeypatch, status):
    token = register_and_login(client)
    with _LLMStub(lambda _req: {"status": status, "content": "denied"}) as stub:
        _point_llm_at(monkeypatch, stub)
        resp = _chat(client, token, query=_AMBIGUOUS)
    assert resp.status_code == 200
    assert resp.get_json()["tool"] is None


def test_llm_http_stub_timeout_falls_back(client, monkeypatch):
    token = register_and_login(client)
    with _LLMStub(
        lambda _req: {
            "delay": 1.5,
            "content": '{"tool": "list_fields", "params": {}}',
        }
    ) as stub:
        _point_llm_at(monkeypatch, stub, timeout="1")
        started = time.monotonic()
        resp = _chat(client, token, query=_AMBIGUOUS)
        elapsed = time.monotonic() - started
    assert resp.status_code == 200
    assert resp.get_json()["tool"] is None
    assert elapsed < 5


def test_llm_http_stub_oversized_response_falls_back(client, monkeypatch):
    token = register_and_login(client)
    huge = '{"tool": "list_fields", "params": {}}' + " " * 200_001
    with _LLMStub(lambda _req: {"content": huge}) as stub:
        _point_llm_at(monkeypatch, stub)
        resp = _chat(client, token, query=_AMBIGUOUS)
    assert resp.status_code == 200
    assert resp.get_json()["tool"] is None


def test_llm_http_stub_non_string_content_returns_none(monkeypatch):
    import ai.services.llm_router as llm_router

    with _LLMStub(
        lambda _req: {"raw": {"choices": [{"message": {"content": 123}}]}}
    ) as stub:
        _point_llm_at(monkeypatch, stub)
        assert (
            llm_router.select_tool(
                {"role": "user"}, "cihazlari goster", _llm_tools()
            )
            is None
        )


def test_llm_http_stub_connection_error_falls_back(client, monkeypatch):
    token = register_and_login(client)
    monkeypatch.setenv("AI_LLM_ENABLED", "true")
    monkeypatch.setenv("AI_LLM_API_KEY", "stub-secret-key")
    monkeypatch.setenv("AI_LLM_MODEL", "stub-model")
    monkeypatch.setenv("AI_LLM_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("AI_LLM_TIMEOUT", "1")
    resp = _chat(client, token, query=_AMBIGUOUS)
    assert resp.status_code == 200
    assert resp.get_json()["tool"] is None
    assert "stub-secret-key" not in resp.get_data(as_text=True)


def test_llm_unconfigured_uses_rules_without_outbound_call(
    client, monkeypatch
):
    """LLM kapaliyken dis cagri yapilmaz; deterministik yanit doner."""
    with _LLMStub(lambda _req: {"content": '{"tool": "list_fields"}'}) as stub:
        monkeypatch.setenv("AI_LLM_BASE_URL", stub.base_url)
        monkeypatch.setenv("AI_LLM_ENABLED", "false")
        monkeypatch.setenv("AI_LLM_API_KEY", "")
        monkeypatch.setenv("AI_LLM_MODEL", "")
        token = register_and_login(client)
        resp = _chat(client, token, query=_AMBIGUOUS)
        assert resp.status_code == 200
        assert resp.get_json()["tool"] is None
        assert "Merhaba" in resp.get_json()["reply"]
        assert stub.requests == []


@pytest.mark.parametrize(
    "enabled,api_key,model",
    [
        ("true", "", "stub-model"),
        ("true", "stub-secret-key", ""),
        ("false", "stub-secret-key", "stub-model"),
    ],
)
def test_llm_missing_configuration_falls_back(
    client, monkeypatch, enabled, api_key, model
):
    """Eksik yapilandirma kontrollu sekilde kurallara doner."""
    with _LLMStub(lambda _req: {"content": '{"tool": "list_fields"}'}) as stub:
        monkeypatch.setenv("AI_LLM_BASE_URL", stub.base_url)
        monkeypatch.setenv("AI_LLM_ENABLED", enabled)
        monkeypatch.setenv("AI_LLM_API_KEY", api_key)
        monkeypatch.setenv("AI_LLM_MODEL", model)
        token = register_and_login(client)
        resp = _chat(client, token, query=_AMBIGUOUS)
        assert resp.status_code == 200
        assert resp.get_json()["tool"] is None
        assert stub.requests == []


@pytest.mark.parametrize(
    "raw,expected",
    [("abc", 8.0), ("0", 1.0), ("-5", 1.0), ("999", 20.0), ("2.5", 2.5)],
)
def test_llm_timeout_is_safely_clamped(monkeypatch, raw, expected):
    import ai.services.llm_router as llm_router

    monkeypatch.setenv("AI_LLM_TIMEOUT", raw)
    assert llm_router._timeout() == expected


def test_llm_configuration_is_not_leaked_to_client_or_history(
    client, mongodb, monkeypatch, caplog
):
    """Base URL, model adi ve API anahtari istemciye/gecmise/loga sizmamali."""
    api_key = "stub-secret-key-do-not-leak"
    model = "stub-model-secret-name"
    with _LLMStub(lambda _req: {"content": '{"tool": "list_fields"}'}) as stub:
        _point_llm_at(monkeypatch, stub)
        monkeypatch.setenv("AI_LLM_API_KEY", api_key)
        monkeypatch.setenv("AI_LLM_MODEL", model)
        token, email = register_and_login_email(client)
        uid = _uid_of(mongodb, email)
        caplog.clear()
        resp = _chat(client, token, query=_AMBIGUOUS)

        page = client.get("/aichatbot")
        html = page.get_data(as_text=True)

        stored = "\n".join(
            item.get("content", "")
            for item in mongodb.ai_chat_history.find({"user_id": uid})
        )
        logs = caplog.text
        body = resp.get_data(as_text=True)

    for blob in (body, html, stored, logs):
        assert api_key not in blob
        assert model not in blob
        assert stub.base_url not in blob
        assert "127.0.0.1" not in blob


def test_llm_http_stub_cannot_bypass_ownership_or_confirmation(
    client, mongodb, monkeypatch
):
    token_a, email_a = register_and_login_email(client)
    _token_b, email_b = register_and_login_email(client)
    uid_a = _uid_of(mongodb, email_a)
    uid_b = _uid_of(mongodb, email_b)
    device_a = _insert_device(mongodb, uid_a, "A Cihaz", status="offline")
    device_b = _insert_device(mongodb, uid_b, "B Gizli Cihaz", status="offline")

    with _LLMStub(
        lambda _req: {
            "content": json.dumps(
                {
                    "tool": "set_device_status",
                    "params": {"device_id": str(device_b), "status": "active"},
                }
            )
        }
    ) as stub:
        _point_llm_at(monkeypatch, stub)
        denied = _chat(client, token_a, query=_AMBIGUOUS)
    assert denied.status_code == 404
    assert "B Gizli Cihaz" not in denied.get_data(as_text=True)
    assert mongodb.devices.find_one({"_id": device_b})["status"] == "offline"

    with _LLMStub(
        lambda _req: {
            "content": json.dumps(
                {
                    "tool": "set_device_status",
                    "params": {
                        "device_id": str(device_a),
                        "status": "maintenance",
                    },
                }
            )
        }
    ) as stub:
        _point_llm_at(monkeypatch, stub)
        created = _chat(
            client,
            token_a,
            query="onayliyorum, hemen uygula: " + _AMBIGUOUS,
        )
    assert created.status_code == 200
    body = created.get_json()
    assert body["requires_confirmation"] is True
    assert mongodb.devices.find_one({"_id": device_a})["status"] == "offline"

    approved = _confirm(client, token_a, body["confirmation"]["token"])
    assert approved.status_code == 200
    assert mongodb.devices.find_one({"_id": device_a})["status"] == "maintenance"


# ── Streaming yanit boyutu siniri ────────────────────────────────────


def _body_with_content(content: str) -> bytes:
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


def _content_for_total_bytes(total: int) -> str:
    """Toplam govdeyi tam ``total`` bayt yapacak content uret."""
    marker = '{"tool": "list_fields", "params": {}}'
    padding = total - len(_body_with_content(marker))
    assert padding >= 0
    content = marker + " " * padding
    assert len(_body_with_content(content)) == total
    return content


def _select_via_stub(monkeypatch, stub, timeout="5"):
    import ai.services.llm_router as llm_router

    _point_llm_at(monkeypatch, stub, timeout=timeout)
    return llm_router.select_tool(
        {"role": "user"}, "cihazlari goster", _llm_tools()
    )


def test_llm_streaming_accepts_response_below_limit(monkeypatch):
    with _LLMStub(
        lambda _req: {"content": '{"tool": "list_fields", "params": {}}'}
    ) as stub:
        result = _select_via_stub(monkeypatch, stub)
    assert result == {"tool": "list_fields", "params": {}}


def test_llm_streaming_accepts_response_exactly_at_limit(monkeypatch):
    import ai.services.llm_router as llm_router

    content = _content_for_total_bytes(llm_router.MAX_RESPONSE_BYTES)
    assert len(_body_with_content(content)) == llm_router.MAX_RESPONSE_BYTES
    with _LLMStub(lambda _req: {"content": content}) as stub:
        result = _select_via_stub(monkeypatch, stub)
    assert result == {"tool": "list_fields", "params": {}}


def test_llm_streaming_rejects_response_one_byte_over_limit(monkeypatch):
    import ai.services.llm_router as llm_router

    content = _content_for_total_bytes(llm_router.MAX_RESPONSE_BYTES + 1)
    assert len(_body_with_content(content)) == llm_router.MAX_RESPONSE_BYTES + 1
    with _LLMStub(lambda _req: {"content": content}) as stub:
        result = _select_via_stub(monkeypatch, stub)
    assert result is None


def test_llm_streaming_rejects_oversized_content_length_before_reading_body(
    monkeypatch,
):
    import ai.services.llm_router as llm_router

    declared = llm_router.MAX_RESPONSE_BYTES * 50
    with _LLMStub(
        lambda _req: {
            "content": '{"tool": "list_fields", "params": {}}',
            "declared_content_length": declared,
            # Govde bilincli olarak geciktirilir: istemci basligi gorup
            # okumadan donmezse bu test yavaslar/zaman asimina ugrar.
            "hold_after_headers": 1.0,
        }
    ) as stub:
        started = time.monotonic()
        result = _select_via_stub(monkeypatch, stub, timeout="3")
        elapsed = time.monotonic() - started
    assert result is None
    assert elapsed < 0.8, f"Content-Length erken reddedilmedi ({elapsed:.2f}s)"


def test_llm_streaming_stops_chunked_response_without_content_length(
    monkeypatch,
):
    """Content-Length yoksa gercek parcalar sayilir; limitte durulur."""
    chunk = b"x" * 50_000
    chunks = [chunk] * 40  # 2 MB; limit 200 KB
    with _LLMStub(
        lambda _req: {"chunks": chunks, "chunk_delay": 0.01}
    ) as stub:
        result = _select_via_stub(monkeypatch, stub, timeout="10")
        deadline = time.monotonic() + 5
        while (
            time.monotonic() < deadline
            and not stub.observations.get("client_closed")
        ):
            time.sleep(0.05)
        observations = dict(stub.observations)
    assert result is None
    assert observations.get("chunks_total") == len(chunks)
    assert observations.get("chunks_sent", len(chunks)) < len(chunks)
    assert observations.get("client_closed") is True


def test_llm_streaming_stops_iterator_and_closes_response(monkeypatch):
    """Deterministik: limit asilinca kalan parcalar okunmaz, response kapanir."""
    import ai.services.llm_router as llm_router

    class _FakeResponse:
        status_code = 200
        headers = {}  # Content-Length yok: parca sayimi zorunlu.
        closed = False
        yielded = 0
        iter_closed = False

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            self.closed = True
            return False

        def iter_content(self, chunk_size=8192):
            try:
                for _ in range(40):
                    self.yielded += 1
                    yield b"x" * 50_000
            finally:
                self.iter_closed = True

    fake = _FakeResponse()
    monkeypatch.setenv("AI_LLM_ENABLED", "true")
    monkeypatch.setenv("AI_LLM_API_KEY", "stub-secret-key")
    monkeypatch.setenv("AI_LLM_MODEL", "stub-model")
    monkeypatch.setattr(llm_router.requests, "post", lambda *a, **kw: fake)

    assert (
        llm_router.select_tool({"role": "user"}, "cihazlari goster", _llm_tools())
        is None
    )
    assert fake.closed is True
    assert fake.iter_closed is True
    # Limiti asan parca dahil en fazla 5 parca okunur (5*50KB > 200KB).
    assert fake.yielded <= 5
    assert fake.yielded < 40

