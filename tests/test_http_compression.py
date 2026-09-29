"""Metin yanıtlarının gzip sıkıştırması (app/__init__.py middleware) testleri.

/static altındaki CSS/JS dosyaları 750 KB+ olabildiği için gzip kritik;
middleware ek bağımlılık (flask-compress) olmadan bu kazancı sağlar.
"""

import gzip


def test_static_css_is_gzipped(client):
    resp = client.get("/static/css/style.min.css", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") == "gzip"
    assert "accept-encoding" in (resp.headers.get("Vary") or "").lower()
    # gzip sihirli baytları + küçültme oranı (ham > 100 KB, sıkıştırılmış < yarısı)
    assert resp.data[:2] == b"\x1f\x8b"
    assert len(resp.data) < 400_000
    # İçerik bozulmamış olmalı: açıp ilk baytları doğrula
    plain = gzip.decompress(resp.data)
    assert b"{" in plain


def test_no_gzip_without_accept_encoding(client):
    resp = client.get("/static/css/style.min.css")
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") is None
    # Gövde ham CSS olmalı (gzip değil, doğrudan okunabilmeli)
    assert b":root" in resp.get_data()


def test_json_manifest_is_gzipped(client):
    resp = client.get("/manifest.json", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") == "gzip"
    # JSON hâlâ geçerli olmalı (Flask test istemcisi ham gövdeyi döndürür)
    assert b"TOPRAK" in gzip.decompress(resp.get_data())


def test_small_response_is_not_gzipped(client):
    resp = client.get("/health", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") is None
    # Küçük yanıt ham JSON olarak gelmeli
    assert b"status" in resp.get_data()


def test_binary_asset_is_not_gzipped(client):
    resp = client.get("/static/icons/icon-192.png", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("Content-Encoding") is None
    # PNG imzası bozulmadan gelmeli
    assert resp.get_data()[:8] == b"\x89PNG\r\n\x1a\n"


def test_range_request_is_not_gzipped(client):
    resp = client.get(
        "/static/css/style.min.css",
        headers={"Accept-Encoding": "gzip", "Range": "bytes=0-99"},
    )
    assert resp.status_code in (200, 206)
    assert resp.headers.get("Content-Encoding") is None
    # 100 baytlık dilim tam olarak gelmeli
    assert len(resp.get_data()) == 100
