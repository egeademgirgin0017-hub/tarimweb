"""Sürüm-filtreli OSV bağımlılık denetimi (pip-audit karşılığı yerel kapı).

``requirements-dev.lock`` içindeki ``paket==sürüm`` kayıtlarını okur, osv.dev
``/v1/querybatch`` uç noktasına **ekosistem + sürüm** ile sorgu atar, aday
vulnerability kimliklerini ``/v1/vulns/{id}`` detayında ikinci kez sürüm
aralığına göre filtreler ve kalıcı JSON rapor yazar.

Neden iki aşamalı: querybatch aday döndürür; sürüm aralığı kontrolü
(``affected[].versions`` / ``ranges`` introduced-fixed) ``lock`` sürümü gerçekten
etkileniyor mu onu ayırır. pip-audit Windows'ta lock platformu nedeniyle
kurulamadığı için bu kapı yerelde bu scriptle koşar (GUNLUK 9.94+ P1).

Kullanım:
    python scripts/osv_audit.py                     # varsayılan lock + rapor
    python scripts/osv_audit.py --lock PATH --out PATH
    python scripts/osv_audit.py --fail-on advisories # kalan advisory varsa 1

Çıkış: stdout özet + JSON rapor (kalıcı kanıt; GUNLUK/sirket_veri'ye sayıyla
yazılır). Rapor varken ``--fail-on`` varsayılanı ``none``: kapı "kayıt" modunda
çalışır, CI'a ``--fail-on advisories`` ile sertleştirilir.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from datetime import timezone
from pathlib import Path
from typing import Any

OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
ECOSYSTEM = "PyPI"
CHUNK = 100
HTTP_TIMEOUT = 30
RETRIES = 3


def parse_lock(lock_path: Path) -> list[tuple[str, str]]:
    """``name==version`` satırlarını (name, version) çiftleri olarak döndürür."""
    entries: list[tuple[str, str]] = []
    for raw in lock_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().rstrip(" \\")
        if not line or line.startswith(("#", "-")):
            continue
        if "==" not in line:
            continue
        name, _, version = line.partition("==")
        version = version.split(" \\")[0].strip()
        if name and version and " " not in name:
            entries.append((name, version))
    return entries


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "tarimplatform-osv-audit",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
            time.sleep(attempt * 2)
    raise RuntimeError(f"OSV isteği başarısız ({url}): {last_err}")


def _get_json(url: str) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        req = urllib.request.Request(
            url, headers={"User-Agent": "tarimplatform-osv-audit"}
        )
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            last_err = err
            time.sleep(attempt * 2)
    raise RuntimeError(f"OSV isteği başarısız ({url}): {last_err}")


def _version_in_range(version: str, affected: dict[str, Any]) -> bool:
    """OSV affected kaydında sürümün gerçekten etkilenip etkilenmediği."""
    versions = affected.get("versions") or []
    if version in versions:
        return True
    for rng in affected.get("ranges") or []:
        if rng.get("type") not in ("ECOSYSTEM", "SEMVER"):
            continue
        introduced = rng.get("introduced")
        fixed = rng.get("fixed")
        last = rng.get("last_affected")

        def _key(v: str) -> tuple[int, ...]:
            parts: list[int] = []
            for piece in v.split("."):
                digits = ""
                for ch in piece:
                    if ch.isdigit():
                        digits += ch
                    else:
                        break
                parts.append(int(digits) if digits else 0)
            return tuple(parts)

        cur = _key(version)
        ok_low = introduced in (None, "0") or cur >= _key(str(introduced))
        ok_high = True
        if fixed is not None:
            ok_high = cur < _key(str(fixed))
        elif last is not None:
            ok_high = cur <= _key(str(last))
        if ok_low and ok_high:
            return True
    return False


def run_audit(
    entries: list[tuple[str, str]], verbose: bool = False
) -> list[dict[str, Any]]:
    """Tüm paketleri tarayıp sürüm filtresinden geçen advisory listesini döndürür."""
    candidates: dict[str, set[str]] = {}
    for start in range(0, len(entries), CHUNK):
        chunk = entries[start : start + CHUNK]
        queries = [
            {
                "package": {"name": name, "ecosystem": ECOSYSTEM},
                "version": version,
            }
            for name, version in chunk
        ]
        result = _post_json(OSV_BATCH, {"queries": queries})
        for (name, version), res in zip(chunk, result.get("results", [])):
            for item in res or []:
                vid = item.get("id")
                if vid:
                    candidates.setdefault(vid, set()).add(name)
        if verbose:
            print(
                f"  ... {min(start + CHUNK, len(entries))}/{len(entries)} paket",
                flush=True,
            )

    findings: list[dict[str, Any]] = []
    for vid in sorted(candidates):
        try:
            vuln = _get_json(OSV_VULN + vid)
        except RuntimeError as err:
            findings.append(
                {"id": vid, "package": sorted(candidates[vid]), "error": str(err)}
            )
            continue
        for affected in vuln.get("affected") or []:
            pkg = affected.get("package") or {}
            if pkg.get("ecosystem") != ECOSYSTEM:
                continue
            pname = pkg.get("name", "")
            for name, version in entries:
                if name.lower() != pname.lower() or name not in candidates[vid]:
                    continue
                if not _version_in_range(version, affected):
                    continue
                severities = {
                    s.get("type"): s.get("score")
                    for s in vuln.get("severity") or []
                    if isinstance(s, dict)
                }
                findings.append(
                    {
                        "id": vid,
                        "package": name,
                        "installed": version,
                        "summary": vuln.get("summary", vuln.get("details", ""))[:200],
                        "severity": severities or (vuln.get("severity") or ["?"])[0],
                        "affected_range": affected.get("ranges"),
                        "fixed": next(
                            (
                                r.get("fixed")
                                for r in affected.get("ranges") or []
                                if r.get("fixed")
                            ),
                            None,
                        ),
                    }
                )
                break
    # Aynı (id, package) tekrarlarını temizle
    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for f in findings:
        key = (f.get("id", "?"), f.get("package", "?"))
        dedup.setdefault(key, f)
    return list(dedup.values())


def main() -> int:
    parser = argparse.ArgumentParser(description="Sürüm-filtreli OSV denetimi")
    parser.add_argument(
        "--lock",
        default="requirements-dev.lock",
        help="Taranacak lock dosyası (varsayılan: requirements-dev.lock)",
    )
    parser.add_argument(
        "--out",
        default="osv_report.json",
        help="JSON rapor yolu (varsayılan: osv_report.json)",
    )
    parser.add_argument(
        "--fail-on",
        choices=("none", "advisories"),
        default="none",
        help="advisories: kalan advisory varsa çıkış kodu 1",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    lock_path = Path(args.lock)
    if not lock_path.is_file():
        print(f"HATA: lock bulunamadı: {lock_path}", file=sys.stderr)
        return 2
    entries = parse_lock(lock_path)
    print(f"OSV denetimi: {len(entries)} paket (lock: {lock_path.name})")

    started = time.time()
    findings = run_audit(entries, verbose=args.verbose)
    elapsed = round(time.time() - started, 1)

    report = {
        "tool": "scripts/osv_audit.py",
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lock": str(lock_path),
        "ecosystem": ECOSYSTEM,
        "packages_checked": len(entries),
        "advisories": sorted(
            findings, key=lambda f: (f.get("package", ""), f.get("id", ""))
        ),
        "advisory_count": len(findings),
        "elapsed_seconds": elapsed,
    }
    Path(args.out).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"Rapor: {args.out} · süre {elapsed} sn · advisory: {len(findings)}")
    for f in sorted(findings, key=lambda x: (x.get("package", ""), x.get("id", ""))):
        print(
            f"  - {f.get('package', '?')}"
            f"{f.get('installed', '') and '==' + f['installed']} → {f['id']}"
            f"{f.get('fixed') and ' (fix: ' + f['fixed'] + ')'}"
        )
    if not findings:
        print("Temiz: sürüm-filtreli taramada açık advisory yok.")

    if args.fail_on == "advisories" and findings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
