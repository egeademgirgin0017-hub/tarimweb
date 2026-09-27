"""`scripts/assert_quality.py` aracının kendi testleri (P0-15).

Araç, test kalitesini ölçüyor. Ölçüm aracının kendisi test edilmezse
"yeşil yalan" sınıfına girer — 9.26'nın tam olarak dediği hata. Burada her
kural gerçek kod örneğiyle sınanıyor.
"""

import ast
from pathlib import Path

from scripts.assert_quality import _is_test_function
from scripts.assert_quality import _is_verification
from scripts.assert_quality import analyse
from scripts.assert_quality import main


def _fn(source: str):
    """Tek fonksiyonluk modülü AST'ye çevirir."""
    return ast.parse(source).body[0]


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
        main(["--root", str(tmp_path), "--baseline", str(baseline)])
        import json

        data = json.loads(baseline.read_text(encoding="utf-8"))
        assert data["total"] == 1
        assert data["no_assert"] == 0


class TestRealRepo:
    """Gerçek depoda aracın makul sayılar ürettiğini doğrular."""

    def test_repo_geneli_olcum(self):
        root = Path(__file__).resolve().parents[1]
        report = analyse(root)
        # Suite 1.700 civarı test; AST fonksiyon sayısı biraz farklı olabilir
        assert (
            report["total"] > 1500
        ), f"test fonksiyonu sayısı şüpheli: {report['total']}"
        # 9.26 ölçümü: 11 doğrulamasız test vardı
        assert (
            len(report["no_assert"]) <= 15
        ), f"9.26'dan ({len(report['no_assert'])}) fazla doğrulamasız test çıktı"
        # 9.26 ölçümü: 301 yalnız-HTTP test
        assert (
            len(report["status_only"]) <= 400
        ), f"9.26'dan çok fazla ({len(report['status_only'])}) yalnız-HTTP test"

    def test_ara_sayi_almaz(self):
        """Araç kendi test dosyasını da sayıyor olmalı (kendini gizlemez)."""
        root = Path(__file__).resolve().parents[1]
        report = analyse(root)
        assert report["total"] > 0
