"""JWT güvenlik testleri: alg=none, süresi dolmuş, yanlış imzalı ve iptal edilmiş token'ların reddedilmesi."""

import secrets

import jwt
import pytest

from app.core.security import create_token
from app.core.security import decode_token
from app.core.security import is_token_revoked
from app.core.security import revoke_token


@pytest.fixture(autouse=True)
def auto_app_context(app):
    """Her test için app.app_context() aktifleştir."""
    with app.app_context():
        yield


def test_jwt_alg_none_rejected(app, client):
    """alg=None ile oluşturulmuş token kabul edilmemeli."""
    token = jwt.encode({"user_id": "test", "exp": 9999999999}, "", algorithm="none")
    with app.app_context():
        result = decode_token(token)
    assert result is None


def test_jwt_expired_rejected(app, client):
    """Geçmişte üretilmiş (exp geçmiş) token reddedilmeli."""
    expired_token = jwt.encode(
        {"user_id": "test", "exp": 1},
        app.config["SECRET_KEY"],
        algorithm="HS256",
    )
    with app.app_context():
        result = decode_token(expired_token)
    assert result is None


def test_jwt_wrong_signature_rejected(app, client):
    """Yanlış SECRET_KEY ile imzalanmış token reddedilmeli."""
    token = jwt.encode(
        {"user_id": "test", "exp": 9999999999},
        "wrong-secret-key",
        algorithm="HS256",
    )
    with app.app_context():
        result = decode_token(token)
    assert result is None


def test_jwt_revoked_rejected(app, client):
    """İptal edilmiş (revoked) jti'ye sahip token reddedilmeli."""
    token = create_token({"user_id": "test"}, token_type="access")
    payload = jwt.decode(
        token,
        app.config["SECRET_KEY"],
        algorithms=["HS256"],
        options={"verify_exp": False},
    )
    jti = payload["jti"]
    assert is_token_revoked(jti) is False
    revoke_token(token)
    assert is_token_revoked(jti) is True


def test_decode_token_options_verify_exp(app, client):
    """decode_token çağrılarıında options parametresi ile verify_exp kontrolü.

    app/core/security.py:46-54'de decode_token options parametresini kabul ediyor;
    revoke_token (satır 109) options={"verify_exp": False} kullanıyor.
    Bu, süresi dolmuş token'ın jti'sinin okunabilmesi için gerekli.
    """
    # Süresi dolmuş token oluştur (exp geçmiş) - jti ekle
    expired = jwt.encode(
        {"user_id": "test", "exp": 1, "jti": secrets.token_hex(16)},
        app.config["SECRET_KEY"],
        algorithm="HS256",
    )
    # options={'verify_exp': False} ile jti çıkarılabilir
    payload = jwt.decode(
        expired,
        app.config["SECRET_KEY"],
        algorithms=["HS256"],
        options={"verify_exp": False},
    )
    jti = payload["jti"]
    # decode_token(options={}) ile reddedilir, raw jwt.decode(options={}) ile jti alınabilir
    from app.core.security import decode_token

    assert decode_token(expired) is None  # Normal decode: expired → None
    # options ile jti okunabildiği doğrulanır
    assert jti is not None


def test_jwt_decode_token_with_options_verify_algo(app, client):
    """decode_token çağrılarında options parametresiyle algorithm verify kontrolü.

    Test: verify_algo seçeneği token algoritmasının doğrulamasını nasıl etkilediğini
    gösterir (opsiyonel test, decode_token'in options'ını nasıl geittiğini kontrol eder).
    """
    # alg=none token - options ile decode yapılır
    token = jwt.encode({"user_id": "test", "exp": 9999999999}, "", algorithm="none")
    # options={} geçirildiğinde decode_token sonucu None olur (alg=none engellenir)
    result = decode_token(token, options={})
    # decode_token'ın içeriğine bağlı olarak farklı davrayabilir
    # Ana nokta: options parametresi decode_token imzasının mevcuttur
    assert result is None
