"""Gerçek Gunicorn (2 gthread worker) + gerçek Redis ile dağıtık rate limit E2E.

Gate: ``RUN_AI_CHATBOT_GUNICORN_E2E=1``

Amaç
----
Önceki turlarda kalan tek üretim doğrulamasını kapatmak: gerçek Gunicorn
master'ı en az iki ayrı worker süreciyle çalışırken, Redis tabanlı rate limit
sayacının worker'lar arasında paylaşıldığını kanıtlamak. Test yalnızca Gunicorn
komutuna ``workers=2`` yazılmasına güvenmez; çalışan süreçler, worker PID'leri,
Gunicorn boot log'ları, access log PID atomu ve Redis storage tipi ayrı ayrı
doğrulanır.

Topoloji
--------
- Geçici bir Docker ağı, ``redis:7-alpine`` (parolalı) ve prod compose ile aynı
  ``mongo:7.0@sha256:c538...`` imajından geçici bir MongoDB container'ı.
- Uygulama imajı, mevcut ``docker/Dockerfile.prod`` dosyasından benzersiz bir
  geçici tag ile derlenir (``RUN_AI_CHATBOT_GUNICORN_IMAGE`` verilirse yerel
  imaj kullanılır). Yeni bağımlılık eklenmez.
- Uygulama container'ı ``FLASK_ENV=production``, ``TESTING=false``, limiter
  açık, ``RATELIMIT_STORAGE_URI`` geçici Redis DB 1 ve Redis DB 0'dan ayrı
  olacak şekilde çalışır. Gunicorn ``--workers 2`` + ``gthread`` kullanır.
- Portlar yalnızca ``127.0.0.1`` üzerine publish edilir. Üretim container'ları,
  üretim Redis/Mongo'su ve kullanıcının diğer kaynakları kullanılmaz.
- Redis'e ``FLUSHALL``/``FLUSHDB`` gönderilmez; izolasyon benzersiz kullanıcı
  kimlikleri ve ayrı Mongo DB adıyla sağlanır.

Gate yoksa testler açık gerekçeyle atlanır. Gate verilmiş ama Docker, gerekli
yerel imaj, MongoDB, Redis veya Gunicorn başlatılamıyorsa sessizce skip
edilmez; ``pytest.fail`` ile anlaşılır şekilde fail edilir.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from typing import Any

import pytest
import redis
import requests
from pymongo import MongoClient

try:  # pytest prepend import modunda tests/ sys.path'e eklenir
    from test_ai_chatbot_redis_rate_limits import CHAT_LIMIT
    from test_ai_chatbot_redis_rate_limits import CONFIRM_LIMIT
    from test_ai_chatbot_redis_rate_limits import _assert_no_internal_leak
    from test_ai_chatbot_redis_rate_limits import _assert_safe_429
    from test_ai_chatbot_redis_rate_limits import _compose_prod
    from test_ai_chatbot_redis_rate_limits import _docker
    from test_ai_chatbot_redis_rate_limits import _insert_device
    from test_ai_chatbot_redis_rate_limits import _read_project_file
    from test_ai_chatbot_redis_rate_limits import _register_and_login
    from test_ai_chatbot_redis_rate_limits import _service_env
    from test_ai_chatbot_redis_rate_limits import _tail
    from test_ai_chatbot_redis_rate_limits import _uid_of
    from test_ai_chatbot_redis_rate_limits import _wait_until
except ModuleNotFoundError:  # pragma: no cover - importlib/namespace paketi
    from tests.test_ai_chatbot_redis_rate_limits import CHAT_LIMIT
    from tests.test_ai_chatbot_redis_rate_limits import CONFIRM_LIMIT
    from tests.test_ai_chatbot_redis_rate_limits import _assert_no_internal_leak
    from tests.test_ai_chatbot_redis_rate_limits import _assert_safe_429
    from tests.test_ai_chatbot_redis_rate_limits import _compose_prod
    from tests.test_ai_chatbot_redis_rate_limits import _docker
    from tests.test_ai_chatbot_redis_rate_limits import _insert_device
    from tests.test_ai_chatbot_redis_rate_limits import _read_project_file
    from tests.test_ai_chatbot_redis_rate_limits import _register_and_login
    from tests.test_ai_chatbot_redis_rate_limits import _service_env
    from tests.test_ai_chatbot_redis_rate_limits import _tail
    from tests.test_ai_chatbot_redis_rate_limits import _uid_of
    from tests.test_ai_chatbot_redis_rate_limits import _wait_until

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GATE_ENV = "RUN_AI_CHATBOT_GUNICORN_E2E"
IMAGE_ENV = "RUN_AI_CHATBOT_GUNICORN_IMAGE"
REDIS_IMAGE = "redis:7-alpine"
# docker-compose.prod.yml ile birebir aynı digest (yerelde mevcut olmalı).
MONGO_IMAGE = (
    "mongo:7.0@sha256:"
    "c53852c00c23ca9f23fc39690350ffa9a80e3642fe8f96879726d8da0abe80a7"
)
# Dockerfile.prod taban imajı (bilgi amaçlı: yerelde yoksa build indirir).
BASE_IMAGE = (
    "python:3.12-slim@sha256:"
    "2f17fc044b579bab302c2e8054d3a686e2cb9a83de48e70534b94cd8ebbe06a9"
)
WORKERS = 2
LIMIT_DB = 1
CACHE_DB = 0

# Gunicorn'ın %(p)s atomu worker PID'ini "<PID>" biçiminde yazar.
_ACCESS_RE = re.compile(
    r"^<(\d+)> (\d{3}) (GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) (\S+)"
)
_REDIS_URI_RE = re.compile(r"rediss?://[^\s\"']+")


def _redact(text: str) -> str:
    """Test çıktısında geçici Redis URI'sini/parolasını maskele."""
    return _REDIS_URI_RE.sub("redis://***", text or "")


# ── Üretim yapılandırması sözleşmesi (gate'siz çalışır) ────────────────────


class TestProductionGunicornContract:
    """Üretim Gunicorn/Redis sözleşmesini regresyona karşı kilitler."""

    def test_compose_keeps_production_worker_count_and_gthread(self):
        compose = _compose_prod()
        api_env = _service_env(compose["services"]["api"])

        assert api_env["GUNICORN_WORKERS"] == "1", (
            "Üretim worker sayısı bu test için değiştirilmemeli; test container'ı "
            "2 worker'ı yalnızca kendi komut satırında kullanır."
        )
        assert api_env["GUNICORN_THREADS"] == "16"
        assert api_env["GUNICORN_BIND"] == "0.0.0.0:8000"
        assert api_env["FLASK_ENV"] == "production"

    def test_gunicorn_config_defaults_are_production_safe(self):
        source = _read_project_file("docker/gunicorn.conf.py")

        assert 'os.getenv("GUNICORN_WORKERS", "1")' in source
        assert 'os.getenv("GUNICORN_WORKER_CLASS", "gthread")' in source
        assert 'bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")' in source
        assert (
            "preload_app = False" in source
        ), "preload açılırsa Socket.IO/limiter durumu fork öncesi init edilir."
        assert "Worker spawned (pid: %s)" in source

    def test_dockerfile_runs_gunicorn_on_python_312(self):
        source = _read_project_file("docker/Dockerfile.prod")

        assert "FROM python:3.12-slim" in source
        assert '"gunicorn", "-c", "docker/gunicorn.conf.py", "wsgi:app"' in source
        assert "EXPOSE 8000" in source

    def test_redis_healthcheck_requires_password(self):
        compose = _compose_prod()
        redis_service = compose["services"]["redis"]
        healthcheck = " ".join(redis_service["healthcheck"]["test"])
        redis_env = " ".join(redis_service.get("environment") or [])

        assert "REDIS_PASSWORD" in redis_env, (
            "Healthcheck'in kimlik doğrulaması için parola container ortamına "
            "environment üzerinden verilmeli."
        )
        assert "-a" in healthcheck and "REDIS_PASSWORD" in healthcheck
        assert "grep -q PONG" in healthcheck, (
            "redis-cli NOAUTH durumunda 0 döndürebilir; yalnızca gerçek PONG "
            "başarılı sayılmalı."
        )

    def test_production_limiter_cannot_fall_back_to_memory(self):
        config_source = _read_project_file("app/core/config.py")

        assert 'os.getenv("RATELIMIT_STORAGE_URI", "memory://")' in config_source
        assert 'Config.FLASK_ENV == "production"' in config_source
        assert 'Config.RATELIMIT_STORAGE_URI.startswith("memory")' in config_source
        assert "RATELIMIT_STORAGE_URI=memory:// production'da kabul edilemez" in (
            config_source
        )


# ── Test altyapısı ─────────────────────────────────────────────────────────


@dataclass
class RedisEndpoint:
    name: str
    host: str
    port: int
    password: str = field(repr=False)

    def client(self, db: int) -> redis.Redis:
        return redis.Redis(
            host=self.host,
            port=self.port,
            password=self.password,
            db=db,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )


@dataclass
class AccessEntry:
    pid: int
    status: int
    method: str
    path: str


@dataclass
class QuotaCycle:
    token: str
    successes: int
    blocked: int
    blocked_response: requests.Response
    worker_pids: set[int]
    entries: list[AccessEntry]


@dataclass
class GunicornStack:
    app_name: str
    base_url: str
    port: int
    session: requests.Session
    mongo_client: MongoClient
    mongo_db: Any
    db_name: str
    redis_endpoint: RedisEndpoint
    network: str
    docker_env: dict[str, str]
    image: str
    master_pid: int
    worker_pids: list[int]

    # Önceki Redis test modülündeki yardımcılar bu iki üyeyi kullanır.
    def url(self, index: int = 0) -> str:
        return self.base_url


def _require(result: subprocess.CompletedProcess, what: str):
    if result.returncode != 0:
        pytest.fail(f"{what}: " + _tail(result.stderr or result.stdout))
    return result


def _docker_exec(
    env: dict[str, str],
    name: str,
    args: list[str],
    input_text: str | None = None,
    timeout: float = 120,
) -> subprocess.CompletedProcess:
    command = ["docker", "exec"]
    if input_text is not None:
        command.append("-i")
    command.extend([name, *args])
    return subprocess.run(
        command,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def _docker_logs(env: dict[str, str], name: str) -> str:
    result = _docker(["logs", name], env)
    return (result.stdout or "") + "\n" + (result.stderr or "")


def _port_for(env: dict[str, str], name: str, container_port: int) -> int:
    result = _require(
        _docker(["port", name, f"{container_port}/tcp"], env),
        f"{name} port eşlemesi okunamadı",
    )
    lines = [
        line.strip()
        for line in (result.stdout or "").splitlines()
        if line.strip().startswith("127.0.0.1:")
    ]
    if not lines:
        pytest.fail(f"{name} yalnızca loopback'e publish edilmedi: {result.stdout!r}")
    return int(lines[0].rsplit(":", 1)[1])


def _tcp_open(host: str, port: int, timeout: float = 0.5) -> bool:
    import socket

    sock = socket.socket()
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _mongo_ping(client: MongoClient) -> bool:
    try:
        return bool(client.admin.command("ping").get("ok"))
    except Exception:
        return False


def _redis_ping(endpoint: RedisEndpoint) -> bool:
    client = endpoint.client(0)
    try:
        return bool(client.ping())
    except redis.RedisError:
        return False
    finally:
        client.close()


def _wait_health(base_url: str, logs_fn, timeout: float = 120) -> None:
    last: dict[str, Any] = {"error": "henüz yanıt yok"}
    session = requests.Session()
    session.trust_env = False

    def _check() -> bool:
        try:
            resp = session.get(
                base_url + "/health",
                timeout=5,
                headers={"Connection": "close"},
            )
        except requests.RequestException as exc:
            last["error"] = type(exc).__name__
            return False
        last["status"] = resp.status_code
        if resp.status_code != 200:
            return False
        try:
            payload = resp.json()
        except ValueError:
            return False
        last["app_status"] = payload.get("status")
        return payload.get("status") in ("healthy", "ok", "degraded")

    try:
        _wait_until(_check, timeout=timeout, message="Gunicorn /health hazır olmadı")
    except AssertionError as exc:
        raise AssertionError(
            f"{exc}; son /health={last!r}\nGunicorn log:\n"
            f"{_redact(_tail(logs_fn(), 4000))}"
        ) from None
    finally:
        session.close()


_WORKER_SCRIPT = r"""
import json
import os

rows = []
for entry in os.listdir("/proc"):
    if not entry.isdigit():
        continue
    pid = int(entry)
    if pid == os.getpid():
        continue
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as handle:
            raw = handle.read()
        cmd = raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()
    except OSError:
        continue
    if "gunicorn" not in cmd:
        continue
    try:
        with open("/proc/%d/stat" % pid, "r") as handle:
            stat = handle.read()
    except OSError:
        continue
    tail = stat.rsplit(")", 1)[-1].split()
    ppid = int(tail[1]) if len(tail) > 1 else -1
    rows.append({"pid": pid, "ppid": ppid, "cmd": cmd[:160]})

masters = [row for row in rows if row["ppid"] == 0 or row["pid"] == 1]
master = masters[0] if masters else None
alive = False
if master is not None:
    try:
        os.kill(master["pid"], 0)
        alive = True
    except OSError:
        alive = False

print("__INSPECT__" + json.dumps(
    {
        "processes": rows,
        "master_pid": master["pid"] if master else None,
        "master_alive": alive,
    }
))
"""

_STORAGE_SCRIPT = r"""
import json
import os

from app import app, limiter

print("__INSPECT__" + json.dumps(
    {
        "storage": type(limiter._storage).__name__,
        "limiter_enabled": bool(limiter.enabled),
        "testing": bool(app.config.get("TESTING")),
        "flask_env": app.config.get("FLASK_ENV"),
        "ratelimit_uri_is_redis": str(
            app.config.get("RATELIMIT_STORAGE_URI", "")
        ).startswith("redis://"),
        "gunicorn_workers": os.environ.get("GUNICORN_WORKERS"),
    }
))
"""


def _inspect(env: dict[str, str], name: str, script: str, what: str) -> dict:
    result = _docker_exec(env, name, ["python", "-"], script, timeout=120)
    _require(result, what)
    for line in (result.stdout or "").splitlines():
        if line.startswith("__INSPECT__"):
            return json.loads(line[len("__INSPECT__") :])
    raise AssertionError(
        f"{what}: inceleme çıktısı bulunamadı.\n"
        + _tail((result.stderr or "") + (result.stdout or ""))
    )


def _process_snapshot(env: dict[str, str], name: str) -> dict:
    return _inspect(env, name, _WORKER_SCRIPT, "Çalışan Gunicorn süreçleri okunamadı")


def _storage_snapshot(env: dict[str, str], name: str) -> dict:
    return _inspect(env, name, _STORAGE_SCRIPT, "Limiter storage bilgisi okunamadı")


def _split_workers(snapshot: dict) -> tuple[int | None, list[int]]:
    processes = snapshot.get("processes") or []
    master_pid = snapshot.get("master_pid")
    workers = sorted(
        row["pid"]
        for row in processes
        if master_pid is not None
        and row["ppid"] == master_pid
        and row["pid"] != master_pid
    )
    return master_pid, workers


def _wait_workers(
    env: dict[str, str], name: str, expected: int, timeout: float = 90
) -> tuple[int, list[int]]:
    last: Any = None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snapshot = _process_snapshot(env, name)
        master_pid, workers = _split_workers(snapshot)
        last = (master_pid, workers, snapshot.get("master_alive"))
        if snapshot.get("master_alive") and len(workers) >= expected:
            return master_pid, workers
        time.sleep(0.5)
    raise AssertionError(
        f"Gunicorn master + {expected} ayrı worker doğrulanamadı: {last!r}"
    )


def _access_entries(log_text: str) -> list[AccessEntry]:
    entries: list[AccessEntry] = []
    for line in log_text.splitlines():
        match = _ACCESS_RE.match(line.strip())
        if match:
            entries.append(
                AccessEntry(
                    pid=int(match.group(1)),
                    status=int(match.group(2)),
                    method=match.group(3),
                    path=match.group(4),
                )
            )
    return entries


def _access_count(stack: GunicornStack) -> int:
    return len(_access_entries(_docker_logs(stack.docker_env, stack.app_name)))


def _access_slice(
    stack: GunicornStack, start: int, expected: int, timeout: float = 15
) -> list[AccessEntry]:
    deadline = time.monotonic() + timeout
    while True:
        entries = _access_entries(_docker_logs(stack.docker_env, stack.app_name))
        if len(entries) >= start + expected or time.monotonic() > deadline:
            return entries[start:]
        time.sleep(0.2)


# ── HTTP yardımcıları (her istek yeni TCP bağlantısı) ──────────────────────


def _fresh_request(
    stack: GunicornStack,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
) -> requests.Response:
    session = requests.Session()
    session.trust_env = False
    request_headers = {"Connection": "close"}
    if payload is not None:
        request_headers["Content-Type"] = "application/json"
    if token is not None:
        request_headers["Authorization"] = f"Bearer {token}"
    if headers:
        request_headers.update(headers)
    try:
        return session.request(
            method,
            stack.base_url + path,
            json=payload,
            headers=request_headers,
            timeout=timeout,
        )
    finally:
        session.close()


def _chat_once(
    stack: GunicornStack,
    token: str,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
) -> requests.Response:
    if payload is None:
        payload = {"query": "merhaba"}
    return _fresh_request(
        stack, "POST", "/api/ai/chat/", payload, token=token, headers=headers
    )


def _confirm_once(
    stack: GunicornStack,
    token: str,
    confirmation_token: str,
    headers: dict[str, str] | None = None,
) -> requests.Response:
    return _fresh_request(
        stack,
        "POST",
        "/api/ai/chat/confirm",
        {"confirmation_token": confirmation_token},
        token=token,
        headers=headers,
    )


def _health_once(stack: GunicornStack, client_ip: str) -> requests.Response:
    return _fresh_request(
        stack,
        "GET",
        "/health",
        headers={"X-Forwarded-For": client_ip},
    )


def _parallel(callables: list) -> list:
    if not callables:
        return []
    with ThreadPoolExecutor(max_workers=len(callables)) as pool:
        futures = [pool.submit(callable_) for callable_ in callables]
        return [future.result() for future in futures]


def _reset_epoch(response: requests.Response) -> int | None:
    raw = response.headers.get("X-RateLimit-Reset")
    if raw is None:
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


def _sleep_until(epoch: int | None, cap: float = 75) -> None:
    if epoch is None:
        time.sleep(1)
        return
    delay = epoch - time.time()
    if delay > 0:
        time.sleep(min(delay + 1.0, cap))


# ── Fixture'lar ────────────────────────────────────────────────────────────


@pytest.fixture(scope="session")
def docker_env() -> dict[str, str]:
    if os.environ.get(GATE_ENV) != "1":
        pytest.skip(
            f"{GATE_ENV}=1 ayarlanmadığı için gerçek Gunicorn dağıtım "
            "testleri atlandı"
        )
    if shutil.which("docker") is None:
        pytest.fail("docker CLI bulunamadı; gerçek Gunicorn container'ı başlatılamaz.")

    env = dict(os.environ)
    info = _docker(["info", "--format", "{{.ServerVersion}}"], env)
    if info.returncode != 0:
        pytest.fail(
            "Docker daemon erişilemiyor; gerçek Gunicorn başlatılamaz: "
            + _tail(info.stderr or info.stdout)
        )

    for image in (REDIS_IMAGE, MONGO_IMAGE):
        inspected = _docker(["image", "inspect", image], env)
        if inspected.returncode != 0:
            pytest.fail(
                f"{image} yerelde bulunamadı. Bu test yeni imaj indirmez; "
                "gerçek Gunicorn/Redis/Mongo doğrulaması yapılamaz. "
                + _tail(inspected.stderr or inspected.stdout)
            )
    return env


@pytest.fixture(scope="session")
def app_image(docker_env: dict[str, str]) -> str:
    override = os.environ.get(IMAGE_ENV)
    if override:
        inspected = _docker(["image", "inspect", override], docker_env)
        if inspected.returncode != 0:
            pytest.fail(
                f"{IMAGE_ENV}={override} yerelde bulunamadı: "
                + _tail(inspected.stderr or inspected.stdout)
            )
        print(f"GUNICORN_IMAGE source=override tag={override}")
        return override

    base_local = _docker(["image", "inspect", BASE_IMAGE], docker_env).returncode == 0
    tag = f"tarim-grn-e2e:{uuid.uuid4().hex[:10]}"
    started = time.monotonic()
    result = _docker(
        [
            "build",
            "--file",
            str(PROJECT_ROOT / "docker" / "Dockerfile.prod"),
            "--tag",
            tag,
            str(PROJECT_ROOT),
        ],
        docker_env,
        timeout=900,
    )
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        pytest.fail(
            "Uygulama imajı docker/Dockerfile.prod'dan derlenemedi: "
            + _tail(result.stderr or result.stdout, 4000)
        )
    print(
        f"GUNICORN_IMAGE source=build tag={tag} elapsed={elapsed:.1f}s "
        f"base_image_local={base_local}"
    )
    try:
        yield tag
    finally:
        _docker(["image", "rm", "-f", tag], docker_env)


@pytest.fixture(scope="session")
def gunicorn_stack(docker_env: dict[str, str], app_image: str) -> GunicornStack:
    run_id = uuid.uuid4().hex[:10]
    network = f"tarim-grn-net-{run_id}"
    redis_name = f"tarim-grn-redis-{run_id}"
    mongo_name = f"tarim-grn-mongo-{run_id}"
    app_name = f"tarim-grn-app-{run_id}"
    db_name = f"tarim_grn_e2e_{run_id}"
    redis_password = secrets.token_hex(16)
    secret_key = secrets.token_hex(32)

    created_containers: list[str] = []
    mongo_client: MongoClient | None = None
    session = requests.Session()
    session.trust_env = False
    endpoint: RedisEndpoint | None = None

    try:
        _require(
            _docker(["network", "create", "--driver", "bridge", network], docker_env),
            "Geçici Docker ağı oluşturulamadı",
        )

        _require(
            _docker(
                [
                    "run",
                    "-d",
                    "--name",
                    redis_name,
                    "--network",
                    network,
                    "-p",
                    "127.0.0.1::6379",
                    REDIS_IMAGE,
                    "redis-server",
                    "--save",
                    "",
                    "--appendonly",
                    "no",
                    "--maxmemory",
                    "64mb",
                    "--maxmemory-policy",
                    "allkeys-lru",
                    "--requirepass",
                    redis_password,
                ],
                docker_env,
            ),
            "Geçici Redis container'ı başlatılamadı",
        )
        created_containers.append(redis_name)
        redis_port = _port_for(docker_env, redis_name, 6379)
        endpoint = RedisEndpoint(
            name=redis_name,
            host="127.0.0.1",
            port=redis_port,
            password=redis_password,
        )
        _wait_until(
            lambda: _redis_ping(endpoint),
            timeout=60,
            message="Geçici Redis PING yanıtı vermedi",
        )

        _require(
            _docker(
                [
                    "run",
                    "-d",
                    "--name",
                    mongo_name,
                    "--network",
                    network,
                    "-p",
                    "127.0.0.1::27017",
                    MONGO_IMAGE,
                    "mongod",
                    "--bind_ip_all",
                    "--wiredTigerCacheSizeGB",
                    "0.25",
                ],
                docker_env,
            ),
            "Geçici Mongo container'ı başlatılamadı",
        )
        created_containers.append(mongo_name)
        mongo_port = _port_for(docker_env, mongo_name, 27017)
        mongo_client = MongoClient(
            f"mongodb://127.0.0.1:{mongo_port}/?directConnection=true",
            serverSelectionTimeoutMS=1000,
        )
        _wait_until(
            lambda: _mongo_ping(mongo_client),
            timeout=120,
            message="Geçici Mongo hazır olmadı",
        )
        mongo_db = mongo_client[db_name]

        app_result = _docker(
            [
                "run",
                "-d",
                "--name",
                app_name,
                "--network",
                network,
                "-p",
                "127.0.0.1::8000",
                "-e",
                "FLASK_ENV=production",
                "-e",
                "TESTING=false",
                "-e",
                f"SECRET_KEY={secret_key}",
                "-e",
                "CORS_ORIGINS=http://127.0.0.1:8000",
                "-e",
                "SESSION_COOKIE_SECURE=true",
                "-e",
                "SESSION_COOKIE_HTTPONLY=true",
                "-e",
                "SESSION_COOKIE_SAMESITE=Lax",
                "-e",
                "FORCE_HTTPS=false",
                "-e",
                "TRUST_PROXY=true",
                "-e",
                f"MONGO_URI=mongodb://{mongo_name}:27017/",
                "-e",
                f"MONGO_DB_NAME={db_name}",
                "-e",
                f"REDIS_URL=redis://:{redis_password}@{redis_name}:6379/{CACHE_DB}",
                "-e",
                (
                    f"RATELIMIT_STORAGE_URI=redis://:{redis_password}"
                    f"@{redis_name}:6379/{LIMIT_DB}"
                ),
                "-e",
                "SOCKETIO_MESSAGE_QUEUE=",
                "-e",
                "SOCKETIO_ASYNC_MODE=threading",
                "-e",
                "SCHEDULER_ENABLED=false",
                "-e",
                "SMTP_SERVER=localhost",
                "-e",
                "SMTP_PORT=1",
                "-e",
                "WEATHER_API_KEY=gunicorn-e2e-placeholder",
                "-e",
                "AI_LLM_ENABLED=false",
                "-e",
                "GUNICORN_BIND=0.0.0.0:8000",
                "-e",
                f"GUNICORN_WORKERS={WORKERS}",
                "-e",
                "GUNICORN_THREADS=8",
                "-e",
                "GUNICORN_TIMEOUT=120",
                "-e",
                "HOME=/tmp",
                "-e",
                "LOG_DIR=/tmp/logs",
                "-e",
                "LOG_LEVEL=INFO",
                "-e",
                "PYTHONUNBUFFERED=1",
                app_image,
                "gunicorn",
                "-c",
                "docker/gunicorn.conf.py",
                "--workers",
                str(WORKERS),
                "--access-logformat",
                "%(p)s %(s)s %(m)s %(U)s %(q)s",
                "wsgi:app",
            ],
            docker_env,
            timeout=120,
        )
        _require(app_result, "Geçici Gunicorn uygulama container'ı başlatılamadı")
        created_containers.append(app_name)

        app_port = _port_for(docker_env, app_name, 8000)
        base_url = f"http://127.0.0.1:{app_port}"
        _wait_until(
            lambda: _tcp_open("127.0.0.1", app_port),
            timeout=120,
            message="Gunicorn portu bağlantı kabul etmedi",
        )
        _wait_health(
            base_url,
            lambda: _docker_logs(docker_env, app_name),
            timeout=120,
        )

        master_pid, worker_pids = _wait_workers(
            docker_env, app_name, WORKERS, timeout=90
        )
        log_text = _docker_logs(docker_env, app_name)
        spawned = {
            int(match.group(1))
            for match in re.finditer(r"Worker spawned \(pid: (\d+)\)", log_text)
        }
        missing = set(worker_pids) - spawned
        if missing:
            raise AssertionError(
                "Gunicorn boot log'unda worker PID'leri görünmüyor: "
                f"workers={worker_pids} spawned={sorted(spawned)}"
            )

        storage = _storage_snapshot(docker_env, app_name)
        if storage.get("storage") != "RedisStorage":
            raise AssertionError(f"Limiter storage gerçek Redis değil: {storage!r}")
        if storage.get("limiter_enabled") is not True:
            raise AssertionError(f"Limiter kapalı: {storage!r}")
        if storage.get("testing") is not False:
            raise AssertionError(f"TESTING=false değil: {storage!r}")
        if storage.get("flask_env") != "production":
            raise AssertionError(f"FLASK_ENV production değil: {storage!r}")
        if storage.get("ratelimit_uri_is_redis") is not True:
            raise AssertionError(f"RATELIMIT_STORAGE_URI Redis değil: {storage!r}")

        stack = GunicornStack(
            app_name=app_name,
            base_url=base_url,
            port=app_port,
            session=session,
            mongo_client=mongo_client,
            mongo_db=mongo_db,
            db_name=db_name,
            redis_endpoint=endpoint,
            network=network,
            docker_env=docker_env,
            image=app_image,
            master_pid=master_pid,
            worker_pids=worker_pids,
        )

        # Her iki worker'ın gerçekten HTTP trafiği aldığını kanıtla. /health
        # limiter'dan muaf; her istek benzersiz X-Forwarded-For ve yeni TCP
        # bağlantısı kullanır.
        seen: set[int] = set()
        for round_index in range(4):
            calls = [
                (
                    lambda offset=offset, round_index=round_index: _health_once(
                        stack,
                        f"198.51.100.{(round_index * 40 + offset) % 250 + 1}",
                    )
                )
                for offset in range(24)
            ]
            _parallel(calls)
            seen = {
                entry.pid
                for entry in _access_entries(_docker_logs(docker_env, app_name))
                if entry.path == "/health"
            }
            if set(worker_pids).issubset(seen):
                break
        if not set(worker_pids).issubset(seen):
            raise AssertionError(
                "Her iki Gunicorn worker'ı HTTP isteği almadı: "
                f"workers={worker_pids} access_log_pids={sorted(seen)}\n"
                + _redact(_tail(_docker_logs(docker_env, app_name), 4000))
            )
        print(
            f"GUNICORN_TOPOLOGY master_pid={master_pid} "
            f"worker_pids={worker_pids} online={storage.get('gunicorn_workers')}"
        )

        yield stack
    finally:
        session.close()
        if mongo_client is not None:
            try:
                mongo_client.drop_database(db_name)
            except Exception as exc:  # teardown asla asıl hatayı maskelememeli
                print(
                    f"GUNICORN_CLEANUP_WARNING mongo_drop_failed={type(exc).__name__}"
                )
            finally:
                mongo_client.close()
        for name in reversed(created_containers):
            _docker(["rm", "-f", name], docker_env, timeout=60)
        network_removed = (
            _docker(["network", "rm", network], docker_env, timeout=60).returncode == 0
        )

        leftovers = _docker(
            [
                "ps",
                "-a",
                "--filter",
                "name=tarim-grn-",
                "--format",
                "{{.Names}}",
            ],
            docker_env,
            timeout=30,
        )
        remaining = [
            line.strip()
            for line in (leftovers.stdout or "").splitlines()
            if run_id in line
        ]
        if remaining:
            print(f"GUNICORN_CLEANUP_WARNING leftover_containers={remaining}")
        print(
            f"GUNICORN_CLEANUP run_id={run_id} containers_removed=true "
            f"network_removed={network_removed}"
        )


# ── Dağıtık senaryolar ─────────────────────────────────────────────────────


def _run_chat_quota_cycle(
    stack: GunicornStack,
    prefix: str,
    chat_headers: dict[str, str] | None = None,
) -> QuotaCycle:
    """30 eşzamanlı başarılı + 10 eşzamanlı 429 üretir.

    Eşzamanlı dalgalar, tek bir keep-alive bağlantısına güvenmeden her iki
    worker'ı da trafiğe sokar. Sabit pencere sınırına denk gelinirse (ilk
    dalgada 429 veya ikinci dalgada 200) taze kullanıcıyla yeniden denenir.
    """
    failures: list[Any] = []
    for attempt in range(3):
        token, _email = _register_and_login(
            stack, f"{prefix}-{attempt}-{uuid.uuid4().hex[:6]}"
        )
        start = _access_count(stack)

        first = _parallel(
            [
                lambda token=token: _chat_once(stack, token, chat_headers)
                for _ in range(CHAT_LIMIT)
            ]
        )
        second = _parallel(
            [
                lambda token=token: _chat_once(stack, token, chat_headers)
                for _ in range(10)
            ]
        )
        responses = first + second
        statuses = [response.status_code for response in responses]

        entries = _access_slice(stack, start, CHAT_LIMIT + 10)
        chat_entries = [
            entry
            for entry in entries
            if entry.method == "POST" and entry.path == "/api/ai/chat/"
        ]
        successes = [entry for entry in chat_entries if entry.status == 200]
        blocked = [entry for entry in chat_entries if entry.status == 429]
        worker_pids = {entry.pid for entry in chat_entries}

        observed = (
            statuses == [200] * CHAT_LIMIT + [429] * 10
            and len(chat_entries) == CHAT_LIMIT + 10
            and len(successes) == CHAT_LIMIT
            and len(blocked) == 10
        )
        if observed and len(worker_pids) >= 2:
            return QuotaCycle(
                token=token,
                successes=len(successes),
                blocked=len(blocked),
                blocked_response=second[0],
                worker_pids=worker_pids,
                entries=chat_entries,
            )
        failures.append(
            {
                "attempt": attempt,
                "statuses": sorted(set(statuses)),
                "entries": len(chat_entries),
                "worker_pids": sorted(worker_pids),
            }
        )
    pytest.fail(
        "Redis kotası iki worker arasında paylaşılmış olarak gözlenemedi "
        f"(30x200 + 10x429): {failures!r}"
    )


def test_chat_quota_is_shared_across_real_gunicorn_workers(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    cycle = _run_chat_quota_cycle(stack, "quota")

    assert cycle.successes == CHAT_LIMIT
    assert cycle.blocked == 10
    _assert_safe_429(cycle.blocked_response, CHAT_LIMIT)

    per_worker: dict[int, dict[int, int]] = {}
    for entry in cycle.entries:
        bucket = per_worker.setdefault(entry.pid, {})
        bucket[entry.status] = bucket.get(entry.status, 0) + 1
    print(
        f"GUNICORN_QUOTA successes={cycle.successes} blocked={cycle.blocked} "
        f"worker_pids={sorted(cycle.worker_pids)} per_worker={per_worker}"
    )


def test_user_quota_isolation_same_ip_across_workers(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    failures: list[Any] = []

    for attempt in range(3):
        shared_ip = f"203.0.113.{70 + attempt}"
        headers = {"X-Forwarded-For": shared_ip}

        cycle = _run_chat_quota_cycle(stack, f"isoa-{attempt}", chat_headers=headers)
        token_b, _email_b = _register_and_login(
            stack, f"isob-{attempt}", client_ip=shared_ip
        )

        responses_b = _parallel(
            [lambda: _chat_once(stack, token_b, headers) for _ in range(5)]
        )
        blocked_b = [
            response for response in responses_b if response.status_code != 200
        ]
        if blocked_b:
            pytest.fail(
                "A'nın kotası doluyken aynı IP'den B kendi anahtarıyla "
                "çalışamadı (kullanıcı izolasyonu bozuk): "
                f"{[response.status_code for response in responses_b]}"
            )

        a_again = _chat_once(stack, cycle.token, headers)
        if a_again.status_code == 429:
            print(
                f"GUNICORN_ISOLATION shared_ip={shared_ip} "
                f"A_blocked=true B_success={len(responses_b)} "
                f"A_worker_pids={sorted(cycle.worker_pids)}"
            )
            return

        # Pencere sınırına denk gelindi; taze kullanıcılarla yeniden dene.
        failures.append(
            {
                "attempt": attempt,
                "a_again": a_again.status_code,
                "b": [response.status_code for response in responses_b],
            }
        )

    pytest.fail(f"A/B kota izolasyonu doğrulanamadı: {failures!r}")


def test_confirmation_limit_is_shared_and_429_does_not_mutate(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    token, email = _register_and_login(stack, "confirm")
    uid = _uid_of(stack.mongo_db, email)
    device_id = _insert_device(
        stack.mongo_db, uid, "Gunicorn Limit Sensörü", status="offline"
    )

    created = _chat_once(
        stack,
        token,
        payload={
            "tool": "set_device_status",
            "params": {"device_id": str(device_id), "status": "active"},
        },
    )
    assert created.status_code == 200, created.text[:300]
    body = created.json()
    assert body.get("requires_confirmation") is True
    confirmation_token = body["confirmation"]["token"]

    invalid_token = "x" * 40
    aligned = False
    for _attempt in range(2):
        invalid = _parallel(
            [
                lambda: _confirm_once(stack, token, invalid_token)
                for _ in range(CONFIRM_LIMIT)
            ]
        )
        assert all(response.status_code == 404 for response in invalid), (
            [response.status_code for response in invalid],
            [response.text[:120] for response in invalid][:3],
        )

        resets = {_reset_epoch(response) for response in invalid}
        if len(resets) == 1 and None not in resets:
            reset = resets.pop()
            if reset - time.time() >= 5:
                aligned = True
                break
            _sleep_until(reset)
        else:
            known = [epoch for epoch in resets if epoch is not None]
            _sleep_until(max(known) if known else None)

    assert aligned, (
        "Onay limiti penceresi hizalanamadı; 429'un mutation üretmediğini "
        "güvenli biçimde doğrulamak için yeterli süre kalmadı."
    )

    blocked = _confirm_once(stack, token, confirmation_token)
    _assert_safe_429(blocked, CONFIRM_LIMIT)

    # 429 hiçbir mutation üretmemeli ve onay tokenini tüketmemeli.
    assert stack.mongo_db.devices.find_one({"_id": device_id})["status"] == "offline"
    assert (
        stack.mongo_db.ai_chat_confirmations.find_one({"user_id": uid, "used": True})
        is None
    )
    assert (
        stack.mongo_db.ai_chat_confirmations.find_one({"user_id": uid, "used": False})
        is not None
    )
    print(
        f"GUNICORN_CONFIRM limit={CONFIRM_LIMIT} blocked=true "
        "mutation=false token_consumed=false"
    )


def test_invalid_auth_401_does_not_consume_authenticated_quota(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack

    invalid = _parallel(
        [lambda: _chat_once(stack, "gecersiz-token") for _ in range(CHAT_LIMIT + 5)]
    )
    statuses = [response.status_code for response in invalid]
    assert statuses == [401] * (CHAT_LIMIT + 5), (
        "Kimlik doğrulama limiter'dan önce çalışmalı; aksi halde 30 istekten "
        f"sonrası 429 olurdu: {sorted(set(statuses))}"
    )

    # 35 başarısız kimlik doğrulama gerçek kullanıcının kotasını tüketmemeli.
    cycle = _run_chat_quota_cycle(stack, "authorder")
    assert cycle.successes == CHAT_LIMIT
    assert cycle.blocked == 10
    print(
        f"GUNICORN_AUTH_ORDER invalid_401={len(invalid)} "
        f"authenticated_success={cycle.successes} blocked={cycle.blocked}"
    )


def test_429_headers_are_safe_and_do_not_leak_secrets(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    cycle = _run_chat_quota_cycle(stack, "headers")
    response = cycle.blocked_response

    _assert_safe_429(response, CHAT_LIMIT)
    _assert_no_internal_leak(response)

    password = stack.redis_endpoint.password
    assert password not in response.text
    for value in response.headers.values():
        assert password not in value

    lowered = response.text.lower()
    for marker in (
        "redis://",
        "rediss://",
        "traceback",
        "stack trace",
        "api_key",
        "api key",
        "secret_key",
    ):
        assert marker not in lowered, f"429 yanıtı iç detay sızdırdı: {marker!r}"
    print(
        f"GUNICORN_429 retry_after={response.headers.get('Retry-After')} "
        f"limit={response.headers.get('X-RateLimit-Limit')} "
        f"remaining={response.headers.get('X-RateLimit-Remaining')}"
    )


# ── Runtime doğrulamaları ─────────────────────────────────────────────────


def test_two_gunicorn_workers_run_and_share_redis_storage(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    snapshot = _process_snapshot(stack.docker_env, stack.app_name)
    master_pid, workers = _split_workers(snapshot)
    storage = _storage_snapshot(stack.docker_env, stack.app_name)

    assert snapshot.get("master_alive") is True
    assert master_pid == stack.master_pid
    assert len(workers) >= WORKERS, f"Beklenen en az {WORKERS} worker: {workers}"
    assert len(set(workers)) == len(workers), "Worker PID'leri benzersiz olmalı"

    assert storage.get("storage") == "RedisStorage"
    assert storage.get("limiter_enabled") is True
    assert storage.get("testing") is False
    assert storage.get("flask_env") == "production"
    assert storage.get("ratelimit_uri_is_redis") is True

    log_text = _docker_logs(stack.docker_env, stack.app_name)
    for worker_pid in workers:
        assert f"Worker spawned (pid: {worker_pid})" in log_text
    print(
        f"GUNICORN_RUNTIME master_alive=true master_pid={master_pid} "
        f"workers={workers} storage={storage.get('storage')} "
        f"testing={storage.get('testing')}"
    )


def test_limiter_redis_db_is_separated_and_healthcheck_requires_password(
    gunicorn_stack: GunicornStack,
):
    stack = gunicorn_stack
    limit_client = stack.redis_endpoint.client(LIMIT_DB)
    cache_client = stack.redis_endpoint.client(CACHE_DB)
    try:
        if limit_client.dbsize() == 0:
            token, _email = _register_and_login(stack, "dbsep")
            assert _chat_once(stack, token).status_code == 200

        _wait_until(
            lambda: limit_client.dbsize() > 0,
            timeout=10,
            message="Limiter Redis DB'sinde anahtar oluşmadı",
        )
        limit_keys = list(limit_client.scan_iter())
        assert limit_keys, "Limiter Redis DB'si boş"
        assert not any(
            cache_client.exists(key) for key in limit_keys
        ), "Limiter anahtarları Redis DB 0 (cache) ile paylaşılmamalı"
    finally:
        limit_client.close()
        cache_client.close()

    # Parolayı argv'ye koymadan redis-cli'a stdin üzerinden gönder.
    unauthenticated = _docker_exec(
        stack.docker_env,
        stack.redis_endpoint.name,
        ["redis-cli"],
        input_text="PING\n",
    )
    authenticated = _docker_exec(
        stack.docker_env,
        stack.redis_endpoint.name,
        ["redis-cli"],
        input_text=f"AUTH {stack.redis_endpoint.password}\nPING\n",
    )

    unauth_text = (unauthenticated.stdout or "") + (unauthenticated.stderr or "")
    auth_text = (authenticated.stdout or "") + (authenticated.stderr or "")
    assert "PONG" in auth_text, f"Parolalı PING başarısız: {auth_text!r}"
    assert "PONG" not in unauth_text, (
        "Parolasız Redis sağlıklı görünmemeli (NOAUTH beklenirdi): " f"{unauth_text!r}"
    )
    print(
        f"GUNICORN_REDIS limit_db={LIMIT_DB} separated=true "
        "healthcheck_without_password=not_healthy"
    )
