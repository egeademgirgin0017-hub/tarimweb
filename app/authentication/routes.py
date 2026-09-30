"""Authenticated HTTP routes for authentication resources."""

from datetime import timedelta

from flask import Blueprint
from flask import current_app
from flask import g
from flask import jsonify
from flask import make_response
from flask import request

from app import limiter
from app.authentication.service import AuthenticationService
from app.core.auth import get_current_user
from app.core.auth import token_required
from app.services.audit import AuditLogger

auth_bp = Blueprint("authentication", __name__, url_prefix="/api/authentication")
AUTH_LIMIT = "5 per minute"
_service = AuthenticationService()


def _body():
    return request.get_json(silent=True) or {}


def _result(result):
    payload, status = result
    return jsonify(payload), status


def _user():
    return getattr(g, "current_user", None)


def _set_session_cookies(response, payload, config):
    access_hours = config.get("JWT_ACCESS_HOURS", 2)
    refresh_days = config.get("JWT_REFRESH_DAYS", 30)
    response.set_cookie(
        config.get("JWT_COOKIE_NAME", "token"),
        payload["token"],
        httponly=True,
        secure=config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(hours=access_hours).total_seconds()),
    )
    response.set_cookie(
        "refresh_token",
        payload["refresh_token"],
        httponly=True,
        secure=config.get("SESSION_COOKIE_SECURE", False),
        samesite="Lax",
        max_age=int(timedelta(days=refresh_days).total_seconds()),
        path="/api/authentication",
    )
    return response


@auth_bp.route("/login", methods=["POST"])
@limiter.limit(AUTH_LIMIT)
def login():
    failed_attempts = getattr(current_app, "_failed_login_attempts", {})
    lockouts = getattr(current_app, "_locked_accounts", {})
    payload, status = _service.login(
        _body(), request.remote_addr, current_app.config, failed_attempts, lockouts
    )
    current_app._failed_login_attempts = failed_attempts
    current_app._locked_accounts = lockouts
    if status == 200:
        return _set_session_cookies(
            make_response(jsonify(payload)), payload, current_app.config
        )
    return jsonify(payload), status


@auth_bp.route("/refresh", methods=["POST"])
@limiter.limit("120 per minute")
def refresh():
    data = _body()
    token = data.get("refresh_token") or request.cookies.get("refresh_token")
    payload, status = _service.refresh(token, current_app.config)
    if status == 200:
        return _set_session_cookies(
            make_response(jsonify(payload)), payload, current_app.config
        )
    return jsonify(payload), status


@auth_bp.route("/logout", methods=["POST"])
def logout():
    refresh_token = request.cookies.get("refresh_token") or _body().get("refresh_token")
    auth_header = request.headers.get("Authorization", "")
    access_token = auth_header[7:] if auth_header.startswith("Bearer ") else None
    access_token = access_token or request.cookies.get(
        current_app.config.get("JWT_COOKIE_NAME", "token")
    )
    user_id = _service.logout(access_token, refresh_token)
    if user_id:
        # 9.46: `log_logout` yardimcisi olu kod temizliginde silinmisti;
        # ancak BURADA kullaniliyordu. Kaldirilan yardimcilar yerine dogrudan
        # AuditLogger cagriliyor (login akisindakiyla ayni desen).
        AuditLogger.log(action="user_logout", user_id=user_id)
    response = make_response(jsonify({"message": "Çıkış yapıldı"}))
    response.delete_cookie(current_app.config.get("JWT_COOKIE_NAME", "token"))
    response.delete_cookie("refresh_token")
    return response


@auth_bp.route("/me", methods=["GET"])
@limiter.limit("60 per minute")
def me():
    return _result(_service.current_user(get_current_user()))


@auth_bp.route("/forgot", methods=["POST"])
@limiter.limit("10 per minute")
def forgot_password():
    return _result(
        _service.forgot_password(_body(), current_app.config, current_app.logger)
    )


@auth_bp.route("/reset", methods=["POST"])
@limiter.limit("15 per minute")
def reset_password():
    return _result(_service.reset_password(_body()))


def _issue_email_verification(user):
    return _service.issue_email_verification(
        user, current_app.config, current_app.logger
    )


@auth_bp.route("/verify-email/<token>", methods=["GET"])
def verify_email(token):
    return _result(_service.verify_email(token))


@auth_bp.route("/resend-verification", methods=["POST"])
@limiter.limit("5 per hour")
def resend_verification():
    return _result(
        _service.resend_verification(_body(), current_app.config, current_app.logger)
    )


@auth_bp.route("/2fa/status", methods=["GET"])
@token_required
def twofa_status():
    return _result(_service.twofa_status(_user()))


@auth_bp.route("/2fa/setup", methods=["POST"])
@token_required
def twofa_setup():
    return _result(_service.twofa_setup(_user()))


@auth_bp.route("/2fa/enable", methods=["POST"])
@token_required
def twofa_enable():
    return _result(_service.twofa_enable(_user(), _body()))


@auth_bp.route("/2fa/disable", methods=["POST"])
@token_required
def twofa_disable():
    return _result(_service.twofa_disable(_user(), _body()))
