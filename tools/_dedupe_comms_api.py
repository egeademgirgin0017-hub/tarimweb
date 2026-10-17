# -*- coding: utf-8 -*-
"""Gecici: comms_api.py icinde tekrar eden uc blok setini temizler.

Dogrulama: her silinecek blok, ilk ortaya cikis (referans) ile satir satir
(eslestirilir; fark varsa hicbir sey yapmaz ve hata verir.
"""
import io
import sys

PATH = r"C:\Users\egead\PycharmProjects\tarimplatform\app\iot\comms_api.py"

NAMES = ["KUYRUK İSTATİSTİKLERİ", "İLETİŞİM YAPILANDIRMASI", "KUYRUK İÇERİĞİ"]

# Referans (ilk) bloklar — 1-based kapali araliklar
REF = [
    (155, 177),   # KUYRUK İSTATİSTİKLERİ
    (178, 265),   # İLETİŞİM YAPILANDIRMASI
    (266, 301),   # KUYRUK İÇERİĞİ
]

# Silinecek tekrar setleri — 1-based kapali araliklar
DUP_SETS = [
    [(366, 388), (389, 476), (477, 512)],
    [(569, 591), (592, 679), (680, 715)],
    [(848, 870), (871, 958), (959, 994)],
    [(1055, 1077), (1078, 1165), (1166, 1201)],
]


def normalize(lines):
    """Bos satirlari bastan/sondan at, her satiri strip et."""
    out = [l.strip() for l in lines]
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return out


def main():
    with io.open(PATH, encoding="utf-8") as f:
        lines = f.readlines()

    refs = [normalize(lines[a - 1:b]) for a, b in REF]
    print("Toplam satir:", len(lines))

    # Son set: 1237'den dosya sonuna kadar
    last_set = [(1237, 1259), (1260, 1347), (1348, len(lines))]
    all_sets = DUP_SETS + [last_set]

    # ── Dogrulama ──
    ok = True
    for s_idx, dup_set in enumerate(all_sets, start=1):
        for b_idx, (a, b) in enumerate(dup_set):
            chunk = normalize(lines[a - 1:b])
            if chunk != refs[b_idx]:
                ok = False
                print(
                    "MISMATCH set=%d blok=%s aralik=%d-%d"
                    % (s_idx, NAMES[b_idx], a, b)
                )
                # Ilk farki goster
                for i in range(max(len(chunk), len(refs[b_idx]))):
                    c = chunk[i] if i < len(chunk) else "<YOK>"
                    r = refs[b_idx][i] if i < len(refs[b_idx]) else "<YOK>"
                    if c != r:
                        print("  fark satir %d:" % (i + 1))
                        print("    ref:", repr(r))
                        print("    dup:", repr(c))
                        break
    if not ok:
        print("DOGRLAMA BASARISIZ — hicbir sey yapilmadi.")
        sys.exit(1)

    print("Dogrulama OK — %d blok seti silinecek." % len(all_sets))

    # ── Silme (sondan bass) ──
    ranges = sorted([r for s in all_sets for r in s], reverse=True)
    for a, b in ranges:
        del lines[a - 1:b]

    # Ard arda 3+ bos satir varsa 2'ye indir
    cleaned = []
    blanks = 0
    for l in lines:
        if l.strip() == "":
            blanks += 1
            if blanks > 2:
                continue
        else:
            blanks = 0
        cleaned.append(l)

    with io.open(PATH, "w", encoding="utf-8", newline="") as f:
        f.writelines(cleaned)
    print("Yazildi. Yeni satir sayisi:", len(cleaned))


if __name__ == "__main__":
    main()
