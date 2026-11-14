"""Gerçek Redis + iki bağımsız uygulama süreci ile dağıtık rate limit testleri.

Gate: ``RUN_AI_CHATBOT_REDIS_E2E=1``

Amaç, önceki turda kapatılamayan üretim doğrulamasını tamamlamaktır: rate
limiter sayacının tek süreç belleğinde değil, gerçek Redis'te tutulduğunu ve
birden fazla uygulama sürecinin aynı kullanıcı kotasını paylaştığını kanıtlamak.

Test topolojisi
---------------
- Docker'da **zaten yerel olarak bulunan** ``redis:7-alpine`` imajından geçici,
  benzersiz isimli bir container başlatılır. Yeni imaj indirilmez. Port yalnızca
  ``127.0.0.1`` üzerine publish edilir (``-p 127.0.0.1::6379``).
- İki bağımsız Python/Werkzeug süreci ayrı boş loopback portlarında çalışır.
  İkisi de aynı geçici Redis URI'sini (db 9) ve aynı izole Mongo test DB'sini
  kullanır. ``TESTING`` kapalıdır; limiter her süreçte açıktır ve storage'ın
  ``RedisStorage`` olduğu süreç içinden doğrulanır.
- Varsayılan limitler (100/dk, 20/sn) yalnızca test sürecinde kaldırılır; uç
  bazlı sözleşme (chat 30, confirm 20) test edilir. Üretim yapılandırması
  değiştirilmez.
- Redis'e ``FLUSHALL``/``FLUSHDB`` gönderilmez; izolasyon benzersiz kullanıcı
  kimlikleriyle sağlanır. Cleanup başarısızlıkta da çalışır.

Gate yoksa testler açık gerekçeyle atlanır. Gate verilmiş ama Docker, imaj,
Redis veya uygulama süreci başlatılamıyorsa sessizce skip edilmez; anlaşılır
şekilde ``pytest.fail`` edilir. Mock/fakeredis kullanılmaz.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import redis
import requests
import yaml
from bson import ObjectId
from pymongo import MongoClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GATE_ENV = "RUN_AI_CHATBOT_REDIS_E2E"
REDIS_IMAGE = "redis:7-alpine"
STORAGE_DB = 9
CHAT_LIMIT = 30
CONFIRM_LIMIT = 20

_UNSAFE_MARKERS = (
    "traceback",
    "stack trace",
    "redis://",
    "rediss://",
    "pymongo",
    "password",
    "secret",
    "api_key",
    "api key",
)


# ── Üretim yapılandırması sözleşmesi (gate'siz çalışır) ───────────────────


def _read_project_file(relative: str) -> str:
    return (PROJECT_ROOT / relative).read_text(encoding="utf-8")


def _compose_prod() -> dict[str, Any]:
    return yaml.safe_load(_read_project_file("docker-compose.prod.yml"))


def _service_env(service: dict[str, Any]) -> dict[str, str]:
    environment = service.get("environment") or {}
    if isinstance(environment, list):
        return dict(item.split("=", 1) for item in environment if "=" in item)
    return {str(key): str(value) for key, value in environment.items()}


class TestProductionRedisConfiguration:
    """Üretim rate limit depolamasının gerçek Redis'e bağlı olduğunu kilitler."""

    def test_api_uses_redis_service_on_both_compose_and_env_template(self):
        compose = _compose_prod()
        api_env = _service_env(compose["services"]["api"])
        uri = api_env["RATELIMIT_STORAGE_URI"]

        expected = "redis://:${REDIS_PASSWORD}@redis:6379/1"
        assert uri == expected, (
            "api servisi RATELIMIT_STORAGE_URI değeri Redis servisini, "
            "environment üzerinden gelen parolayı ve db 1'i göstermeli."
        )
        assert "localhost" not in uri
        assert not uri.startswith("memory")

        env_template = _read_project_file(".env.prod.example")
        assert f"RATELIMIT_STORAGE_URI={expected}" in env_template

    def test_ratelimit_db_is_isolated_from_cache_and_socketio(self):
        compose = _compose_prod()
        api_env = _service_env(compose["services"]["api"])

        def _db(uri: str) -> str:
            return uri.rsplit("/", 1)[-1]

        assert _db(api_env["RATELIMIT_STORAGE_URI"]) == "1"
        assert _db(api_env["REDIS_URL"]) == "0"
        assert _db(api_env["SOCKETIO_MESSAGE_QUEUE"]) == "0", (
            "Limiter Redis DB'si cache/Socket.IO DB'siyle çakışmamalı."
        )

    def test_redis_service_is_networked_and_password_comes_from_env(self):
        compose = _compose_prod()
        redis_service = compose["services"]["redis"]
        api_service = compose["services"]["api"]

        assert "tarim-network" in redis_service["networks"]
        assert "tarim-network" in api_service["networks"]
        assert redis_service["image"].startswith("redis:")

        command = " ".join(redis_service["command"].split())
        assert "--requirepass" in command
        assert "${REDIS_PASSWORD" in command
        # Repoda plaintext parola bulunmamalı.
        assert "probe-secret" not in command
        assert "password123" not in command.lower()

        redis_env = redis_service.get("environment") or []
        redis_env_text = " ".join(redis_env) if isinstance(redis_env, list) else ""
        assert "REDIS_PASSWORD=${REDIS_PASSWORD" in redis_env_text, (
            "Healthcheck'in kimlik doğrulaması için parola container "
            "ortamına environment üzerinden verilmeli."
        )
        healthcheck = " ".join(redis_service["healthcheck"]["test"])
        assert "grep -q PONG" in healthcheck, (
            "redis-cli sunucu hatalarında 0 döndürebilir; healthcheck yalnızca "
            "gerçek PONG yanıtını başarılı saymalı."
        )

    def test_config_default_is_memory_so_production_fails_fast(self):
        config_source = _read_project_file("app/core/config.py")
        init_source = _read_project_file("app/__init__.py")

        # İki taraf da env yokken memory:// kullanmalı; böylece production'da
        # unutulan Redis URI'si validate_config() tarafından fail-fast yakalanır
        # ve limiter sessizce süreç-içi sayaca düşmez.
        assert 'os.getenv("RATELIMIT_STORAGE_URI", "memory://")' in config_source
        assert 'os.getenv("RATELIMIT_STORAGE_URI", "memory://")' in init_source

    def test_gunicorn_workers_are_configurable_and_share_redis(self):
        gunicorn = _read_project_file("docker/gunicorn.conf.py")
        compose = _compose_prod()
        api_env = _service_env(compose["services"]["api"])

        assert 'os.getenv("GUNICORN_WORKERS"' in gunicorn
        assert "GUNICORN_WORKERS" in api_env
        # Worker sayısı artırılsa bile sayaç Redis db 1 üzerinden paylaşılır.
        assert api_env["RATELIMIT_STORAGE_URI"].startswith("redis://")
        assert api_env["RATELIMIT_STORAGE_URI"].endswith("/1")


# ── Gerçek Redis + iki süreç altyapısı ─────────────────────────────────────


_HARNESS_SOURCE = """
import json
import os
import sys

from app import app as flask_app
from app import limiter

# TESTING kapali oldugu icin limiter zaten acik; yine de acikca dogrula.
limiter.enabled = True
# Varsayilan limitler (100/dk, 20/sn) uc bazli sozlesmeyi golgeleyebilir.
# Yalnizca bu test surecinde kaldirilir; uretim yapilandirmasi degismez.
limiter.limit_manager.set_default_limits([])

from werkzeug.serving import make_server

server = make_server("127.0.0.1", int(sys.argv[1]), flask_app, threaded=True)
payload = {
    "ready": True,
    "limiter_enabled": bool(limiter.enabled),
    "storage": type(limiter._storage).__name__,
    "testing": bool(flask_app.config.get("TESTING")),
    "pid": os.getpid(),
}
with open(sys.argv[2], "w", encoding="utf-8") as handle:
    json.dump(payload, handle)
print(json.dumps(payload), flush=True)
server.serve_forever()
"""


def _tail(text: str, limit: int = 3000) -> str:
    text = (text or "").strip()
    return text[-limit:]


def _tail_file(path: Path, limit: int = 3000) -> str:
    try:
        return _tail(path.read_text(encoding="utf-8", errors="replace"), limit)
    except OSError:
        return "<log okunamadi>"


def _docker(args: list[str], env: dict[str, str], timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def _wait_until(check, timeout: float, message: str, interval: float = 0.1):
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            value = check()
            if value:
                return value
        except Exception as exc:  # pragma: no cover - yalnizca teshis icin
            last_error = exc
        time.sleep(interval)
    raise AssertionError(f"{message} (timeout {timeout:.0f}s, son hata: {last_error!r})")


def _free_port() -> int:
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def _port_accepts(host: str, port: int) -> bool:
    sock = socket.socket()
    sock.settimeout(0.5)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


@dataclass
class RedisServer:
    name: str
    host: str
    port: int
    uri: str
    client: redis.Redis
    docker_env: dict[str, str]

    def stop(self) -> None:
        result = _docker(["stop", self.name], self.docker_env)
        if result.returncode != 0:
            raise AssertionError(
                "Gecici Redis durdurulamadi: " + _tail(result.stderr or result.stdout)
            )
        _wait_until(
            lambda: not _port_accepts(self.host, self.port),
            timeout=30,
            message="Redis portu kapanmadi",
        )

    def start(self) -> None:
        """Redis'i ayni loopback portunda yeniden ayaga kaldirir.

        Docker Desktop (Windows) ``docker start`` sonrasinda ephemeral
        (``-p 127.0.0.1::6379``) port eslemesini geri getirmiyor; container
        "running" gorunse de host portu baglanti kabul etmiyor. Bu nedenle
        durdurulan container silinip ayni onceden ayrilmis port uzerinde
        yeniden olusturulur. Boylece uygulama sureclerinin kullandigi URI
        (``redis://127.0.0.1:<port>/9``) degismeden toparlanma dogrulanir.
        """
        _docker(["rm", "-f", self.name], self.docker_env)
        result = _docker(
            [
                "run",
                "-d",
                "--name",
                self.name,
                "-p",
                f"{self.host}:{self.port}:6379",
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
            ],
            self.docker_env,
        )
        if result.returncode != 0:
            raise AssertionError(
                "Gecici Redis yeniden baslatilamadi: "
                + _tail(result.stderr or result.stdout)
            )
        fresh = self._new_client()
        try:
            _wait_until(
                lambda: _ping(fresh),
                timeout=60,
                message="Redis yeniden basladiktan sonra PING alinamadi",
            )
        finally:
            fresh.close()

    def _new_client(self) -> redis.Redis:
        return redis.Redis(
            host=self.host,
            port=self.port,
            db=STORAGE_DB,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )


def _ping(client: redis.Redis) -> bool:
    try:
        return bool(client.ping())
    except redis.RedisError:
        return False


@dataclass
class AppProcess:
    base_url: str
    proc: subprocess.Popen
    log_path: Path
    port: int
    ready: dict[str, Any]


@dataclass
class AppCluster:
    apps: list[AppProcess]
    session: requests.Session

    def url(self, index: int) -> str:
        return self.apps[index % len(self.apps)].base_url


@pytest.fixture(scope="session")
def docker_env() -> dict[str, str]:
    if os.environ.get(GATE_ENV) != "1":
        pytest.skip(
            f"{GATE_ENV}=1 ayarlanmadigi icin gercek Redis dagitim testleri atlandi"
        )
    if shutil.which("docker") is None:
        pytest.fail("docker CLI bulunamadi; gercek Redis container'i baslatilamaz.")

    config_dir = tempfile.mkdtemp(prefix="tarim-rl-docker-")
    env = {**os.environ, "DOCKER_CONFIG": config_dir}

    def _cleanup() -> None:
        shutil.rmtree(config_dir, ignore_errors=True)

    try:
        info = _docker(["info", "--format", "{{.ServerVersion}}"], env)
        if info.returncode != 0:
            pytest.fail(
                "Docker daemon erisilemiyor; gercek Redis baslatilamaz: "
                + _tail(info.stderr or info.stdout)
            )
        image = _docker(["image", "inspect", REDIS_IMAGE], env)
        if image.returncode != 0:
            pytest.fail(
                f"{REDIS_IMAGE} imaji yerelde yok. Yeni imaj indirilmeyecek; "
                "gercek Redis dogrulamasi yapilamaz. "
                + _tail(image.stderr or image.stdout)
            )
    except BaseException:
        _cleanup()
        raise

    yield env
    _cleanup()


@pytest.fixture(scope="session")
def redis_server(docker_env: dict[str, str]) -> RedisServer:
    name = f"tarim-rl-{uuid.uuid4().hex[:12]}"
    run = _docker(
        [
            "run",
            "-d",
            "--name",
            name,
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
        ],
        docker_env,
    )
    if run.returncode != 0:
        pytest.fail(
            "Gecici Redis container baslatilamadi: "
            + _tail(run.stderr or run.stdout)
        )

    server: RedisServer | None = None
    try:
        port_out = _docker(["port", name, "6379"], docker_env)
        if port_out.returncode != 0:
            raise AssertionError(
                "Redis port eslemesi okunamadi: "
                + _tail(port_out.stderr or port_out.stdout)
            )
        mapping = [
            line.strip()
            for line in (port_out.stdout or "").splitlines()
            if line.strip().startswith("127.0.0.1:")
        ]
        if not mapping:
            raise AssertionError(
                f"Redis yalnizca loopback'e publish edilmedi: {port_out.stdout!r}"
            )
        host, port_text = mapping[0].rsplit(":", 1)
        port = int(port_text)

        client = redis.Redis(
            host=host,
            port=port,
            db=STORAGE_DB,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        server = RedisServer(
            name=name,
            host=host,
            port=port,
            uri=f"redis://{host}:{port}/{STORAGE_DB}",
            client=client,
            docker_env=docker_env,
        )
        _wait_until(
            lambda: _ping(client),
            timeout=60,
            message="Gecici Redis PING yaniti vermedi",
        )
        yield server
    finally:
        _docker(["rm", "-f", name], docker_env)
        if server is not None:
            server.client.close()


@pytest.fixture(scope="session")
def mongo_db():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    db_name = f"tarim_redis_e2e_{uuid.uuid4().hex[:10]}"
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=3000)
    try:
        client.admin.command("ping")
    except Exception as exc:
        client.close()
        pytest.fail(f"Izole Mongo test DB'sine baglanilamadi: {exc!r}")
    db = client[db_name]
    try:
        yield db
    finally:
        client.drop_database(db_name)
        client.close()


def _wait_ready(
    proc: subprocess.Popen, ready_path: Path, log_path: Path, timeout: float
) -> dict[str, Any]:
    def _read() -> dict[str, Any] | None:
        if not ready_path.exists():
            return None
        try:
            return json.loads(ready_path.read_text(encoding="utf-8"))
        except ValueError:
            return None

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = _read()
        if info:
            return info
        if proc.poll() is not None:
            raise AssertionError(
                f"Uygulama process erken kapandi (exit={proc.returncode}).\n"
                + _tail_file(log_path)
            )
        time.sleep(0.1)
    raise AssertionError(
        f"Uygulama process {timeout:.0f}s icinde hazir olmadi.\n"
        + _tail_file(log_path)
    )


def _wait_health(
    session: requests.Session,
    base_url: str,
    proc: subprocess.Popen,
    log_path: Path,
    timeout: float,
) -> None:
    last: dict[str, Any] = {"error": "henuz yanit yok"}

    def _check() -> bool:
        if proc.poll() is not None:
            raise AssertionError(
                f"Uygulama process saglik kontrolunde kapandi "
                f"(exit={proc.returncode}).\n" + _tail_file(log_path)
            )
        try:
            resp = session.get(base_url + "/health", timeout=2)
        except requests.RequestException as exc:
            last["error"] = repr(exc)
            return False
        last.update(
            status=resp.status_code,
            body=resp.text[:300],
            location=resp.headers.get("Location"),
        )
        if resp.status_code != 200:
            return False
        try:
            status = resp.json().get("status")
        except ValueError:
            return False
        return status in ("ok", "healthy", "degraded")

    try:
        _wait_until(
            _check, timeout=timeout, message="Uygulama /health hazir olmadi"
        )
    except AssertionError as exc:
        raise AssertionError(
            f"{exc}; son /health={last!r}\nLog:\n{_tail_file(log_path)}"
        ) from None


@pytest.fixture(scope="session")
def app_cluster(
    docker_env: dict[str, str],
    redis_server: RedisServer,
    mongo_db,
) -> AppCluster:
    temp_root = Path(tempfile.mkdtemp(prefix="tarim-rl-apps-"))
    harness = temp_root / "harness.py"
    harness.write_text(_HARNESS_SOURCE, encoding="utf-8")

    handles: list[Any] = []
    procs: list[tuple[subprocess.Popen, Path, Path, int]] = []
    session = requests.Session()
    session.trust_env = False

    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    existing_pythonpath = os.environ.get("PYTHONPATH", "")
    pythonpath = (
        str(PROJECT_ROOT) + os.pathsep + existing_pythonpath
        if existing_pythonpath
        else str(PROJECT_ROOT)
    )
    common_env = {
        **os.environ,
        "PYTHONPATH": pythonpath,
        "TESTING": "false",
        "PYTEST_RUNNING": "1",
        "FLASK_ENV": "development",
        "SECRET_KEY": "redis-e2e-secret-key-that-is-32-bytes!",
        "MONGO_URI": mongo_uri,
        "MONGO_DB_NAME": mongo_db.name,
        "RATELIMIT_STORAGE_URI": redis_server.uri,
        "REDIS_URL": f"redis://{redis_server.host}:{redis_server.port}/0",
        "SOCKETIO_MESSAGE_QUEUE": "",
        "SCHEDULER_ENABLED": "false",
        "SMTP_SERVER": "localhost",
        "SMTP_PORT": "1",
        "WEATHER_API_KEY": "redis-e2e-placeholder",
        "CORS_ORIGINS": "",
        "TRUST_PROXY": "true",
        "AI_LLM_ENABLED": "false",
        "PYTHONUNBUFFERED": "1",
    }

    try:
        for index in range(2):
            port = _free_port()
            log_dir = temp_root / f"logs{index}"
            log_dir.mkdir()
            ready_path = temp_root / f"ready{index}.json"
            log_path = temp_root / f"app{index}.log"
            handle = log_path.open("w", encoding="utf-8")
            handles.append(handle)
            env = {**common_env, "LOG_DIR": str(log_dir)}
            proc = subprocess.Popen(
                [sys.executable, "-u", str(harness), str(port), str(ready_path)],
                cwd=str(PROJECT_ROOT),
                env=env,
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
            procs.append((proc, ready_path, log_path, port))

        apps: list[AppProcess] = []
        for proc, ready_path, log_path, port in procs:
            ready = _wait_ready(proc, ready_path, log_path, timeout=90)
            assert ready.get("limiter_enabled") is True, (
                "Limiter iki surecte de acik olmali: " + json.dumps(ready)
            )
            assert "Redis" in str(ready.get("storage")), (
                "Limiter storage gercek Redis olmali: " + json.dumps(ready)
            )
            assert ready.get("testing") is False, (
                "TESTING=true limiter bypass'i etkin olmamali: " + json.dumps(ready)
            )
            base_url = f"http://127.0.0.1:{port}"
            _wait_health(session, base_url, proc, log_path, timeout=60)
            apps.append(
                AppProcess(
                    base_url=base_url,
                    proc=proc,
                    log_path=log_path,
                    port=port,
                    ready=ready,
                )
            )
        yield AppCluster(apps=apps, session=session)
    finally:
        session.close()
        for proc, _ready_path, _log_path, _port in procs:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)
        for handle in handles:
            handle.close()
        shutil.rmtree(temp_root, ignore_errors=True)


# ── HTTP/test yardımcıları ─────────────────────────────────────────────────


def _post(
    session: requests.Session,
    base_url: str,
    path: str,
    payload: dict[str, Any],
    token: str | None = None,
    timeout: float = 20,
    extra_headers: dict[str, str] | None = None,
) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if extra_headers:
        headers.update(extra_headers)
    return session.post(base_url + path, json=payload, headers=headers, timeout=timeout)


def _chat(
    cluster: AppCluster,
    index: int,
    token: str | None,
    timeout: float = 20,
    **payload: Any,
) -> requests.Response:
    if not payload:
        payload = {"query": "merhaba"}
    return _post(
        cluster.session,
        cluster.url(index),
        "/api/ai/chat/",
        payload,
        token=token,
        timeout=timeout,
    )


def _confirm(
    cluster: AppCluster, index: int, token: str, confirmation_token: str
) -> requests.Response:
    return _post(
        cluster.session,
        cluster.url(index),
        "/api/ai/chat/confirm",
        {"confirmation_token": confirmation_token},
        token=token,
    )


_USED_SETUP_IPS: set[str] = set()


def _next_setup_ip() -> str:
    while True:
        raw = uuid.uuid4().hex
        ip = f"10.{int(raw[0:2], 16)}.{int(raw[2:4], 16)}.{int(raw[4:6], 16)}"
        if ip not in _USED_SETUP_IPS:
            _USED_SETUP_IPS.add(ip)
            return ip


def _register_and_login(
    cluster: AppCluster, prefix: str, client_ip: str | None = None
) -> tuple[str, str]:
    email = f"{prefix}_{uuid.uuid4().hex[:10]}@example.test"
    if client_ip is None:
        client_ip = _next_setup_ip()
    setup_headers = {"X-Forwarded-For": client_ip}
    registered = _post(
        cluster.session,
        cluster.url(0),
        "/api/users/register",
        {
            "name": "Redis E2E",
            "email": email,
            "password": "12345678",
            "city": "Konya",
        },
        extra_headers=setup_headers,
    )
    assert registered.status_code in (200, 201), (
        f"Kayit basarisiz: {registered.status_code} {registered.text[:300]}"
    )
    logged_in = _post(
        cluster.session,
        cluster.url(1),
        "/api/authentication/login",
        {"email": email, "password": "12345678"},
        extra_headers=setup_headers,
    )
    assert logged_in.status_code == 200, (
        f"Giris basarisiz: {logged_in.status_code} {logged_in.text[:300]}"
    )
    return logged_in.json()["token"], email


def _uid_of(mongo_db, email: str) -> str:
    return str(mongo_db.users.find_one({"email": email})["_id"])


def _insert_device(mongo_db, user_id: str, name: str, status: str = "offline") -> ObjectId:
    oid = ObjectId()
    mongo_db.devices.insert_one(
        {
            "_id": oid,
            "device_id": str(oid),
            "user_id": user_id,
            "device_name": name,
            "status": status,
            "battery_level": 80,
        }
    )
    return oid


def _assert_no_internal_leak(resp: requests.Response) -> None:
    body = resp.text.lower()
    for marker in _UNSAFE_MARKERS:
        assert marker not in body, f"Yanit ic detay sizdirdi: {marker!r}"
    for value in resp.headers.values():
        lowered = value.lower()
        for marker in ("redis://", "rediss://", "traceback", "password"):
            assert marker not in lowered, f"Baslik ic detay sizdirdi: {marker!r}"


def _assert_safe_429(resp: requests.Response, limit: int) -> None:
    assert resp.status_code == 429
    _assert_no_internal_leak(resp)
    retry_after = resp.headers.get("Retry-After")
    assert retry_after is not None, "429 yanitinda Retry-After basligi olmali"
    assert retry_after.isdigit() and int(retry_after) > 0
    assert resp.headers.get("X-RateLimit-Limit") == str(limit)
    assert resp.headers.get("X-RateLimit-Remaining") == "0"


# ── A. Chat limitinin iki süreç arasında paylaşılması ─────────────────────


def test_chat_limit_is_shared_across_two_processes(app_cluster: AppCluster):
    token, _email = _register_and_login(app_cluster, "shared_chat")

    statuses: list[int] = []
    blocked: requests.Response | None = None
    for index in range(CHAT_LIMIT + 10):
        resp = _chat(app_cluster, index, token)
        statuses.append(resp.status_code)
        if resp.status_code == 429:
            blocked = resp

    assert statuses[:CHAT_LIMIT] == [200] * CHAT_LIMIT, statuses
    assert statuses[CHAT_LIMIT:] == [429] * 10, statuses
    assert statuses.count(200) == CHAT_LIMIT, (
        "Iki process ayri sayac kullansaydi 60 istege kadar basarili olurdu."
    )
    assert blocked is not None
    _assert_safe_429(blocked, CHAT_LIMIT)


# ── B. Confirmation limitinin paylaşılması ve mutation olmaması ────────────


def test_confirmation_limit_is_shared_and_429_does_not_mutate(
    app_cluster: AppCluster, mongo_db
):
    token, email = _register_and_login(app_cluster, "shared_confirm")
    uid = _uid_of(mongo_db, email)
    device_id = _insert_device(mongo_db, uid, "Redis Limit Sensor", status="offline")

    created = _chat(
        app_cluster,
        0,
        token,
        tool="set_device_status",
        params={"device_id": str(device_id), "status": "active"},
    )
    assert created.status_code == 200, created.text[:300]
    body = created.json()
    assert body.get("requires_confirmation") is True
    confirmation_token = body["confirmation"]["token"]

    for index in range(CONFIRM_LIMIT):
        invalid = _confirm(app_cluster, index, token, "x" * 40)
        assert invalid.status_code == 404, (
            index,
            invalid.status_code,
            invalid.text[:200],
        )

    blocked = _confirm(app_cluster, 0, token, confirmation_token)
    _assert_safe_429(blocked, CONFIRM_LIMIT)

    # 429 hicbir mutation uretmemeli ve onay tokenini tuketmemeli.
    assert mongo_db.devices.find_one({"_id": device_id})["status"] == "offline"
    assert (
        mongo_db.ai_chat_confirmations.find_one({"user_id": uid, "used": True})
        is None
    )
    assert (
        mongo_db.ai_chat_confirmations.find_one({"user_id": uid, "used": False})
        is not None
    )


# ── C. Kullanıcı izolasyonu (aynı IP) ──────────────────────────────────────


def test_user_quota_isolation_across_processes_same_ip(app_cluster: AppCluster):
    shared_ip = "203.0.113.10"
    token_a, _email_a = _register_and_login(app_cluster, "iso_a", client_ip=shared_ip)
    token_b, _email_b = _register_and_login(app_cluster, "iso_b", client_ip=shared_ip)

    for index in range(CHAT_LIMIT):
        assert _chat(app_cluster, index, token_a).status_code == 200
    assert _chat(app_cluster, 0, token_a).status_code == 429

    # A'nin kotasi dolsa da ayni IP'den gelen B kendi anahtariyla calisir.
    for index in range(3):
        resp = _chat(app_cluster, index, token_b)
        assert resp.status_code == 200, resp.text[:200]
    assert _chat(app_cluster, 1, token_a).status_code == 429


# ── D. Kimlik doğrulama sırası ─────────────────────────────────────────────


def test_invalid_auth_401_does_not_consume_authenticated_quota(
    app_cluster: AppCluster,
):
    token, _email = _register_and_login(app_cluster, "auth_order")

    for index in range(CHAT_LIMIT + 5):
        resp = _chat(app_cluster, index, "gecersiz-token")
        assert resp.status_code == 401, (index, resp.status_code, resp.text[:200])

    for index in range(CHAT_LIMIT):
        assert _chat(app_cluster, index, token).status_code == 200

    assert _chat(app_cluster, 0, token).status_code == 429


# ── E. 429 header ve hata güvenliği ────────────────────────────────────────


def test_429_headers_are_safe_and_present(app_cluster: AppCluster):
    token, _email = _register_and_login(app_cluster, "headers")

    for index in range(CHAT_LIMIT):
        assert _chat(app_cluster, index, token).status_code == 200

    blocked = _chat(app_cluster, 1, token)
    _assert_safe_429(blocked, CHAT_LIMIT)


# ── F. Redis bağlantı hatası ve toparlanma ─────────────────────────────────


def test_redis_outage_behavior_and_recovery(
    app_cluster: AppCluster, redis_server: RedisServer
):
    token, _email = _register_and_login(app_cluster, "outage")
    assert _chat(app_cluster, 0, token).status_code == 200

    redis_server.stop()
    started = time.monotonic()
    try:
        during = _chat(app_cluster, 1, token, timeout=30)
        elapsed = time.monotonic() - started
    finally:
        redis_server.start()

    print(f"OUTAGE_STATUS={during.status_code} OUTAGE_ELAPSED={elapsed:.2f}s")
    if during.status_code == 200:
        print("OUTAGE_BEHAVIOR=fail-open")
    else:
        print(f"OUTAGE_BEHAVIOR=fail-closed-http-{during.status_code}")

    assert during.status_code in (200, 500, 503), (
        f"Beklenmeyen outage yaniti: {during.status_code} {during.text[:300]}"
    )
    _assert_no_internal_leak(during)

    recovered = _wait_until(
        lambda: (
            resp
            if (resp := _chat(app_cluster, 0, token)).status_code in (200, 429)
            else None
        ),
        timeout=60,
        message="Redis yeniden basladiktan sonra uygulama toparlanmadi",
        interval=0.5,
    )
    assert recovered.status_code in (200, 429)
    print(f"RECOVERY_STATUS={recovered.status_code}")
