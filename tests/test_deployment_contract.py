"""Deployment sözleşmesi — Docker/nginx/gunicorn yapılandırmalarının tutarlılığı.

Bu testler üretim kurulumunda yaşanmış gerçek hataları kalıcı olarak engeller:

  1. `docker/Dockerfile.prod` frontend/, mobile/, ai/ dizinlerini kopyalamıyordu
     → konteynerde `frontend/templates` bulunmadığı için HER HTML sayfası 500
     dönecekti; AI dashboard blueprint'i de sessizce kayıt edilmiyordu.
  2. `docker/nginx.conf` içinde `location /` yoktu → nginx yalnızca /api/, /static/
     ve birkaç yolu biliyordu; /, /login, /dashboard, /mobile hiçbir zaman API'ye
     ulaşmıyordu (HTML arayüzü üretimde erişilemezdi).
  3. gunicorn varsayılan 8090'a bağlanıyor, nginx upstream + EXPOSE + HEALTHCHECK
     ise 8000 bekliyordu → nginx API'ye hiçbir zaman bağlanamazdı.
  4. nginx `/sw.js` ve `/manifest.json`'u mobile/ dosyalarına alias'layıp Flask'ın
     web/mobil fallback mantığını (ve Cache-Control başlıklarını) baypas ediyordu.
"""

import os
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = PROJECT_ROOT / "docker" / "Dockerfile.prod"
NGINX_CONF = PROJECT_ROOT / "docker" / "nginx.conf"
COMPOSE_PROD = PROJECT_ROOT / "docker-compose.prod.yml"
GUNICORN_CONF = PROJECT_ROOT / "docker" / "gunicorn.conf.py"


def _read(path: Path) -> str:
    assert path.is_file(), f"Beklenen dosya yok: {path}"
    return path.read_text(encoding="utf-8")


def _copied_sources(dockerfile: str):
    """Dockerfile'daki gerçek COPY kaynakları (--from=... hariç), sondaki / atılır."""
    return [
        m.group(1).rstrip("/")
        for m in re.finditer(r"^COPY\s+(?!--)(\S+)", dockerfile, flags=re.M)
    ]


class TestImageContents:
    """İmaj, uygulamanın çalışma zamanında okuduğu tüm dizinleri içermeli."""

    def test_copies_all_required_top_level_dirs(self):
        sources = _copied_sources(_read(DOCKERFILE))

        for required in ("app", "frontend", "mobile", "ai", "scripts"):
            assert required in sources, (
                f"Dockerfile.prod '{required}/' dizinini kopyalmiyor. "
                "Eksikse konteynerde ilgili ozellik (HTML sablonlari / mobil PWA / AI dashboard) calismaz."
            )

    def test_copies_entrypoints_and_gunicorn_config(self):
        # P1-4: tek entry-point (run_server.py/app.main.py emekli) -> wsgi.py
        sources = _copied_sources(_read(DOCKERFILE))

        assert "wsgi.py" in sources
        assert "docker/gunicorn.conf.py" in sources

    def test_app_runtime_paths_are_baked_into_image(self):
        """Uygulamanın gerçek çalışma zamanı yollarından türetilmiş kontrol."""
        from app import BASE_DIR
        from app import MOBILE_DIR
        from app import STATIC_DIR
        from app import TEMPLATE_DIR

        sources = set(_copied_sources(_read(DOCKERFILE)))
        needed = {
            os.path.relpath(p, BASE_DIR).split(os.sep)[0]
            for p in (STATIC_DIR, TEMPLATE_DIR, MOBILE_DIR)
        }

        assert (
            needed <= sources
        ), f"Imaja girmeyen calisma zamani dizini: {sorted(needed - sources)}"

    def test_templates_really_exist_in_repo(self):
        from app import TEMPLATE_DIR

        assert (Path(TEMPLATE_DIR) / "base.html").is_file()


class TestPortAlignment:
    """Tek bir port doğrusu olmalı: nginx upstream == gunicorn bind == EXPOSE."""

    def test_all_ports_agree(self):
        dockerfile = _read(DOCKERFILE)
        nginx = _read(NGINX_CONF)
        compose = _read(COMPOSE_PROD)

        exposed = re.search(r"^EXPOSE\s+(\d+)", dockerfile, flags=re.M)
        healthcheck = re.search(
            r"urlopen\('http://localhost:(\d+)/health'\)", dockerfile
        )
        upstream = re.search(r"server\s+api:(\d+)", nginx)
        bind = re.search(r"GUNICORN_BIND=0\.0\.0\.0:(\d+)", compose)

        assert exposed, "Dockerfile.prod icinde EXPOSE bulunamadi."
        assert healthcheck, "Dockerfile.prod HEALTHCHECK portu cozulemedi."
        assert upstream, "nginx.conf upstream portu cozulemedi."
        assert bind, (
            "docker-compose.prod.yml GUNICORN_BIND tanimlamiyor — gunicorn varsayilani "
            "8090'a baglanir ve nginx'in 8000 upstream'ine ulasamaz."
        )

        ports = {
            exposed.group(1),
            healthcheck.group(1),
            upstream.group(1),
            bind.group(1),
        }
        assert len(ports) == 1, (
            f"Portlar tutarsiz: EXPOSE={exposed.group(1)}, HC={healthcheck.group(1)}, "
            f"nginx={upstream.group(1)}, gunicorn={bind.group(1)}"
        )

    def test_gunicorn_default_is_documented(self):
        """Yerel geliştirmede (compose yok) kullanılan varsayılan da açık olmalı."""
        conf = _read(GUNICORN_CONF)

        assert 'os.getenv("GUNICORN_BIND"' in conf
        assert (
            "8090" in conf
        ), "Yerel gelistirme portu (8090) gunicorn.conf.py'de belgelenmeli."


class TestNginxRouting:
    """nginx, uygulamanın tüm yüzeyini proxy'lemeli ve uygulama mantığını çalmamalı."""

    def test_root_location_proxies_to_api(self):
        """Regresyon: `location /` yoktu → HTML sayfalari uretimde 404'tu."""
        nginx = _read(NGINX_CONF)

        root_block = re.search(
            r"location\s+/\s*\{(?P<body>.*?)\n\s*\}", nginx, flags=re.S
        )
        assert (
            root_block
        ), "nginx.conf icinde 'location /' blogu yok — HTML sayfalari proxy'lenmiyor."
        assert "proxy_pass http://api;" in root_block.group("body")

    def test_upstream_host_matches_compose_service_name(self):
        nginx = _read(NGINX_CONF)
        compose = _read(COMPOSE_PROD)

        host = re.search(r"server\s+(\w+):\d+", nginx).group(1)
        assert re.search(
            rf"^  {host}:", compose, flags=re.M
        ), f"nginx upstream '{host}' adresini kullaniyor ama compose'da '{host}' servisi yok."

    def test_static_alias_matches_mounted_host_directory(self):
        nginx = _read(NGINX_CONF)
        compose = _read(COMPOSE_PROD)

        assert "alias /app/frontend/static/;" in nginx
        assert (
            "./frontend/static:/app/frontend/static:ro" in compose
        ), "nginx /static/ dosyalarini host'tan okuyabilmesi icin volume ile baglanmali."

    def test_precompressed_css_is_enabled(self):
        """style.min.css.gz commit edilir; nginx onu anlik gzip maliyeti olmadan sunmali."""
        nginx = _read(NGINX_CONF)

        static_block = re.search(
            r"location /static/\s*\{(?P<body>.*?)\n\s*\}", nginx, flags=re.S
        ).group("body")
        assert "gzip_static on;" in static_block

    def test_pwa_routes_are_not_shadowed_by_alias(self):
        """SW ve manifest tek kaynaktan (Flask) servis edilmeli."""
        nginx = _read(NGINX_CONF)

        assert "alias /app/mobile/sw.js" not in nginx, (
            "/sw.js nginx'te mobile/ dosyasina alias'lanmis — Flask'in web/mobil fallback "
            "mantigi ve Service-Worker-Allowed basligi baypas edilir."
        )
        assert (
            "alias /app/mobile/manifest.json" not in nginx
        ), "/manifest.json nginx'te mobile/ dosyasina alias'lanmis — web PWA yanlis manifest alir."
        assert "location /sw.js" not in nginx
        assert "location /manifest.json" not in nginx

    def test_app_defines_those_routes_itself(self):
        """Alias'lar kaldırıldığına göre route'lar Flask'ta tanımlı olmalı.

        Route'lar create_app refactoru ile `app/core/page_routes.py` gibi
        alt modullere tasinabilir; arama bu yuzden tek dosya degil tum
        `app/` paketi uzerinden yapilir.
        """
        app_sources = "\n".join(
            _read(path) for path in sorted((PROJECT_ROOT / "app").rglob("*.py"))
        )

        assert '@app.route("/sw.js")' in app_sources
        assert '@app.route("/manifest.json")' in app_sources
        assert '@app.route("/mobile/sw.js")' in app_sources

    def test_socketio_and_health_are_proxied(self):
        nginx = _read(NGINX_CONF)

        socket_block = re.search(
            r"location /socket\.io/\s*\{(?P<body>.*?)\n\s*\}", nginx, flags=re.S
        ).group("body")
        assert "proxy_pass http://api;" in socket_block
        assert 'proxy_set_header Connection "upgrade";' in socket_block

        health_block = re.search(
            r"location /health\s*\{(?P<body>.*?)\n\s*\}", nginx, flags=re.S
        ).group("body")
        assert "proxy_pass http://api;" in health_block


class TestComposeWiring:
    """Compose servisleri doğru ağ/env ile bağlanmalı."""

    @pytest.mark.parametrize("service", ["api", "nginx", "redis", "mongo"])
    def test_service_is_defined(self, service):
        compose = _read(COMPOSE_PROD)

        assert re.search(
            rf"^  {service}:", compose, flags=re.M
        ), f"'{service}' servisi compose'da yok."

    def test_api_container_does_not_need_host_frontend_mount(self):
        """frontend imaja gömülüdür; api servisi host'a bağımlı olmamalı."""
        compose = _read(COMPOSE_PROD)
        api_block = re.search(
            r"^  api:\n(?P<body>(?:.*\n)*?)(?=^  \w+:)", compose, flags=re.M
        ).group("body")

        assert (
            "./frontend" not in api_block
        ), "api servisi frontend'i host'tan baglamaya calisiyor; imaja gomulu olmasi yeterli."
        assert "GUNICORN_BIND=0.0.0.0:8000" in api_block

    def test_production_mode_and_fail_fast_are_enabled(self):
        compose = _read(COMPOSE_PROD)

        assert (
            "FLASK_ENV=production" in compose
        ), "Uretimde FLASK_ENV=production olmali; aksi halde zayif SECRET_KEY korumasi (fail-fast) devre disi kalir."


class TestRateLimitConfig:
    """Flask-Limiter storage sözleşmesi.

    Gerçek hata: api servisi coklu gunicorn worker ile calisirken
    RATELIMIT_STORAGE_URI memory:// birakilirdi; her worker kendi
    sayacini tuttugu icin rate limit etkin olarak N kat asiliyordu.
    """

    def test_rate_limit_storage_is_redis_in_production(self):
        compose = _read(COMPOSE_PROD)

        assert (
            "RATELIMIT_STORAGE_URI=redis://" in compose
        ), "Prod compose'da RATELIMIT_STORAGE_URI redis:// olmali; memory:// coklu worker'da rate limit'i etkisiz hale getirir."

    def test_api_depends_on_redis(self):
        compose = _read(COMPOSE_PROD)
        api_block = re.search(
            r"^  api:\n(?P<body>(?:.*\n)*?)(?=^  \w+:)", compose, flags=re.M
        ).group("body")

        assert (
            "redis" in api_block
        ), "api servisi redis'e bagimli degil; Redis hazir olmadan acilirsa rate limit storage hatasiyla cokebilir."

    def test_app_warns_on_memory_storage(self):
        """Uygulama tarafinda guvenlik agi: memory:// prod'da uyarilmali (uygulamada var)."""
        app_init = _read(PROJECT_ROOT / "app" / "__init__.py")

        assert "RATELIMIT_STORAGE_URI" in app_init
        assert "memory://" in app_init, (
            "app/__init__.py memory:// konfig uyarisi kaldırılmış — "
            "coklu worker'da sessiz rate-limit zaafiyetine geri donus riski."
        )
