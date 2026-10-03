"""Global arama (/api/search) uçlarının testleri."""

from tests.conftest import auth_headers
from tests.conftest import login_and_token
from tests.conftest import register_device_and_token
from tests.conftest import register_user


def setup_user(client):
    from tests.conftest import register_and_login

    return register_and_login(client)


def test_search_requires_auth(client):
    resp = client.get("/api/search?q=test")
    assert resp.status_code == 401


def test_search_empty_query(client):
    token = setup_user(client)
    resp = client.get("/api/search?q=", headers=auth_headers(token))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["count"] == 0
    assert body["results"] == {}


def test_search_finds_device_and_farm(client):
    token = setup_user(client)
    headers = auth_headers(token)

    register_device_and_token(
        client, token, device_name="Sera Sensörü", location="Sera 1"
    )
    client.post(
        "/api/farms", json={"name": "Buğday Tarlası", "city": "Konya"}, headers=headers
    )

    # Cihaz adına göre
    resp = client.get("/api/search?q=sera", headers=headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["count"] >= 1
    assert len(body["results"]["devices"]) == 1
    assert body["results"]["devices"][0]["type"] == "device"
    assert body["results"]["devices"][0]["name"] == "Sera Sensörü"

    # Tarla adına göre
    resp = client.get("/api/search?q=buğday", headers=headers)
    assert resp.status_code == 200
    assert len(resp.get_json()["results"]["farms"]) == 1


def test_search_does_not_leak_other_users_data(client):
    """Başka kullanıcının kayıtları arama sonucunda görünmemeli."""
    token_a = setup_user(client)
    register_device_and_token(client, token_a, device_name="Gizli Cihaz")

    # İkinci kullanıcı
    register_user(client, email="diger@ciftci.com")
    token_b = login_and_token(client, email="diger@ciftci.com")

    resp = client.get("/api/search?q=gizli", headers=auth_headers(token_b))
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 0


def test_search_limit_clamped(client):
    """limit=1 yalnizca bir sonuc donebilmeli; govde zarfı korunmali."""
    token = setup_user(client)
    resp = client.get("/api/search?q=a&limit=1", headers=auth_headers(token))
    assert resp.status_code == 200, resp.get_data(as_text=True)
    body = resp.get_json()
    assert "results" in body, body
    toplam = sum(len(v) for v in body["results"].values() if isinstance(v, list))
    assert toplam <= 1, f"limit uygulanmadi: {toplam} sonuc"


def test_suggest_endpoint(client):
    token = setup_user(client)
    headers = auth_headers(token)

    # Boş sorgu
    resp = client.get("/api/search/suggest?q=", headers=headers)
    assert resp.status_code == 200
    assert resp.get_json()["suggestions"] == []

    register_device_and_token(client, token, device_name="Kuyu Sensörü")
    resp = client.get("/api/search/suggest?q=kuyu", headers=headers)
    assert resp.status_code == 200
    suggestions = resp.get_json()["suggestions"]
    assert any("Kuyu Sensörü" in s.get("value", "") for s in suggestions)
