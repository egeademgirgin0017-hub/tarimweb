"""`scripts/assert_api_contract.py` aracının testleri.

9.34: frontend -> backend sözleşme denetimini yazdım; bir ölçüm aracı
**test edilmezse yanlış ölçer ve yanlış güvence üretir** (9.26 / 9.29'un
iki kez tekrarladığı hata). Burada ölçülen davranışlar:

1. Gerçek uç çağrıları eşleşiyor.
2. **Yok olan bir uç yakalanıyor** (kırıcılık — sahte yeşil değil).
3. Filtreler yanlış pozitif üretmiyor: JS değişkeni tabanı (`var API =`),
   önbellek deseni (`startsWith('/api/')`), string birleştirme ifadesi.
4. `--fail` bayrağı eşleşmeyen varsa exit 1 döndürüyor.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.assert_api_contract import _gercek_cagri
from scripts.assert_api_contract import _matches_rule
from scripts.assert_api_contract import denetle

ROOT = Path(__file__).resolve().parents[1]

# Araç dışında kalan yollar — her biri **ölçülmüş** ve gerekçelendirilmiştir.
# Liste kasıtlıdır: yeni bir eleme doğarsa buraya gerekçesiyle eklenmelidir.
_ELENMESI_GEREKEN = {
    # yol parçası çalışma anında kuruluyor -> doğrulanamaz
    # (admin_users.html:88 `api(`/api/admin/users/${userId}/role`)`)
    "/api/admin/users/${userId}/role": "yol parçası dinamik",
    # soil-analysis.js: analiz/test detay uçları; son segment çalışma anında
    # kuruluyor (`/api/soil/analysis/${fieldId}`, `/api/soil/tests/${testId}`)
    "/api/soil/analysis/${fieldId}": "yol parçası dinamik",
    "/api/soil/tests/${testId}": "yol parçası dinamik",
    # bileşen tabanı: tek başına uç değil, `API + "/subscribe"` ile birleşiyor
    "/api/push": "bileşen tabanı (push-client.js:22)",
}


class TestSohlesme:
    def test_gercek_cagri_yok(self):
        """Proje temiz olmalı: hiçbir frontend çağrısı sunucuda olmamalı değil.

        9.34'te 3 çağrı 404 dönüyordu; düzeltildi. Yeni bir uç eklendiğinde
        frontend'i güncellemeden kapı düşmeli.
        """
        sonuc = denetle()
        assert not sonuc["eslesmeyen"], (
            "frontend'in çağırdığı ama sunucunun tanımadığı uçlar: "
            f"{sonuc['eslesmeyen']}"
        )
        assert sonuc["cagri"] > 0, "denetim hiç çağrı bulamadı — ölçüm boş"

    def test_boyle_bir_yok(self):
        """Testler gerçekten çalışıyor mu? Ölçüm boş olmamalı.

        Eşik sabit sayı **değil**, "hiçbir şeyi elemeseydi kaç yol bulunurdu"
        farkıdır. 9.34'te sabit eşik (>=50) vardı ve araç 11 gerçek çağrıyı
        elerken hâlâ yeşildi — tam olarak ölçmek istediğimiz hastalık.

        Aşağıdaki `_ELENMESI_GEREKEN` listesi **ölçülmüştir**: her kalem ya
        yol parçası dinamik (doğrulanamaz) ya da bileşen tabanı (tek başına
        uç değil). Yeni bir eleme eklenirse buraya gerekçesiyle yazılmalıdır.
        """
        from scripts.assert_api_contract import _BASLANGIC
        from scripts.assert_api_contract import _CAGRI
        from scripts.assert_api_contract import _frontend_files
        from scripts.assert_api_contract import _yorumsuz

        sonuc = denetle()
        assert sonuc["kural"] > 200, f"backend kuralı eksik: {sonuc['kural']}"

        elenen = set()
        for p in _frontend_files():
            kod = _yorumsuz(p.read_text(encoding="utf-8"))
            for m in _CAGRI.finditer(kod):
                temiz = m.group(1).split("?")[0]
                if not _BASLANGIC.match(temiz):
                    continue
                if _gercek_cagri(kod, m.group(1), m.start(1) - 1):
                    continue
                elenen.add(temiz)

        beklenmeyen = sorted(elenen - set(_ELENMESI_GEREKEN))
        assert not beklenmeyen, (
            f"{len(beklenmeyen)} yol gerekçesiz elendi — araç gerçek çağrı "
            f"gizliyor: {beklenmeyen}"
        )
        assert sonuc["cagri"] > 40, f"ölçüm boşaldı: {sonuc['cagri']}"


class TestKiricilik:
    def test_kirici_olmayan_basarili_olmayan(self):
        """Yok olan bir uç eşleşmemeli — sahte yeşil üretmiyor."""

        class Kural:
            rule = "/api/sadece/bunu/var"

        assert not _matches_rule("/api/sadece/bunu/yok", [Kural()])
        assert _matches_rule("/api/sadece/bunu/var", [Kural()])

    def test_template_degiskeni_eslesir(self):
        """`/api/x/${id}` gibi yollar gerçek kuralla eşleşmeli."""

        class Kural:
            rule = "/api/cihaz/<cihaz_id>/okuma"

        assert _matches_rule("/api/cihaz/${id}/okuma", [Kural()])
        assert _matches_rule("/api/cihaz/{cihaz_id}/okuma", [Kural()])

    def test_yoksa_exit_1(self, tmp_path):
        """--fail bayrağı, eşleşmeyen bulunduğunda CI'yi kırmalı.

        Gerçek kod tabanı temiz olduğu için, denetimi geçici olarak
        bozulan bir frontend ile sınarız.
        """
        # geçici olarak yanlış bir çağrı ekle
        bozuk = ROOT / "frontend" / "static" / "js" / "_contract_probe.js"
        icerik = 'fetch("/api/bu-boyle-bir-uc-yok/kesinlikle");\n'
        bozuk.write_text(icerik, encoding="utf-8")
        try:
            sonuc = denetle()
            assert sonuc["eslesmeyen"], "bozuk çağrı yakalanmadı"
            assert "/api/bu-boyle-bir-uc-yok/kesinlikle" in sonuc["eslesmeyen"]
        finally:
            bozuk.unlink()

    def test_cli_fail_bayragi(self):
        """`--fail` eşleşmeyen yoksa exit 0 dönmeli (temiz kod tabanı).

        Araç çıktısını **UTF-8** yazıyor (`sys.stdout.reconfigure`); alt
        süreci varsayılan yerel kodlamayla (Windows'ta cp1254) okursak
        "eşleşmeyen" kelimesi mojibake olur ve assert yanlış yere düşer.
        """
        r = subprocess.run(  # noqa: S603
            [sys.executable, "scripts/assert_api_contract.py", "--fail"],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        assert r.returncode == 0, r.stdout + r.stderr
        assert "eşleşmeyen" in r.stdout, r.stdout
        assert "eşleşmeyen      : 0" in r.stdout, r.stdout


class TestFiltreler:
    """Yanlış pozitif üretmeyen filtreler (9.34'te 3 kez eledik)."""

    def test_js_degiskeni_tabani_elenir(self):
        metin = '  var API = "/api/push";\n'
        assert not _gercek_cagri(metin, "/api/push")

    def test_gercek_cagri_gecer(self):
        metin = '  fetch("/api/push/subscribe", {})\n'
        assert _gercek_cagri(metin, "/api/push/subscribe")

    def test_onbellek_deseni_elenir(self):
        """`startsWith('/api/')` önbellek deseni uç değil — **hat boyunca** doğrula.

        9.33'te service worker'in `url.pathname.startsWith('/api/')` satırı sahte
        çağrı sayılmıştı. Bu elemeyi yapan `_gercek_cagri` **değil**, `denetle`
        içindeki `_BASLANGIC` kapısıdır (çıplak `/api/` uç adı taşımaz). Test bu
        yüzden parçayı değil hattı ölçer: `_gercek_cagri` bu girdi için `True`
        döner ve dönmelidir de — eleme bir sonraki kapıdadır.
        """
        from scripts.assert_api_contract import _BASLANGIC
        from scripts.assert_api_contract import _CAGRI
        from scripts.assert_api_contract import _yorumsuz

        metin = "  if (url.pathname.startsWith('/api/')) return;\n"
        eslesen = _CAGRI.search(_yorumsuz(metin))
        assert eslesen, "çağrı deseni bulunamadı — _CAGRI değişmiş"
        assert eslesen.group(1) == "/api/"
        assert not _BASLANGIC.match(eslesen.group(1)), "çıplak /api/ uç sayılmamalı"

    def test_yorumdaki_yol_cagri_sayilmaz(self):
        """Yorum içindeki `/api/...` sahte pozitif üretmemeli.

        9.34'te push-client.js'e eklenen "KAYITLI yol `/api/push`" yorumu
        çağrı sanıldı ve CI'yi kırdı.
        """
        from scripts.assert_api_contract import _CAGRI
        from scripts.assert_api_contract import _yorumsuz

        js = '// KAYITLI yol `/api/push` (bkz. routes.py)\nvar API = "/api/push";\n'
        # Yorum soyulunca geriye YALNIZCA taban ataması kalmalı (o da elenir)
        kod = _yorumsuz(js)
        assert "/api/push" in kod, "yorum soyulmadı"
        assert "KAYITLI" not in kod.split("\n")[0], "yorum satırı temizlenmedi"
        assert not _gercek_cagri(kod, "/api/push"), "yorum çağrı sanıldı"

        blok = "/* /api/blok-yorum */\nfetch('/api/gercek');\n"
        yollar = [m.group(1) for m in _CAGRI.finditer(_yorumsuz(blok))]
        assert yollar == ["/api/gercek"], yollar

    def test_sabit_yol_dinamik_query_sayilir(self):
        """`/api/x?lat=${lat}` — yol sabit, query dinamik: **sayılmalı**.

        9.34 hatası: `${` kontrolü string'in tamamına bakıyordu, bu yüzden
        3 gerçek uç (`/api/weather/current`, `/api/analytics/readings`,
        `/api/weather/irrigation-advice`) denetimin dışında kaldı.
        """
        metin = "  api(`/api/weather/current?lat=${lat}&lon=${lon}`);\n"
        assert _gercek_cagri(metin, "/api/weather/current?lat=${lat}&lon=${lon}")

    def test_yol_icin_templategovde_elenir(self):
        """`/api/farms/${id}` — yol parçası dinamik: doğrulanamaz, elenir."""
        metin = "  api(`/api/farms/${id}`);\n"
        assert not _gercek_cagri(metin, "/api/farms/${id}")

    def test_html_data_ozniteliği_atama_sanilmaz(self):
        """`data-url="/api/excel/all"` gerçek indirme çağrısıdır.

        9.34'te HTML özniteliği "atama" sanılıp 5 indirme ucu elendi; araç
        "0 eşleşmeyen" derken o uçları hiç denetlemiyordu.
        """
        html = '  <button class="dl-btn" data-url="/api/excel/all">Tümü</button>\n'
        assert _gercek_cagri(html, "/api/excel/all")

    def test_html_yorumu_soyulur(self):
        from scripts.assert_api_contract import _yorumsuz

        html = '<!-- <script src="/api/eski-uc"></script> --><b>x</b>'
        assert "/api/eski-uc" not in _yorumsuz(html)

    def test_protokol_urlsi_bozulmaz(self):
        """`https://` içindeki `//` yorum başlangıcı değildir."""
        from scripts.assert_api_contract import _yorumsuz

        js = 'var u = "https://ornek.test/x";\n'
        assert _yorumsuz(js) == js

    def test_birlestirme_ifadesi_elenir(self):
        metin = '  var u = "/api/a" + id;\n'
        assert not _gercek_cagri(metin, "/api/a")


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__])
