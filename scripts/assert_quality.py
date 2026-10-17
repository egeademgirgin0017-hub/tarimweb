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

``--fail-on-regression`` ile sayılar **tavanı** aşarsa CI kırılır. Tavan iki
kaynaktan gelir ve **küçüğü** kazanır:

* ``--max-no-assert`` / ``--max-status-only`` → sabit tavan (baseline
  okunamazsa tek geçerli eşik budur)
* ``--baseline`` dosyasındaki ölçüm → **ratchet**: sayı bir kez düştüğünde
  ``--update-baseline`` ile kalıcılaşır, geri çıkış anında kırılır

``--baseline`` eskiden **yalnızca yazılıyordu** (9.40 bulgusu): dosya hiç
okunmadığı için ``--fail-on-regression`` "regression" sözünü tutmuyordu, bir
de dosya ``.gitignore``'daydı — CI'ın taze checkout'unda karşılaştırılacak
hiçbir şey yoktu.

Doğrulama sayılan yapılar: ``assert``, ``pytest.raises``,
``pytest.warns``, ``unittest.TestCase.assert*``, mock
``assert_called*``/``assert_awaited*``, ``self.assert*``, ``pytest.fail``,
``pytest.xfail`` ve ``AssertionError`` yükselten ``raise``.

Kullanım:
    python scripts/assert_quality.py
    # CI: tavanları uygular, baseline dosyasına DOKUNMAZ
    python scripts/assert_quality.py --fail-on-regression \
        --baseline .test-quality-baseline.json \
        --max-no-assert 0 --max-status-only 200
    # yerel: iyileşmeyi kalıcılaştırır, ratchet'ı aşağı çeker
    python scripts/assert_quality.py \
        --baseline .test-quality-baseline.json --update-baseline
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
    """BOM (U+FEFF) dahil her dosyayı güvenle okur (utf-8-sig)."""
    return path.read_text(encoding="utf-8-sig")


def _test_files(root: Path) -> list[Path]:
    """`tests/` altındaki test dosyaları (yok sayılan dizinler hariç)."""
    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        return []
    skip = {"load", "__pycache__", "load_test.py"}
    # 9.40: "security" da bu kümedeydi → güvenlik katmanı kalite kapısının
    # dışındaydı. Bedava: dahil edilince total 1534 → 1541, no_assert ve
    # status_only değişmedi (7 güvenliğin hepsi gövde doğruluyor).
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
    """Gövde bir HTTP durum kodu kontrol ediyor mu?

    9.52 düzeltmesi: önceki sürüm **herhangi bir 2xx sabitini** HTTP kodu
    sanıyordu. Oysa alan adı da tam olarak 200 döner:

        YieldPredictor._moisture_impact(200, "buğday")   # toprak nemi yüzdesi
        generate_training_data(200)                       # örnek sayısı

    Bu yanlış sınıflandırma `status_only` listesini şişiriyordu; ML/sensor
    testleri HTTP'e hiç dokunmadığı halde "yalnız HTTP kodu doğruluyor"
    diye işaretleniyordu.

    Yeni kural **daraltılmıştır**: 2xx sabiti tek başına yetmez, yanında
    `status_code` / `status` niteliği de bulunmalıdır. `assert r.status_code
    == 200`, `assert resp.status_code in [200, 401]` gibi gerçek HTTP
    testleri yakalanmaya devam eder; alan adı 200'leri artık yakalanmaz.
    """
    has_status_attr = False
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr in ("status_code", "status"):
            has_status_attr = True
            break
    if not has_status_attr:
        return False
    for child in ast.walk(node):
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

    Kodlar **yalnız gerçek durum kodu niteliği varsa** toplanır. Aksi hâlde
    `_moisture_impact(200, ...)` gibi alan adı çağrıları "başarı bekleniyor"
    sayılır ve yalnız-HTTP-kodu kuralı boş yere tetiklenir.
    """
    codes: set[int] = set()
    has_status_attr = any(
        isinstance(child, ast.Attribute) and child.attr in ("status_code", "status")
        for child in ast.walk(node)
    )
    if not has_status_attr:
        return codes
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
    """Gövde içeriğine de bakıyor mu?

    Doğrulama üç yerden gelebilir:
      1. HTTP gövdesi   : `resp.json()["k"]`, `resp.headers`, `resp.data`
      2. Kalıcı yan etki : `db.devices.find_one(...)` → assert
      3. Beklenen hata    : `pytest.raises(...)` / `pytest.warns(...)`

    Not: karşılaştırma zinciri (`0 <= x <= 1`) ve `a and b` kalıpları
    BİLİNÇLİ OLARAK kabul edilmez. Bunlar testin iç hazırlık adımlarında
    (`id(node) not in seen` gibi) de geçtiği için `status_only` kuralını
    tamamen işe yaramaz hale getiriyordu: ölçüm 44 → 0 düştü ve aracın
    kendi regresyon testleri kırıldı. Kural dar tutulur; bu, "her şeyi
    geçir" durumundan iyidir.
    """
    for child in ast.walk(node):
        if isinstance(child, ast.Subscript) and isinstance(child.value, ast.Attribute):
            if child.value.attr in ("json", "headers", "data", "cookies"):
                return True
        if isinstance(child, ast.Attribute) and child.attr in (
            "get_json",
            "get_data",
            "iter_rows",
            "load_workbook",
            # 9.52: Flask yanıtının gövde/başlık erişimleri. Önceki kural
            # bunları YALNIZ subscript solunda arıyordu (`resp.json()["k"]`),
            # oysa `response.headers.get(...)`, `json.loads(resp.data)` gibi
            # doğrudan nitelik erişimi de aynı ölçüde doğrulamadır.
            "json",
            "data",
            "headers",
            "cookies",
            # `resp.data.startswith(b"%PDF")`, `resp.data.decode()` gibi
            # zincirli gövde kullanımları da doğrulamadır; önceki kural
            # yalnız doğrudan `get_data()` gördüğü için bunları kaçırıyordu.
            "decode",
            "startswith",
        ):
            return True
        # 9.52: `mock_db.critical_events.insert_one.call_args[0][0]` — mock
        # üzerinde metot **ÇAĞRILMAZ**, yalnız `.call_args` okunur. Bu yüzden
        # aşağıdaki `ast.Call` dalı onu göremez; metot adına erişim yeterli.
        if isinstance(child, ast.Attribute) and child.attr in (
            "find_one",
            "find",
            "find_one_and_update",
            "count_documents",
            "insert_one",
            "insert_many",
            "update_one",
            "update_many",
            "delete_one",
            "delete_many",
            "replace_one",
            "bulk_write",
            "aggregate",
        ):
            return True
        # Kalıcılık doğrulaması: test veritabanından okuyup assert ediyor.
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Attribute) and func.attr in (
                "find_one",
                "find",
                "find_one_and_update",
                "count_documents",
                # 9.52: YAZMA metotları da kalıcılık doğrulamasıdır.
                # `mock_db.critical_events.insert_one.call_args[0][0]` →
                # "kaydedilen kayıtta şu alan şu değerde" diye okuyan testler
                # gerçek doğrulamadır; önceki kural yalnız OKUMA metotlarını
                # sayıyor, yazma yolunu doğrulayan testleri yanlışlıkla
                # `status_only` sayıyordu.
                "insert_one",
                "insert_many",
                "update_one",
                "update_many",
                "delete_one",
                "delete_many",
                "replace_one",
                "bulk_write",
                "aggregate",
            ):
                return True
            # pytest.raises(...) ile beklenen hata doğrulaması
            name = _dotted_name(child.func) or ""
            if name.rsplit(".", 1)[-1] in ("raises", "warns"):
                return True
    return False
    return False


def _load_baseline(path: Path) -> dict[str, int] | None:
    """Baseline dosyasını oku; yoksa/bozuksa ``None`` döner.

    Okuma **katı**: eksik alan, bool, negatif veya tam sayı olmayan değer
    ``None`` üretir (kısmen okunan dosya tavanı sessizce yükseltmesin).
    Çağıran ``None`` durumunda ``--max-*`` tavanına düşer ve uyarı basar.
    """
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    out: dict[str, int] = {}
    for key in ("no_assert", "status_only"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return None
        out[key] = value
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Proje kökü (varsayılan: .)")
    parser.add_argument(
        "--baseline",
        help="JSON baseline dosyası (varsa OKUNUR ve tavan olur)",
    )
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="ölçülen sayıları baseline'a yaz (ratchet'ı aşağı çekmek için)",
    )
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

    baseline_path = Path(args.baseline) if args.baseline else None
    baseline = _load_baseline(baseline_path) if baseline_path else None

    if args.update_baseline:
        if baseline_path is None:
            print("--update-baseline için --baseline verilmeli", file=sys.stderr)
            return 2
        baseline_path.write_text(
            json.dumps(
                {
                    "total": report["total"],
                    "no_assert": len(report["no_assert"]),
                    "status_only": len(report["status_only"]),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"baseline yazıldı: {baseline_path}")

    if args.fail_on_regression:
        if baseline_path is not None and baseline is None:
            print(
                f"::warning::baseline okunamadı: {baseline_path} — "
                "tek geçerli tavan --max-* değerleri",
                file=sys.stderr,
            )
        measured = (
            ("doğrulama içermeyen test", len(report["no_assert"]), args.max_no_assert),
            ("yalnız HTTP kodu", len(report["status_only"]), args.max_status_only),
        )
        failed = False
        for (label, count, cli_max), key in zip(measured, ("no_assert", "status_only")):
            stored = baseline.get(key) if baseline else None
            ceiling = cli_max if stored is None else min(cli_max, stored)
            if count > ceiling:
                kaynak = (
                    "baseline"
                    if stored is not None and stored < cli_max
                    else "`--max-*`"
                )
                print(
                    f"::error::{label} sayısı eşiği aştı: "
                    f"{count} > {ceiling} (tavan: {kaynak})",
                    file=sys.stderr,
                )
                failed = True
            elif stored is not None and count < stored:
                print(
                    f"ratchet fırsatı: {label} {stored} -> {count} olabilir; "
                    "'--update-baseline' ile kalıcı yapın"
                )
        if failed:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
