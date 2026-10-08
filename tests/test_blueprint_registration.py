"""Blueprint kayıt denetimi — "tanımlı" ile "erişilebilir" aynı şey değil.

9.32'de `app/search/engine.py` ikinci bir arama modülü olduğu ve
blueprint'i **hiçbir yerde kayıtlı olmadığı** için o uçların 404 döndürdüğü
bulundu — buna rağmen "import edilebiliyor" testleri yeşildi.

Bu dosya aynı hastalığı **proje genelinde** kapatır: diskte tanımlı her
blueprint gerçekten uygulamaya kayıtlı mı?
"""

import ast
from pathlib import Path

import pytest

from tests.conftest import register_and_login

APP_ROOT = Path(__file__).resolve().parents[1]

# Kayıt defterinde **bulunması beklenen** blueprint adları. Bunlar kullanıcıya
# açık yüzeyler; kayıt unutulursa uçları 404 döner.
_KAYITLI_OLMASI_GEREKEN = (
    "admin",
    "admin_web",
    "analytics",
    "analytics_api",
    "api_v1",
    "authentication",
    "automation",
    "backup",
    "compare",
    "crops",
    "devices",
    "docs",
    "email",
    "excel_export",
    "export",
    "farm_devices",
    "farms",
    "fields",
    "gdpr",
    "images",
    # `app/iot/routes.py` tek parça bir "iot" blueprint'iydi; paketleşince
    # sorumluluk başına bir blueprint'e bölündü (`routes/{device,sensor,ota}.py`).
    # Üçü de aynı `/api/iot` ön ekini paylaşır; her biri ayrı kaydedilir.
    "iot_device",
    "iot_sensor",
    "iot_ota",
    # 9.33: bu ikisi **tanımlıydı ama kayıtsızdı** → uçları 404 döndürüyordu.
    # Kurtarıldılar; listeye yazılmalarının sebebi biri kaydı silerse bunun
    # sessizce değil testle yakalanmasıdır.
    "iot_comms",
    "irrigation",
    "irrigation_farm",
    "map",
    "ml",
    "monitoring",
    "notifications",
    "push",
    "reports",
    "search",
    "sensors",
    "system",
    "users",
    "utilities",
    "weather",
    # 9.33: `weather/routes.py` current/forecast veriyor, `history` yalnız bu
    # modülde. Kayıtsızdı → `/api/weather/history` 404'tü.
    "weather_api",
    "ws_stats",
    # AI paneli; frontend `ai-widget.js` bu ucları çağırıyor (9.34). Kayıt
    # düşerse widget sessizce boş kalır.
    "ai_dashboard",
)

# Bilinen kayıtsız blueprint'ler ve gerekçeleri. Liste **kasıtlı**dır: her
# kalem "bu yüzey kasıtlı olarak kapalı" kararını belgeler. Yeni bir kalem
# eklenirse gerekçe yazılmalıdır.
#
# 9.35 notu: burada `ai_dashboard` da "kapsam dışı" diye listeleniyordu; bu
# **bayat bir iddiaydı** — blueprint kayıtlı ve frontend ona bağımlı. Biri
# bu satırı okuyup kaydı kaldırsaydı AI widget'ı kırılırdı. Ölçüm: kayıtlı
# 6 uç, `ai-widget.js` iki tanesini çağırıyor.
_KASITLI_KAYITSIZ = {
    "ai": "ML eğitim katmanı; `ai_dashboard` üzerinden sunuluyor (25.09 kararı)",
}


def _blueprints_on_disk() -> dict:
    """Diskte tanımlı blueprint adı → tanımlandığı dosya."""
    found = {}
    for root in ("app", "ai"):
        for path in sorted((APP_ROOT / root).rglob("*.py")):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if not (
                    isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                ):
                    continue
                func = node.value.func
                if not (isinstance(func, ast.Name) and func.id == "Blueprint"):
                    continue
                if not (
                    node.value.args and isinstance(node.value.args[0], ast.Constant)
                ):
                    continue
                found.setdefault(
                    node.value.args[0].value, path.relative_to(APP_ROOT).as_posix()
                )
    return found


class TestBlueprintRegistration:
    """Her tanımlı blueprint ya kayıtlı ya da kasıtlı olarak kapalı olmalı."""

    @pytest.fixture(scope="class")
    def on_disk(self):
        return _blueprints_on_disk()

    def test_kritik_blueprintlar_kayitli(self, app, on_disk):
        """Beklenen her blueprint **gerçekten** kayıtlı olmalı.

        `is not None` / "import edilebiliyor" yetmez: 9.32'de tam olarak bu
        yüzden 3 uc sessizce 404 veriyordu.
        """
        names = {bp.name for bp in app.blueprints.values()}
        missing = [bp for bp in _KAYITLI_OLMASI_GEREKEN if bp not in names]
        assert not missing, f"kayıtsız blueprint'ler (uçları 404 döner): {missing}"

    def test_kayitsizlar_listede_gerekceli(self, app, on_disk):
        """Diskte tanımlı ama kayıtsız her blueprint **kasıtlı** olmalı.

        9.32'de `search_service` gibi kayıtsız blueprint'ler sessizce 404
        veriyordu. Bu test, yeni bir kayıtsız blueprint eklendiğinde düşer.
        """
        registered = {bp.name for bp in app.blueprints.values()}
        unregistered = sorted(set(on_disk) - registered)
        undocumented = [b for b in unregistered if b not in _KASITLI_KAYITSIZ]
        assert not undocumented, (
            "kayıt unutulmuş blueprint'ler — uçları 404 döner: "
            f"{[(b, on_disk[b]) for b in undocumented]}"
        )

    def test_try_except_ile_kayit_sessizce_dusmemeli(self, app):
        """`email` ve `ai_dashboard` try/except içinde kaydediliyor.

        Import başarısız olursa uygulama **sessizce** eksik çalışır; kayıt
        defterine bakan bu test düşüşü yakalar.
        """
        names = {bp.name for bp in app.blueprints.values()}
        assert "email" in names, "email blueprint'i kayıt hatasıyla sessizce düştü"
        assert "ai_dashboard" in names, "ai_dashboard blueprint'i sessizce düştü"

    def test_kayitli_blueprint_gercekten_erisilebilir(self, client, app):
        """Kayıtlı blueprint'in ucu 404 vermemeli ve çalışmalı.

        Son savunma hattı: `blueprints` defterinde görünmek tek başına
        yeterli değil, uç gerçekten yönlendirilmiş olmalı. Arama ucu oturum
        ister → kimliksiz 401, oturumlu 200.
        """
        from tests.conftest import auth_headers

        kimliksiz = client.get("/api/search?q=bulunamayacak")
        assert kimliksiz.status_code != 404, "arama ucu kayıtsız (404)"

        headers = auth_headers(register_and_login(client))
        resp = client.get("/api/search?q=bulunamayacak-bir-kayit", headers=headers)

        assert resp.status_code == 200, resp.get_data(as_text=True)
        assert "results" in resp.get_json()
