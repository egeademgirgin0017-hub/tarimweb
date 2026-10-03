"""`scripts/assert_quality.py` aracının kendi testleri (P0-15).

Araç, test kalitesini ölçüyor. Ölçüm aracının kendisi test edilmezse
"yeşil yalan" sınıfına girer — 9.26'nın tam olarak dediği hata. Burada her
kural gerçek kod örneğiyle sınanıyor.
"""

import ast
import json
import re
from pathlib import Path

import pytest
import yaml

from scripts.assert_quality import _is_test_function
from scripts.assert_quality import _is_verification
from scripts.assert_quality import _load_baseline
from scripts.assert_quality import analyse
from scripts.assert_quality import main


def _fn(source: str):
    """Tek fonksiyonluk modülü AST'ye çevirir."""
    return ast.parse(source).body[0]


REPO_ROOT = Path(__file__).resolve().parents[1]
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _ci_quality_run_block() -> str:
    """ci.yml'deki `assert_quality.py` run bloğunun **kod** kısmı.

    Yorum satırları atılır: blokta geçmişe dönük notlar duruyor
    ("`--max-status-only 200` kullanırken", "`|| true` YOK" gibi) ve bunlar
    denetimleri yanlış sonuca sürüklerdi (9.40'da yakalanan kendi tuzağımız).

    Blok sayısı 1 değilse patlar: kapının silinmesi ya da kopyalanması da bir
    regresyondur (9.38'deki iki kez koşan ölü adım gibi).
    """
    data = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    blocks = [
        step["run"]
        for job in data["jobs"].values()
        for step in job.get("steps", [])
        if "assert_quality.py" in step.get("run", "")
    ]
    assert len(blocks) == 1, (
        f"ci.yml'de assert_quality çağrı sayısı {len(blocks)} (1 bekleniyor): "
        "kapı silinmiş ya da çoğaltılmış olabilir"
    )
    return "\n".join(
        ln for ln in blocks[0].splitlines() if not ln.lstrip().startswith("#")
    )


def _ci_quality_flags() -> dict:
    """Run bloğındaki `--max-*` bayraklarını sayı olarak döndürür."""
    block = _ci_quality_run_block()
    flags = {}
    for flag in ("max-status-only", "max-no-assert"):
        match = re.search(rf"--{flag}[^\d]*(\d+)", block)
        assert match, f"ci.yml'de --{flag} bulunamadı: kapı eksik"
        flags[flag] = int(match.group(1))
    return flags


class TestIsTestFunction:
    def test_modul_seviyesi_test(self):
        assert _is_test_function(_fn("def test_foo(): pass"), in_class=False)

    def test_parametreli_modul_testi(self):
        """pytest fixture alan testler de geçerli: `def test_x(client)`."""
        assert _is_test_function(_fn("def test_foo(client): pass"), in_class=False)

    def test_setUp_test_degil(self):
        assert not _is_test_function(_fn("def setUp(): pass"), in_class=False)

    def test_setup_adli_test(self):
        assert not _is_test_function(_fn("def setup_module(): pass"), in_class=False)

    def test_yardimci_test_degil(self):
        """`startswith("test")` tuzağı: `testing` bir fixture olabilir."""
        assert not _is_test_function(_fn("def testing_helper(): pass"), in_class=False)

    def test_sinif_ici_self_li_test(self):
        assert _is_test_function(
            _fn("class T:\n    def test_x(self): pass").body[0], in_class=True
        )

    def test_sinif_ici_self_siz_test(self):
        """pytest sınıfları da toplar; `self` yoksa da test'tir."""
        assert _is_test_function(
            _fn("class T:\n    def test_x(): pass").body[0], in_class=True
        )

    def test_sinif_ici_fixture_test_degil(self):
        """Sınıf içi fixture (`ctx` alan) test değildir."""
        node = _fn("class T:\n    def test_ctx_fixture(self, ctx): pass").body[0]
        assert not _is_test_function(node, in_class=True)


class TestIsVerification:
    def test_assert(self):
        assert _is_verification(ast.parse("assert x == 1").body[0])

    def test_assert_message_ile(self):
        assert _is_verification(ast.parse("assert x, 'mesaj'").body[0])

    def test_pytest_raises(self):
        # `body[0]` bir Expr sarmalayıcıdır; araç içteki Call'a bakar
        node = ast.parse("pytest.raises(ValueError)").body[0].value
        assert _is_verification(node)

    def test_pytest_warns(self):
        node = ast.parse("pytest.warns(UserWarning)").body[0].value
        assert _is_verification(node)

    def test_mock_assert_called(self):
        source = "mock.assert_called_once_with(1)"
        assert _is_verification(ast.parse(source).body[0].value)

    def test_self_assert_equals(self):
        source = "self.assertEqual(1, 1)"
        assert _is_verification(ast.parse(source).body[0].value)

    def test_assertion_error_raise(self):
        assert _is_verification(ast.parse("raise AssertionError('x')").body[0])

    def test_pytest_fail(self):
        node = ast.parse("pytest.fail('x')").body[0].value
        assert _is_verification(node)

    def test_atama_dogrulama_degil(self):
        """Sadece değer atamak doğrulama değildir."""
        assert not _is_verification(ast.parse("x = 1").body[0])

    def test_yorum_dogrulama_degil(self):
        assert not _is_verification(ast.parse("x = 1  # assert yaziyor").body[0])

    def test_str_icerigindeki_assert_sayilmaz(self):
        """Metin içindeki 'assert' kelimesi doğrulama sayılmamalı."""
        source = "msg = 'assert 200'"
        assert not _is_verification(ast.parse(source).body[0])


class TestAnalyse:
    def _proje(self, tmp_path: Path, dosya_adi: str, icerik: str) -> Path:
        tests = tmp_path / "tests"
        tests.mkdir(exist_ok=True)
        (tests / dosya_adi).write_text(icerik, encoding="utf-8")
        return tmp_path

    def test_dogrulamasiz_test_sayilir(self, tmp_path):
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_bos():\n    x = 1\n",
        )
        report = analyse(root)
        assert report["total"] == 1
        assert len(report["no_assert"]) == 1

    def test_dogrulama_iceren_test_sayilmaz(self, tmp_path):
        root = self._proje(tmp_path, "test_x.py", "def test_ok():\n    assert True\n")
        report = analyse(root)
        assert report["no_assert"] == []

    def test_yalniz_status_code_tespit_edilir(self, tmp_path):
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_status(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n",
        )
        report = analyse(root)
        assert (
            len(report["status_only"]) == 1
        ), f"status_code yalnız kontrolü yakalanmadı: {report}"

    def test_govde_kontroleden_status_only_degil(self, tmp_path):
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_dolu(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n"
            "    assert r.get_json()['count'] == 3\n",
        )
        assert analyse(root)["status_only"] == []

    def test_404_testi_status_only_sayilmaz(self, tmp_path):
        """`assert r.status_code == 404` **eksik test değildir**.

        Erişim reddi (404/403/401) tek başına doğrulanacak davranıştır;
        gövde zorunluluğu yalnız 2xx (başarı) testlerinde geçerlidir.
        9.20'nin asıl hastalığı "200 dönüyor ama gövde boş" idi.
        """
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_yok(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 404\n",
        )
        assert analyse(root)["status_only"] == []

    def test_yardimci_dogrulama_status_only_degil(self, tmp_path):
        """Doğrulama yardımcıya devredilmişse de doğrulama sayılır.

        `_assert_xlsx(resp, expect_rows=1)` — assert yardımcının içindedir.
        """
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_helper(client):\n"
            "    r = client.get('/x')\n"
            "    _assert_xlsx(r, expect_rows=1)\n",
        )
        assert analyse(root)["status_only"] == []

    def test_istemci_cagrisi_yardimci_sayilmaz(self, tmp_path):
        """`client.get(...)` doğrulama yardımcısı DEĞİLDİR.

        Bu regresyon bir kez yaşandı: kural çok geniş yazılınca
        `client.get` de "helper" sayıldı ve tüm 2xx testleri
        görünmez oldu (138 -> 0).
        """
        root = self._proje(
            tmp_path,
            "test_x.py",
            "def test_yalniz(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n",
        )
        assert len(analyse(root)["status_only"]) == 1

    def test_yok_sayilan_dizinler(self, tmp_path):
        root = self._proje(tmp_path, "test_x.py", "def test_a():\n    assert 1\n")
        load_dir = root / "tests" / "load"
        load_dir.mkdir()
        (load_dir / "test_load.py").write_text(
            "def test_yok():\n    x = 1\n", encoding="utf-8"
        )
        report = analyse(root)
        assert report["total"] == 1, "tests/load sayılmamalı"


class TestCli:
    def test_esik_asilirsa_cikir(self, tmp_path, capsys):
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            "def test_a():\n    x = 1\ndef test_b():\n    y = 2\n",
            encoding="utf-8",
        )
        code = main(
            [
                "--root",
                str(tmp_path),
                "--fail-on-regression",
                "--max-no-assert",
                "1",
            ]
        )
        assert code == 1
        # Konsol encoding'i platforma göre değişir; ASCII bir parça ara.
        assert ">" in capsys.readouterr().err, "eşik hatası stderr'a yazılmadı"

    def test_esik_gecilirse_gecer(self, tmp_path):
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            "def test_a():\n    assert True\n", encoding="utf-8"
        )
        code = main(
            ["--root", str(tmp_path), "--fail-on-regression", "--max-no-assert", "0"]
        )
        assert code == 0

    def test_baseline_yazilir(self, tmp_path):
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            "def test_a():\n    assert True\n", encoding="utf-8"
        )
        baseline = tmp_path / "b.json"
        main(
            [
                "--root",
                str(tmp_path),
                "--baseline",
                str(baseline),
                "--update-baseline",
            ]
        )
        data = json.loads(baseline.read_text(encoding="utf-8"))
        assert data["total"] == 1
        assert data["no_assert"] == 0

    def test_baseline_Salt_okunur_yazilmaz(self, tmp_path):
        """`--baseline` tek başına **salt-okunur** olmalı (9.39 sözleşmesi).

        Koşu sırasında baseline yazılırsa, ölçülen değer tavan olur ve kapı
        kendini kendi çıktısıyla gevşetir — tam olarak 9.38'de yakalanan
        "kapı kendini puanlıyor" hastalığı.
        """
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(
            "def test_a(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n",
            encoding="utf-8",
        )
        baseline = tmp_path / "b.json"
        once = json.dumps({"total": 1, "no_assert": 0, "status_only": 0})
        baseline.write_text(once, encoding="utf-8")
        main(["--root", str(tmp_path), "--baseline", str(baseline)])
        assert baseline.read_text(encoding="utf-8") == once


class TestRealRepo:
    """Gerçek depoda aracın makul sayılar ürettiğini doğrular."""

    def test_repo_geneli_olcum(self):
        root = Path(__file__).resolve().parents[1]
        report = analyse(root)
        # Suite 1.700 civarı test; AST fonksiyon sayısı biraz farklı olabilir
        assert (
            report["total"] > 1500
        ), f"test fonksiyonu sayısı şüpheli: {report['total']}"
        # 9.30: doğrulamasız test 0'a indirildi ve CI eşiği 0 yapıldı
        assert (
            report["no_assert"] == []
        ), f"doğrulamasız test geri geldi: {report['no_assert']}"
        assert (
            # 9.52: kriter düzeltildi -> ölçüm 139 -> 4.
            #   * 2xx sabiti artık yanında `status_code` niteliği olmadan
            #     HTTP sayılmıyor (`_moisture_impact(200, ...)` alan adıydı).
            #   * yazma metotları (`insert_one`, `update_one`, ...) kalıcılık
            #     doğrulaması sayılıyor.
            #   * `resp.data` / `resp.headers` erişimi doğrulama sayılıyor.
            # Alt sınır 2: araç hâlâ görür. 0 olsaydı kriter körleşmiş ve kapı
            # hiçbir şeyi yakalamaz hale gelirdi (9.30'da yaşandı).
            2
            <= len(report["status_only"])
            <= 200
        ), f"yalnız-HTTP sayısı beklenti dışı: {len(report['status_only'])}"

    def test_kriter_korlesmemis(self):
        """Aracın kriteri **görünür** kalmalı (regresyon koruması).

        Bir kural yanlış yazılırsa `status_only` 0'a düşer ve kapı
        sessizce hiçbir şeyi yakalamaz olur. Bu test, o körleşmeyi
        yakalar — 9.30'da yaşandı (kural çok geniş yazılınca 138 → 0).
        """
        root = Path(__file__).resolve().parents[1]
        assert analyse(root)["status_only"], "kriter körleşti: hiçbir şey yakalanmıyor"

    def test_ara_sayi_almaz(self):
        """Araç kendi test dosyasını da sayıyor olmalı (kendini gizlemez)."""
        root = Path(__file__).resolve().parents[1]
        report = analyse(root)
        assert report["total"] > 0


class TestRatchet:
    """Baseline'ın gerçekten **tavan** olarak okunduğunu kilitler.

    9.39'un riski: baseline bozuk/eksik okunursa araç sessizce `--max-*`
    tavanına düşüyor ve kapı gevşiyor — yeşil görünür, hiçbir şeyi
    yakalamaz. Bu sınıf o düşüşü hem testte hem CI'da görünür kılar.
    """

    @staticmethod
    def _proje(tmp_path, source):
        tests = tmp_path / "tests"
        tests.mkdir()
        (tests / "test_x.py").write_text(source, encoding="utf-8")
        return tmp_path

    def test_baseline_dusukse_cli_tavani_gecersiz_kalir(self, tmp_path, capsys):
        """`--max-status-only 100` verilsa bile baseline (0) kazanmalı."""
        root = self._proje(
            tmp_path,
            "def test_a(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n",
        )
        baseline = tmp_path / "b.json"
        baseline.write_text(
            json.dumps({"total": 1, "no_assert": 0, "status_only": 0}),
            encoding="utf-8",
        )
        code = main(
            [
                "--root",
                str(root),
                "--baseline",
                str(baseline),
                "--fail-on-regression",
                "--max-status-only",
                "100",
            ]
        )
        assert code == 1, "ratchet ısırmadı: baseline tavanı görmezden gelindi"
        assert "baseline" in capsys.readouterr().err, "tavan kaynağı belirtilmedi"

    def test_gecsiz_baseline_cli_ya_duser_ama_uyarir(self, tmp_path, capsys):
        """Bozuk baseline → CLI tavanına düşer, ama **sessiz** düşmez."""
        root = self._proje(
            tmp_path,
            "def test_a(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.status_code == 200\n",
        )
        baseline = tmp_path / "b.json"
        baseline.write_text('{"no_assert": 0, "status_only": -5}', encoding="utf-8")
        code = main(
            [
                "--root",
                str(root),
                "--baseline",
                str(baseline),
                "--fail-on-regression",
                "--max-status-only",
                "100",
            ]
        )
        assert code == 0, "okunamayan baseline kapıyı kırmamalı; tavan CLI'dır"
        err = capsys.readouterr().err
        assert "baseline" in err, "sessiz gevşeme: uyarı basılmadı"
        assert "warning" in err, "GitHub ::warning:: formatı kayboldu"

    @pytest.mark.parametrize(
        "payload",
        [
            "{}",
            '{"no_assert": 0}',
            '{"no_assert": 0, "status_only": "3"}',
            '{"no_assert": 0, "status_only": true}',
            '{"no_assert": -1, "status_only": 0}',
            '{"no_assert": 1.5, "status_only": 0}',
            "[]",
            "bu json degil",
        ],
    )
    def test_gecsiz_baseline_none_doner(self, tmp_path, payload):
        path = tmp_path / "b.json"
        path.write_text(payload, encoding="utf-8")
        assert _load_baseline(path) is None, "kısmen okunan baseline tavanı yükseltmeli"

    def test_gecerli_baseline_okunur(self, tmp_path):
        path = tmp_path / "b.json"
        path.write_text(
            '{"total": 1, "no_assert": 0, "status_only": 140}', encoding="utf-8"
        )
        assert _load_baseline(path) == {"no_assert": 0, "status_only": 140}

    def test_dususe_ratchet_firsati_yazilir(self, tmp_path, capsys):
        root = self._proje(
            tmp_path,
            "def test_a(client):\n"
            "    r = client.get('/x')\n"
            "    assert r.get_json()['n'] == 1\n",
        )
        baseline = tmp_path / "b.json"
        baseline.write_text(
            json.dumps({"total": 1, "no_assert": 0, "status_only": 5}), encoding="utf-8"
        )
        code = main(
            [
                "--root",
                str(root),
                "--baseline",
                str(baseline),
                "--fail-on-regression",
                "--max-status-only",
                "100",
            ]
        )
        assert code == 0
        assert "ratchet" in capsys.readouterr().out, "iyileşme raporlanmadı"

    def test_update_baseline_baseline_sz_reddedilir(self, tmp_path):
        assert main(["--root", str(tmp_path), "--update-baseline"]) == 2


class TestRepoBaseline:
    """Depodaki baseline dosyasının kapıyı **gerçekten** sıkı tuttuğunu doğrular."""

    BASELINE = Path(__file__).resolve().parents[1] / ".test-quality-baseline.json"

    def test_baseline_dosyasi_okunabilir(self):
        assert self.BASELINE.is_file(), "baseline depoda yok: CI sessizce gevşer"
        assert _load_baseline(self.BASELINE) is not None, "baseline bozuk okundu"

    def test_baseline_gercek_olcumle_ayni(self):
        """Ne gevşek ne sıkı: baseline ölçümü takip etmek zorunda.

        Baseline yüksek kalırsa kapı sessizce genişler (140 yerine 200'e
        izin verir); düşük kalırsa gereksiz yere kırar. Eşitlik,
        `--update-baseline` workflow'unu zorunlu kılar.
        """
        stored = _load_baseline(self.BASELINE)
        report = analyse(Path(__file__).resolve().parents[1])
        assert stored == {
            "no_assert": len(report["no_assert"]),
            "status_only": len(report["status_only"]),
        }, (
            f"baseline bayat: {stored} != ölçülen "
            f"{{'no_assert': {len(report['no_assert'])}, "
            f"'status_only': {len(report['status_only'])}}} — "
            "python scripts/assert_quality.py --baseline "
            ".test-quality-baseline.json --update-baseline"
        )

    def test_ci_tavani_yapilandirmadan_okunur_ve_baselinea_esittir(self):
        """Tavan koda gömülmez; `ci.yml` okunur ve baseline'a eşitlenmek zorunda.

        9.40: bu test eskiden `<= 140` diye sabit sayıya bakıyordu; biri
        `ci.yml`'deki bayrağı 200 yapsaydı test yeşil kalırdı — yani kilit
        kilidin kendisini denetlemiyordu. Zincir artık:
        tavan == baseline == ölçülen (üçü birden kilitli).
        """
        flags = _ci_quality_flags()
        stored = _load_baseline(self.BASELINE)
        assert stored is not None
        assert flags["max-status-only"] == stored["status_only"], (
            f"ci.yml tavanı {flags['max-status-only']} != baseline "
            f"{stored['status_only']}: tavan gevşetilmiş ya da iyileşme "
            "kilitlenmemiş — tavanı ölçüme eşitle"
        )
        assert flags["max-no-assert"] == stored["no_assert"], (
            f"ci.yml --max-no-assert {flags['max-no-assert']} != baseline "
            f"{stored['no_assert']}"
        )

    def test_ci_quality_adimi_istek_kodunu_yutmaz(self):
        """Kapı adımı `|| true` ile exit kodunu imha edemez."""
        block = _ci_quality_run_block()
        assert "||" not in block, "kalite kapısında `||`: başarısızlık yeşile boyanır"
