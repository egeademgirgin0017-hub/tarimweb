#!/usr/bin/env python
"""Frontend ↔ backend API sözleşmesi denetimi.

9.31-9.33: "import edilebiliyor" / "tanımlı" testleri, **kayıtlı olmadığı**
için 404 dönen uçları yeşil gösteriyordu. 9.34'te aynı hastalığın
**frontend → backend** yönü bulundu: arayüz bir uç çağırıyor, sunucu
tanımıyor (ya da tanıyor da 500 fırlatıyor).

Bu araç her frontend dosyasındaki `/api/...` çağrısını sunucunun
gerçek `url_map`'iyle eşleştirir. Eşleşmeyen her çağrı hata sayılır —
gerekçesi olmadıkça.

Kullanım:
    python scripts/assert_api_contract.py                 # özet
    python scripts/assert_api_contract.py --fail           # CI için (exit 1)
    python scripts/assert_api_contract.py --allow "/api/health"   # beyaz liste
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FRONTEND = ROOT / "frontend"

# Sadece uç **adı** olan yollar sayılır. Bunlar çağrı değil:
#   - JS değişkeni tabanı:  var API = "/api/push";
#   - önbellek deseni:     url.pathname.startsWith('/api/')
_BASLANGIC = re.compile(r"^/api/(?!$)[A-Za-z0-9_\-]+")
# Tırnak içinde geçen çağrı (fetch/axios/URL birleştirme sonucu olabilir)
_CAGRI = re.compile(r"""["'`]([^"'`\s]*?/api/[^"'`\s]*)["'`]""")
# Template **gövdesi** doğrulanamaz (yol parçası çalışma anında bilinir).
#   `${...}` yol DEĞİLSE atlanır: `` `/api/analytics/readings?hours=${hours}` ``
#   aslında sabit bir yoldur, query parametresi dinamiktir. Ölçüldü: 9.34'te
#   bu kontrol `${` işaretini string'in **tamamında** arıyordu; yol sabit,
#   yalnız query dinamik olduğu için 3 gerçek uç (`/api/weather/current`,
#   `/api/analytics/readings`, `/api/weather/irrigation-advice`) eleniyordu.
#   Yalnız **yol kısmında** kalan gövde atlanır.
_ATLAMA = re.compile(r"\$\{[^}]*\}")
# Yorumlar: kod değildir, ama `/api/...` içerebilir. Soyulmazsa araç
# **kendi belgeleme yorumunu** sahte çağrı sayar (9.34'te yaşandı:
# push-client.js'deki "KAYITLI yol `/api/push`" yorumu CI'yi kırdı).
_YORUM_BLOK = re.compile(r"/\*.*?\*/", re.DOTALL)
_YORUM_HTML = re.compile(r"<!--.*?-->", re.DOTALL)
# `//` satır yorumu — ama `https://` bozulmasın (öncesi `:` olan `//` yorum değil)
_YORUM_SATIR = re.compile(r"(?<!:)//[^\n]*")


def _boslukla(m: "re.Match") -> str:
    """Eşleşmeyi boşlukla değiştir ama **satır sonlarını koru**.

    Satır sonları korunmazsa çok satırlı bir yorum bloğu tek satıra
    çöker ve sonraki tüm satır numaraları kayar (9.34 tanısında yaşandı).
    """
    return re.sub(r"[^\n]", " ", m.group())


def _yorumsuz(metin: str) -> str:
    """Yorum gövdelerini boşlukla değiştirir (konumlar korunur)."""
    for desen in (_YORUM_BLOK, _YORUM_HTML, _YORUM_SATIR):
        metin = desen.sub(_boslukla, metin)
    return metin


# Tırnaktan hemen önce atama operatörü: `var API = "/api/push";`
# Karşılaştırma (`===`, `!==`, `<=`, `>=`) ve ok (`=>`) atama **değildir**.
def _atama_mi(metin: str, bas: int) -> bool:
    """Tırnaktan hemen önce atama mı var? (`= "..."`) — **çağrı değilse** True.

    "Çağrı değil" sayılan kalıplar, frontend'de **ölçülerek** doğrulandı:
      * ``var API = "/api/push";`` — saf **bileşen**; tek başına yol değil,
        ``API + "/vapid-public-key"`` ile birleşiyor (bkz. push-client.js).
      * ``if (x === "/api/farms")`` — karşılaştırma.

    **Elenmeyenler** (9.34'te elenen 11 gerçek çağrı):
      * ``let url = "/api/analytics/readings?hours=...";`` — atama gibi görünür
        ama birkaç satır sonra ``api(url)`` ile **çağrılıyor**; yol tamdır.
      * HTML özniteliği: ``data-url="/api/excel/all"`` — düğme tanımı.
      * Bileştirme: ``'/api/crops/advice?product=' + enc(p)`` — tırnağın solunda
        ``+`` ile devam eden ifade, atama değil.
    """
    i = bas - 1
    while i >= 0 and metin[i] in " \t":
        i -= 1
    if i < 0 or metin[i] != "=":
        return False
    if i - 1 >= 0 and metin[i - 1] in "=!<>":
        return False
    if i + 1 < len(metin) and metin[i + 1] == ">":
        return False
    sol = metin[:i].rstrip()
    # HTML özniteliği: `data-url="..."` -> atama değil
    son_ozellik = re.search(r"([A-Za-z][\w-]*)$", sol)
    if son_ozellik and son_ozellik.group(1).lower().startswith("data-"):
        return False
    # Bileştirme: sol taraf `+` ile bitiyorsa atama değil
    if sol.endswith("+"):
        return False
    atama = re.search(r"\b(?:var|let|const)\s+([A-Za-z_$][\w$]*)$", sol)
    if not atama:
        return False
    # Atama **gerçekten çağrılıyor mu**? (dosyanın geri kalanına bak)
    return not _kullanim_var(metin, atama.group(1))


def _kullanim_var(metin: str, ad: str) -> bool:
    """Değişken, atamasından sonra **bileşik yol** olarak kullanılıyor mu?

    İki ayrı kullanım var ve ikisi de "gerçek çağrı" sayılır:
      * doğrudan:   ``api(url)``          → ``url`` tek başına tam yoldur
      * bileşik:    ``API + "/subscribe"`` → parça tabandır, yol **eksik**

    Bileşik kullanımda parçanın kendisi uç **değildir** (`/api/push/subscribe`
    vardır, `/api/push` yoktur); tamamı zaten `API + "/..."` kalıbıyla
    yakalanır. Bu yüzden bileşik kullanımda atama elenir, doğrudan kullanımda
    sayılır.
    """
    dogrudan = re.compile(
        r"(?:fetch|api|axios\.(?:get|post|put|delete|patch))\s*\(\s*"
        + re.escape(ad)
        + r"\s*(?![+])"  # `API + "/x"` bileşiktir, doğrudan değil
        + r"\s*[,)]"
    )
    return bool(dogrudan.search(metin))


def _gercek_cagri(metin: str, ham: str, tirnak: int | None = None) -> bool:
    """Bu eşleşme gerçek bir uç çağrısı mı, yoksa taban/şablon mu?

    `tirnak`: eşleşen dizenin **açılış tırnağının** konumu. `_atama_mi`
    tırnaktan geriye bakıp atama operatörü arar; iç string konumunu
    verirsek tırnak `"` görülür ve atama hiç yakalanmaz (9.34 hatası).

    Elenenler:
      * **yol** kısmında template gövdesi -> `` `/api/farms/${id}` `` (``_ATLAMA``)
      * değişkene atanan taban    -> ``var API = "/api/push";``
      * karşılaştırma             -> ``if (x === "/api/farms")``

    **Elenmeyenler**:
      * query'si dinamik ama **yolu sabit** çağrılar
        (``/api/weather/current?lat=${lat}``) — yol doğrulanabilir.
      * çağrı argümanı olarak birleştirilen yollar
        (``api('/api/admin/users/' + uid)``). Bunlar gerçek uç öneki taşır ve
        sunucuda karşılığı olmalıdır; elenirlerse sözleşme denetimi kör kalır
        (bu tuzağa 9.34'te düşüldü: 11 gerçek çağrı filtrelenmişti).
    """
    yol = ham.split("?")[0]
    if _ATLAMA.search(yol):
        return False
    if tirnak is None:
        ic = metin.rfind(ham)
        if ic < 0:
            return True
        tirnak = ic - 1
    return not _atama_mi(metin, tirnak)


def _frontend_files() -> list[Path]:
    return [
        p
        for p in FRONTEND.rglob("*")
        if p.suffix in (".html", ".js")
        and "node_modules" not in p.parts
        and "dist" not in p.parts
        and not p.name.endswith(".min.js")
    ]


def _matches_rule(yol: str, kurallar) -> bool:
    """Frontend yolunu Flask kurallarıyla eşleştir (template değişken toleranslı)."""
    temiz = yol.split("?")[0]
    temiz = re.sub(r"\$\{[^}]+\}", "<X>", temiz)
    temiz = re.sub(r"\{[^}]+\}", "<X>", temiz)
    parcalar = temiz.strip("/").split("/")

    for kural in kurallar:
        kp = str(kural.rule).strip("/").split("/")
        if len(kp) != len(parcalar):
            continue
        if all(a.startswith(("<", ":")) or a == b for a, b in zip(kp, parcalar)):
            return True
    return False


def denetle(izinli: tuple[str, ...] = ()) -> dict:
    from app import create_app

    app = create_app()
    with app.test_request_context():
        kurallar = list(app.url_map.iter_rules())

    cagrilar: dict[str, set[str]] = {}
    for p in _frontend_files():
        try:
            metin = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        goreli = p.relative_to(ROOT).as_posix()
        kod = _yorumsuz(metin)
        for m in _CAGRI.finditer(kod):
            ham = m.group(1)
            # m.start(1)-1 = dizenin açılış tırnağı
            if not _gercek_cagri(kod, ham, m.start(1) - 1):
                continue
            temiz = ham.split("?")[0]
            # Dize birleştirme tabanı: `"/api/x/" + id` → `/api/x/<X>`.
            # Çalışma anında bir segment eklenir; gerçek kuralla eşleştir.
            if temiz.endswith("/") and kod[m.end(1) + 1 :].lstrip().startswith("+"):
                temiz = temiz + "<X>"
            # Uç adı olmayanlar: "/api/" (desen), "/api" (taban)
            if not _BASLANGIC.match(temiz):
                continue
            if any(temiz.startswith(a) for a in izinli):
                continue
            cagrilar.setdefault(temiz, set()).add(goreli)

    eslesmeyen = {
        yol: sorted(dosyalar)
        for yol, dosyalar in cagrilar.items()
        if not _matches_rule(yol, kurallar)
    }
    return {
        "kural": len(kurallar),
        "cagri": len(cagrilar),
        "eslesmeyen": eslesmeyen,
    }


def main() -> int:
    # Windows konsolu (cp1254) ASCII dışı karakter basamıyor; CI çıktısı
    # bozulmasın diye yazdırma akışını sabitliyoruz.
    try:
        out = sys.stdout  # type: ignore[attr-defined]
        out.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except (AttributeError, OSError):  # pragma: no cover
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--fail", action="store_true", help="CI için exit 1")
    ap.add_argument(
        "--allow",
        action="append",
        default=[],
        help="bu önek altındaki çağrıları yoksay (tekrar edilebilir)",
    )
    args = ap.parse_args()

    sonuc = denetle(tuple(args.allow))
    eslesmeyen = sonuc["eslesmeyen"]

    print("== Frontend ↔ backend API sözleşmesi (9.34) ==")
    print(f"backend kural   : {sonuc['kural']}")
    print(f"frontend çağrı  : {sonuc['cagri']}")
    print(f"eşleşmeyen      : {len(eslesmeyen)}")
    for yol, dosyalar in sorted(eslesmeyen.items()):
        print(f"  ::error file={','.join(dosyalar)}::{yol} sunucuda yok")

    if eslesmeyen and args.fail:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
