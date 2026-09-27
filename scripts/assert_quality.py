"""Test kalitesi denetimi: gövdesi doğrulama içermeyen testleri sayar.

9.26 (P0-15) bulgusu: 1.454 test fonksiyonunun bir kısmı hiçbir doğrulama
içermiyordu; AST %99,2 "doğrulama oranı" çıkardı ama bu oran **kıvam
ölçmez** — `assert resp.status_code == 200` da bir doğrulamadır ve bugün
kanıtlanan asıl ölümcül sınıf tam olarak budur: **HTTP kodu doğru + gövde
boş**.

Bu araç üç sayı üretir:

1. ``no_assert``      — hiç doğrulama içermeyen testler (hedef: 0)
2. ``status_only``    — YALNIZCA HTTP durum kodu doğrulayan testler
3. ``total``          — toplam test fonksiyonu

``--fail-on-regression`` ile, sayılar ``--max-no-assert`` /
``--max-status-only`` eşiklerini aşarsa CI kırılır. Eşikler
``--baseline`` ile bir dosyaya yazılıp sonraki koşularda karşılaştırılır
(burndown için).

Doğrulama sayılan yapılar: ``assert``, ``pytest.raises``,
``pytest.warns``, ``unittest.TestCase.assert*``, mock
``assert_called*``/``assert_awaited*``, ``self.assert*``, ``pytest.fail``,
``pytest.xfail`` ve ``AssertionError`` yükselten ``raise``.

Kullanım:
    python scripts/assert_quality.py
    python scripts/assert_quality.py --baseline .test-quality-baseline.json
    python scripts/assert_quality.py --fail-on-regression \\
        --max-no-assert 0 --max-status-only 250
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

TEST_FILE_RE = re.compile(r"^test_.*\.py$")
TEST_FUNC_NAMES = {"test", "setUp", "tearDown", "asyncSetUp"}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _test_files(root: Path) -> list[Path]:
    """`tests/` altındaki test dosyaları (yok sayılan dizinler hariç)."""
    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        return []
    skip = {"load", "security", "__pycache__", "load_test.py"}
    return [
        path
        for path in sorted(tests_dir.rglob("*.py"))
        if TEST_FILE_RE.match(path.name) and not (set(path.parts) & skip)
    ]


def _dotted_name(node: ast.AST) -> str:
    """`pytest.raises` / `self.assertEqual` gibi çağrı zincirini metne çevirir.

    `pytest.raises(...)` → AST: Call(func=Attribute(value=Name('pytest'),
    attr='raises')). Zincir kökten uca doğru kurulmalı, yoksa yalnız
    son segment ("raises") döner ve `startswith("pytest.")` eşleşmez.
    """
    parts: list[str] = []
    current: ast.AST = node
    while True:
        if isinstance(current, ast.Call):
            current = current.func
            continue
        if isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
            continue
        if isinstance(current, ast.Name):
            parts.append(current.id)
        break
    # Zincir kökten uca toplandı; ters çevirerek `pytest.raises` sırasını al.
    return ".".join(reversed(parts)) if parts else ""


def _is_test_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef, in_class: bool
) -> bool:
    """`test` / `test_*` adlı fonksiyon.

    Dikkat: `name.startswith("test")` **yanlış** — `testing_helper` gibi
    yardımcılar da yakalanır. Kurallar:
      - ad tam olarak `test` ya da `test_` önekiyle başlamalı
      - pytest **fixture parametresi alan** testler de geçerli
        (`def test_x(client, mongodb)`) — bu yüzden modül seviyesinde
        parametre sayısına bakılmaz
      - sınıf içinde `self` sayılmaz; **ek** parametre varsa o zaman
        yardımcı metottur (pytest sınıf fixture'ını parametreyle geçmez)
    """
    if not (node.name == "test" or node.name.startswith("test_")):
        return False
    args = node.args
    positional = list(args.posonlyargs) + list(args.args)
    if args.vararg or args.kwarg:
        return False
    if not in_class:
        return True
    return len(positional) == 0 or (
        len(positional) == 1 and positional[0].arg == "self"
    )


def _is_verification(node: ast.AST) -> bool:
    """Bu düğüm gerçek bir doğrulama mı?"""
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Raise):
        exc = node.exc
        if isinstance(exc, ast.Call):
            exc = exc.func
        name = exc.id if isinstance(exc, ast.Name) else getattr(exc, "attr", "")
        return name in ("AssertionError", "pytest.fail", "Failed", "XFailed")
    if isinstance(node, ast.Call):
        dotted = _dotted_name(node)
        if dotted.startswith("pytest.raises") or dotted.startswith("pytest.warns"):
            return True
        if dotted.startswith("pytest.fail") or dotted.startswith("pytest.xfail"):
            return True
        if "assert" in dotted.rsplit(".", 1)[-1]:
            # assert_called*, assert_awaited*, assertEqual, assertRaises, ...
            return True
    return False


def _mentions_status_code(node: ast.AST) -> bool:
    """Gövde yalnız HTTP durum kodu mu kontrol ediyor?"""
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr in ("status_code", "status"):
            return True
        if isinstance(child, ast.Constant) and child.value in (200, 201, 202, 204):
            return True
    return False


def _iter_test_functions(tree: ast.AST):
    """Tüm test fonksiyonlarını (modül seviyesi + sınıf içi) üretir.

    Dikkat: `ast.walk` **her iki seviyeyi de gezer**; sınıf içi metotlar
    hem `ClassDef` dalında hem `ast.walk` içinde görünür. Bu yüzden önce
    sınıf içi metotların kimliği toplanır, sonra modül dalında **aynı
    düğümler elenir** — aksi hâlde her sınıf içi test iki kez sayılır
    (ölçülen hata: aynı isim iki kez listeleniyordu).
    """
    in_class: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    _is_test_function(child, in_class=True)
                ):
                    in_class.add(id(child))
                    yield child
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
            id(node) not in in_class and _is_test_function(node, in_class=False)
        ):
            yield node


def analyse(root: Path) -> dict[str, Any]:
    total = 0
    no_assert: list[str] = []
    status_only: list[str] = []

    for path in _test_files(root):
        tree = ast.parse(_read(path), filename=str(path))
        for node in _iter_test_functions(tree):
            total += 1
            where = f"{path.relative_to(root).as_posix()}::{node.name}"
            # Yalnız bu fonksiyonun kendi gövdesi sayılır; iç içe
            # yardımcı fonksiyonların assert'leri testin doğrulaması sayılmaz
            # (aksi hâlde test dolaylı olarak "yeşil" olur).
            if not any(_is_verification(child) for child in ast.walk(node)):
                no_assert.append(where)
            elif (
                _mentions_status_code(node)
                # Gövde zorunluluğu YALNIZ başarı (2xx) bekleyen testlerde:
                # "200 dönüyor ama gövde boş" 9.20'nin asıl hastalığı.
                # 404/403/401 testlerinde durum kodu tek başına geçerli
                # bir doğrulamadır (erişim reddi = doğrulanan davranış).
                and _expected_success_codes(node)
                and not (_verifies_body(node) or _calls_assert_helper(node))
            ):
                status_only.append(where)

    return {
        "total": total,
        "no_assert": sorted(no_assert),
        "status_only": sorted(status_only),
    }


def _expected_success_codes(node: ast.AST) -> set[int]:
    """Testin **başarı (2xx)** beklediği HTTP kodları.

    Neden ayrım şart: `assert r.status_code == 404` **eksik bir test
    değildir** — 404'ün gövdesi zaten "kaynak bulunamadı" JSON'udur ve
    erişim reddi tek başına doğrulama nesnesidir. Sorun, **200** dönen
    bir uçta yalnız `status_code == 200` denip gövdeye bakılmamasıdır
    (9.20: "boş ama 200"). Bu yüzden gövde zorunluluğu yalnız 2xx
    testlerine uygulanır.
    """
    codes: set[int] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, int):
            if 200 <= child.value < 300:
                codes.add(child.value)
    return codes


def _is_assert_helper(name: str) -> bool:
    """`test`/`assert` öneki olmayan, `test_`'den de farklı bir yardımcı mı?

    Gövde kontrolü `_assert_xlsx(resp, expect_rows=1)` gibi bir yardımcıya
    devredilebilir; o zaman assert yardımcının İÇİNDEDİR ve çağıran
    testin gövdesinde görünmez (P0-8 sonrası Excel testleri gerçekten
    doğrulama yapar — yanlış işaretlenmemeleri için gereklidir).

    **Dar tutulur:** `client.get(...)`, `mongodb.foo.find(...)` gibi
    SÜRÜCÜ/istemci çağrıları yardımcı DEĞİLDİR. Ayırım: isim bir
    fixture/istemci niteliğiyle (`client`, `mongodb`, `self`, `ctx`,
    `resp`, `db`) başlamıyorsa ve alt çizgi ya da `assert`/`check`/
    `verify`/`expect` içeren bir **kelime** varsa yardımcı sayılır.
    """
    if name.startswith(("test", "assert")):
        return False
    lowered = name.lower()
    markers = (
        "_assert",
        "assert_",
        "check_",
        "_check",
        "verify_",
        "_verify",
        "expect_",
        "_expect",
        "validate_",
        "_validate",
    )
    return any(marker in lowered for marker in markers)


def _calls_assert_helper(node: ast.AST) -> bool:
    """Gövde, doğrulama yapan bir yardımcı çağırıyor mu?"""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            name = _dotted_name(child)
            if name and _is_assert_helper(name.rsplit(".", 1)[-1]):
                return True
    return False


def _verifies_body(node: ast.AST) -> bool:
    """Gövde içeriğine de bakıyor mu (dict/list/çerez/başlık erişimi)?"""
    for child in ast.walk(node):
        if isinstance(child, ast.Subscript) and isinstance(child.value, ast.Attribute):
            # body["key"] / resp.json()["key"]
            if child.value.attr in ("json", "headers", "data", "cookies"):
                return True
        if isinstance(child, ast.Attribute) and child.attr in (
            "get_json",
            "get_data",
            "iter_rows",
            "load_workbook",
        ):
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Proje kökü (varsayılan: .)")
    parser.add_argument("--baseline", help="JSON baseline dosyası (yazılır)")
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Eşikler aşılırsa sıfırdan farklı kodla çık",
    )
    parser.add_argument("--max-no-assert", type=int, default=0)
    parser.add_argument("--max-status-only", type=int, default=10**9)
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    report = analyse(root)

    print("== Test kalitesi denetimi (P0-15) ==")
    print(f"toplam test fonksiyonu : {report['total']}")
    print(f"doğrulama içermeyen    : {len(report['no_assert'])}")
    print(f"yalnız HTTP kodu       : {len(report['status_only'])}")
    if report["no_assert"]:
        print("\n-- doğrulama içermeyen testler --")
        for item in report["no_assert"][:50]:
            print(f"  {item}")
        if len(report["no_assert"]) > 50:
            print(f"  … +{len(report['no_assert']) - 50} tane daha")

    if args.baseline:
        Path(args.baseline).write_text(
            json.dumps(
                {
                    "total": report["total"],
                    "no_assert": len(report["no_assert"]),
                    "status_only": len(report["status_only"]),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"\nbaseline yazıldı: {args.baseline}")

    if args.fail_on_regression:
        if len(report["no_assert"]) > args.max_no_assert:
            print(
                f"::error::doğrulama içermeyen test sayısı eşiği aştı: "
                f"{len(report['no_assert'])} > {args.max_no_assert}",
                file=sys.stderr,
            )
            return 1
        if len(report["status_only"]) > args.max_status_only:
            print(
                f"::error::yalnız HTTP kodu kontrol eden test sayısı eşiği aştı: "
                f"{len(report['status_only'])} > {args.max_status_only}",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
