"""AI sohbet uclarinin rate limit entegrasyon testleri.

Bu dosya `TESTING=true` bypass'ini KULLANMAZ: fixture limiter'i acikca
etkinlestirir, yalnizca test sureci icin bellek deposu kullanir ve her
testten once/sonra sayaclari sifirlar.

Dogrulanan davranislar:
- Uc bazli limitler (chat 30, confirm 20, history GET 60, DELETE 10 / dk)
- Limit altinda normal yanit, limit asiminda 429
- 429 yanitinda traceback/sir/ic detay bulunmamasi
- Retry-After / X-RateLimit basliklari (varsa tutarli)
- Limitin kullanici bazli olmasi (IP bazli degil)
- Kimlik dogrulamanin limiter'dan once calismasi (401 limit tuketmez)
- 429 durumunda mutasyon olmamasi (onay tuketilmez, gecmis silinmez)
"""

from __future__ import annotations

import pytest
from bson import ObjectId

from conftest import auth_headers
from conftest import register_and_login
from conftest import register_and_login_email

CHAT_LIMIT = 30
CONFIRM_LIMIT = 20
HISTORY_READ_LIMIT = 60
HISTORY_DELETE_LIMIT = 10

_UNSAFE_MARKERS = (
    "traceback",
    "stack trace",
    "pymongo",
    "mongoerror",
    "redis",
    "secret",
    "password",
    "api_key",
    "api key",
    "exception",
    "internal server error",
)


@pytest.fixture
def limiter_on(app):
    """Limiter'i test boyunca etkinlestir; varsayilan limitleri kapat.

    Varsayilan limitler (100/dk, 20/sn) uc bazli limitleri gölgeleyebilir.
    Bu yuzden yalnizca test suresince kaldirilir; cikista aynen geri
    yuklenir. Boylece uretim yapilandirmasi degismez.
    """
    from limits.storage import MemoryStorage
    from limits.strategies import FixedWindowRateLimiter

    from app import limiter

    was_enabled = limiter.enabled
    # `_default_limits` finalized LimitGroup nesnelerini tutar; public
    # `default_limits` property'si bunlari duzlestirir. Geri yuklemede
    # gruplarin kendisi kullanilmalidir, aksi halde sonraki create_app
    # cagrisi `finalized` alanini bulamaz.
    previous_defaults = list(limiter.limit_manager._default_limits)
    # Testler gercek Redis DB'sine yazmasin: yalnizca bu test suresince
    # bellek deposu kullanilir, cikista orijinal depo geri yuklenir.
    previous_storage = limiter._storage
    previous_strategy = limiter._limiter
    isolated_storage = MemoryStorage()
    limiter._storage = isolated_storage
    limiter._limiter = FixedWindowRateLimiter(isolated_storage)
    limiter.enabled = True
    limiter.limit_manager.set_default_limits([])
    limiter.reset()
    try:
        yield limiter
    finally:
        limiter.reset()
        limiter._storage = previous_storage
        limiter._limiter = previous_strategy
        limiter.limit_manager.set_default_limits(previous_defaults)
        limiter.enabled = was_enabled


def _chat(client, token, query="merhaba"):
    return client.post(
        "/api/ai/chat/", json={"query": query}, headers=auth_headers(token)
    )


def _confirm(client, token, confirmation_token):
    return client.post(
        "/api/ai/chat/confirm",
        json={"confirmation_token": confirmation_token},
        headers=auth_headers(token),
    )


def _history(client, token, method="get", **kwargs):
    if method == "get":
        return client.get(
            "/api/ai/chat/history", headers=auth_headers(token), **kwargs
        )
    return client.delete(
        "/api/ai/chat/history", headers=auth_headers(token), **kwargs
    )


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
        }
    )
    return oid


def _assert_safe_429(resp):
    body = resp.get_data(as_text=True).lower()
    for marker in _UNSAFE_MARKERS:
        assert marker not in body, f"429 yaniti ic detay sizdirdi: {marker}"
    # Varsa standart yeniden deneme basligi pozitif tam sayi olmali.
    retry_after = resp.headers.get("Retry-After")
    if retry_after is not None:
        assert retry_after.isdigit() and int(retry_after) > 0


def test_limiter_is_really_enabled_even_though_testing_is_true(app, limiter_on):
    """Rate limit testleri TESTING bypass'ina dayanmamali."""
    assert app.config.get("TESTING") is True
    assert limiter_on.enabled is True


def test_chat_limit_allows_below_and_returns_429_above(client, limiter_on):
    # Uretimdeki limitin gercekten bu uc icin tanimli oldugunu dogrula.
    assert limiter_on.enabled
    token = register_and_login(client)

    for index in range(CHAT_LIMIT):
        resp = _chat(client, token)
        assert resp.status_code == 200, (index, resp.get_data(as_text=True)[:200])

    blocked = _chat(client, token)
    assert blocked.status_code == 429
    _assert_safe_429(blocked)


def test_confirm_limit_429_does_not_consume_confirmation(client, limiter_on, mongodb):
    token, email = register_and_login_email(client)
    uid = mongodb.users.find_one({"email": email})["_id"]
    device_id = _insert_device(mongodb, str(uid), "Limit Sensor", status="offline")

    created = client.post(
        "/api/ai/chat/",
        json={
            "tool": "set_device_status",
            "params": {"device_id": str(device_id), "status": "active"},
        },
        headers=auth_headers(token),
    )
    body = created.get_json()
    assert body["requires_confirmation"] is True
    confirmation_token = body["confirmation"]["token"]

    for _ in range(CONFIRM_LIMIT):
        resp = _confirm(client, token, "x" * 40)
        assert resp.status_code == 404, resp.get_data(as_text=True)[:200]

    blocked = _confirm(client, token, confirmation_token)
    assert blocked.status_code == 429
    _assert_safe_429(blocked)

    # 429 mutasyon uretmemeli: token hala tuketilmemis ve cihaz durumu ayni.
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "offline"
    stored = mongodb.ai_chat_confirmations.find_one({"used": True})
    assert stored is None

    # Sayac sifirlaninca ayni token normal sekilde calisir.
    limiter_on.reset()
    approved = _confirm(client, token, confirmation_token)
    assert approved.status_code == 200
    assert mongodb.devices.find_one({"_id": device_id})["status"] == "active"


def test_history_read_limit_allows_below_and_returns_429_above(client, limiter_on):
    token = register_and_login(client)

    for index in range(HISTORY_READ_LIMIT):
        resp = _history(client, token)
        assert resp.status_code == 200, (index, resp.get_data(as_text=True)[:200])

    blocked = _history(client, token)
    assert blocked.status_code == 429
    _assert_safe_429(blocked)


def test_history_delete_limit_429_does_not_delete_history(client, limiter_on):
    token = register_and_login(client)
    _chat(client, token, query="cihazlarimi goster")
    before = _history(client, token).get_json()["messages"]
    assert len(before) == 2

    first = _history(client, token, method="delete").get_json()
    assert first["requires_confirmation"] is True
    purge_token = first["confirmation"]["token"]

    # Ilk istek sayildi; limitin altinda kalan 9 istek daha.
    for _ in range(HISTORY_DELETE_LIMIT - 1):
        resp = _history(client, token, method="delete")
        assert resp.status_code == 200

    blocked = _history(
        client, token, method="delete", json={"confirmation_token": purge_token}
    )
    assert blocked.status_code == 429
    _assert_safe_429(blocked)

    # 429 hicbir sey silmemis olmali.
    remaining = _history(client, token).get_json()["messages"]
    assert len(remaining) == len(before)

    # Sayac sifirlaninca ayni onay tokeni calisir ve yalnizca bu kullaniciyi siler.
    limiter_on.reset()
    approved = _history(
        client, token, method="delete", json={"confirmation_token": purge_token}
    )
    assert approved.status_code == 200
    assert _history(client, token).get_json()["messages"] == []


def test_chat_limit_is_per_user_not_per_ip(client, limiter_on):
    """Ayni test istemcisi/IP'yi paylasan iki kullanici birbirini etkilememeli."""
    token_a, email_a = register_and_login_email(client)
    token_b = register_and_login(client)

    for _ in range(CHAT_LIMIT):
        assert _chat(client, token_a).status_code == 200
    assert _chat(client, token_a).status_code == 429

    # A'nin limiti dolsa da B kendi anahtariyla normal calisir.
    resp_b = _chat(client, token_b)
    assert resp_b.status_code == 200, resp_b.get_data(as_text=True)[:200]
    assert _chat(client, token_a).status_code == 429


def test_failed_auth_is_rejected_before_limiter_and_does_not_consume(client, limiter_on):
    """Gecersiz kimlik 401 dondurur; limiter sayaci tuketilmez."""
    for _ in range(CHAT_LIMIT + 5):
        resp = client.post(
            "/api/ai/chat/",
            json={"query": "merhaba"},
            headers={"Authorization": "Bearer gecersiz-token"},
        )
        assert resp.status_code == 401, resp.get_data(as_text=True)[:200]

    token = register_and_login(client)
    first_valid = _chat(client, token)
    assert first_valid.status_code == 200

    # Limitin kalanini doldur ve asimi dogrula.
    for _ in range(CHAT_LIMIT - 1):
        assert _chat(client, token).status_code == 200
    assert _chat(client, token).status_code == 429


def test_429_headers_are_present_and_safe(client, limiter_on):
    token = register_and_login(client)
    for _ in range(CHAT_LIMIT):
        assert _chat(client, token).status_code == 200

    blocked = _chat(client, token)
    assert blocked.status_code == 429
    _assert_safe_429(blocked)

    # headers_enabled=True oldugu icin limit basliklari beklenir.
    assert blocked.headers.get("X-RateLimit-Limit") == str(CHAT_LIMIT)
    assert blocked.headers.get("X-RateLimit-Remaining") == "0"
