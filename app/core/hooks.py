"""create_app() icin request/response hook'lari.

Guvenlik basliklari, HTTPS zorlamasi ve gzip sikistirma create_app()
govedesinden tasinan parcalardir. Kayit sirasi orijinalle birebir ayni
tutulmustur: Flask after_request handler'larini TERS sirada calistirir,
bu yuzden handler'larin goreli sirasi davranisi degistirir.
"""

import gzip

from flask import Flask
from flask import Response
from flask import redirect
from flask import request


def register_enforce_headers(app: Flask) -> None:
    """Temel guvenlik basliklari + HTML icin CSP + production'da HSTS."""

    # ── Security headers (zorunlu — tüm response'lar için) ──
    @app.after_request
    def enforce_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        # Content-Security-Policy sadece HTML response'lara
        if (
            "text/html" in response.content_type
            or "application/xhtml" in response.content_type
        ):
            csp = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "img-src 'self' data: blob: https:; "
                "connect-src 'self' wss: https:; "
                "font-src 'self' data:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            )
            response.headers.setdefault("Content-Security-Policy", csp)
        # HSTS sadece HTTPS environment'da
        if app.config.get("FORCE_HTTPS") or app.config.get("FLASK_ENV") == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def register_force_https(app: Flask) -> None:
    """FORCE_HTTPS zorlamasi (before_request)."""

    @app.before_request
    def force_https():
        if (
            app.config.get("FORCE_HTTPS")
            and request.headers.get("X-Forwarded-Proto", request.scheme) == "http"
        ):
            url = request.url.replace("http://", "https://", 1)
            return redirect(url, code=301)
        return None


def register_apply_headers(app: Flask) -> None:
    """Ikinci guvenlik basligi katmani (after_request)."""

    @app.after_request
    def apply_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if app.config.get("FORCE_HTTPS"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://fonts.gstatic.com https://unpkg.com https://cdn.jsdelivr.net; "
            "font-src 'self' data: https://fonts.googleapis.com https://fonts.gstatic.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.socket.io https://cdn.jsdelivr.net https://unpkg.com; "
            "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
            "connect-src 'self' ws: wss: data: blob: https://fonts.googleapis.com https://fonts.gstatic.com https://cdn.socket.io https://unpkg.com https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
            "base-uri 'self'; form-action 'self'",
        )
        return response


def register_compression(app: Flask) -> None:
    """Metin tabanli yanitlari gzip ile sikistirir (ek bagimlilik olmadan)."""

    @app.after_request
    def compress_text_responses(response: Response) -> Response:
        """Metin tabanlı yanıtları gzip ile sıkıştırır (ek bağımlılık olmadan).

        /static altındaki CSS/JS dosyaları 750 KB+ olabiliyor; gzip ile
        yaklaşık %85 küçülür. Yalnızca 1 KB üzeri metin yanıtları sıkıştırılır;
        dosya parçası (Range) ve canlı akış (event-stream) yanıtlarına
        dokunulmaz. Vary: Accept-Encoding eklenerek önbelleklerin sıkıştırılmış
        ve sıkıştırılmamış yanıtları karıştırması engellenir.
        """
        if "gzip" not in request.headers.get("Accept-Encoding", ""):
            return response
        if not (200 <= response.status_code < 300):
            return response
        if response.headers.get("Content-Encoding"):
            return response
        if request.headers.get("Range"):
            return response
        content_type = (response.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in content_type:
            return response
        if not any(
            marker in content_type
            for marker in (
                "text/",
                "application/json",
                "application/javascript",
                "application/xml",
                "application/manifest+json",
                "image/svg+xml",
            )
        ):
            return response
        # Statik dosya yanitlari (send_file) direct_passthrough modundadir;
        # get_data() bu modda RuntimeError firlatir. Once passthrough'i kapatip
        # govdeyi bellege aliyoruz (gzip icin ham tama ihtiyacimiz var).
        response.direct_passthrough = False
        raw = response.get_data()
        if len(raw) < 1024:
            return response
        compressed = gzip.compress(raw, compresslevel=6)
        if len(compressed) >= len(raw):
            return response
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Content-Length"] = str(len(compressed))
        if "accept-encoding" not in (response.headers.get("Vary") or "").lower():
            response.headers.add("Vary", "Accept-Encoding")
        return response
