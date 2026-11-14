"""HTML sayfa route'lari (create_app'ten tasinan).

Yollar ve endpoint adlari orijinal create_app() tanimiyla birebir aynidir;
menu/yonlendirme davranisi degismez. Blueprint kullanilmadi, cunku
blueprint endpoint adlarina onek ekler (url_for guvenligi icin).
"""

import os

from flask import Flask
from flask import redirect
from flask import render_template
from flask import send_from_directory

from app import BASE_DIR
from app import MOBILE_DIR


def register_page_routes(app: Flask) -> None:
    """Ana web arayuzunun HTML sayfa route'larini kaydeder."""

    @app.route("/")
    def index():
        return render_template("login.html")

    @app.route("/login")
    def login_page():
        return render_template("login.html")

    @app.route("/register")
    def register_page():
        return render_template("register.html")

    @app.route("/dashboard")
    def dashboard_page():
        return render_template("dashboard.html")

    @app.route("/aichatbot")
    def aichatbot_page():
        return render_template("aichatbot.html")

    # Eski "/ai-chat" baglantilari kirilmasin: ayni asistan sayfasina gider.
    @app.route("/ai-chat")
    def ai_chat_page():
        return render_template("aichatbot.html")

    @app.route("/cihazlar")
    def cihazlar_page():
        return render_template("cihazlar.html")

    @app.route("/ekim-plani")
    def ekim_plani_page():
        return render_template("ekim-plani.html")

    @app.route("/sulama")
    def sulama_page():
        return render_template("sulama.html")

    @app.route("/ayarlar")
    def ayarlar_page():
        return render_template("ayarlar.html")

    # /admin ve /admin/login app/admin/web.py içindeki admin_web_bp
    # blueprint'i (url_prefix="/admin") tarafından serve ediliyor

    @app.route("/admin")
    def admin_redirect():
        """Eski /admin linklerini yeni dashboard'a yönlendir."""
        return redirect("/admin/dashboard")

    @app.route("/admin-takip")
    def admin_takip_page():
        return render_template("admin-takip.html")

    @app.route("/sifremi-unuttum")
    def forgot_page():
        return render_template("sifremi-unuttum.html")

    @app.route("/harita")
    def harita_page():
        return render_template("harita.html")

    @app.route("/karsilastirma")
    def karsilastirma_page():
        return render_template("karsilastirma.html")

    @app.route("/toprak-analizi")
    def toprak_analizi_page():
        return render_template("toprak-analizi.html")

    @app.route("/hasat-tahmini")
    def hasat_tahmini_page():
        return render_template("hasat-tahmini.html")

    @app.route("/guubre-oneri")
    def guubre_oneri_page():
        return render_template("guubre-oneri.html")

    @app.route("/tarla-dongusu")
    def tarla_dongusu_page():
        return render_template("tarla-dongusu.html")

    @app.route("/mobile")
    def mobile_page():
        return send_from_directory(MOBILE_DIR, "index.html")

    @app.route("/manifest.json")
    def pwa_manifest():
        # Ana web PWA manifest'i once frontend/static'te aranir (mobil klasor
        # fallback olarak kalir). Boylece tek endpoint, iki hedef.
        web_manifest = os.path.join(BASE_DIR, "frontend", "static", "manifest.json")
        if os.path.isfile(web_manifest):
            return send_from_directory(
                os.path.join(BASE_DIR, "frontend", "static"),
                "manifest.json",
                mimetype="application/manifest+json",
            )
        return send_from_directory(
            MOBILE_DIR, "manifest.json", mimetype="application/manifest+json"
        )

    @app.route("/sw.js")
    def service_worker():
        web_sw = os.path.join(BASE_DIR, "frontend", "static", "sw.js")
        directory = (
            os.path.join(BASE_DIR, "frontend", "static")
            if os.path.isfile(web_sw)
            else MOBILE_DIR
        )
        resp = send_from_directory(
            directory, "sw.js", mimetype="application/javascript"
        )
        # SW kok scope'ta calisabilsin
        resp.headers["Service-Worker-Allowed"] = "/"
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    # ── Mobil PWA (mobile/) ayri alt yollarla servis edilir ──
    @app.route("/mobile/manifest.json")
    def mobile_manifest():
        return send_from_directory(
            MOBILE_DIR, "manifest.json", mimetype="application/manifest+json"
        )

    @app.route("/mobile/sw.js")
    def mobile_service_worker():
        resp = send_from_directory(
            MOBILE_DIR, "sw.js", mimetype="application/javascript"
        )
        resp.headers["Service-Worker-Allowed"] = "/mobile"
        resp.headers["Cache-Control"] = "no-cache"
        return resp
