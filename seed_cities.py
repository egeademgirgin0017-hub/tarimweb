"""
Kalıcı şehir/ilçe veri toplama script’i.
data/sehirler/<il>/<ilce>.txt dosyalarından koordinatları okur ve MongoDB’ye yükler.
"""

import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.database import db


BASE = Path(__file__).parent / "data" / "sehirler"
IL_RE = re.compile(r"^([0-9.]+)\s+enlem\s+([0-9.]+)\s+boylam", re.IGNORECASE)

IL_MERKEZLERI = {
    "adana": (37.0016, 35.3213),
    "adiyaman": (37.7635, 38.2766),
    "afyonkarahisar": (38.6245, 30.5365),
    "agri": (39.6484, 43.0134),
    "amasya": (40.6500, 35.9167),
    "ankara": (39.9334, 32.8597),
    "antalya": (36.8969, 31.1657),
    "ardahan": (39.6484, 43.0134),
    "artvin": (41.1846, 41.7648),
    "aydin": (37.8560, 27.8418),
    "balikesir": (39.6480, 27.8826),
    "bartin": (41.6318, 32.3434),
    "batman": (37.8768, 41.1337),
    "bayburt": (40.2572, 40.2254),
    "bilecik": (40.1484, 29.9828),
    "bingol": (38.8854, 40.4966),
    "bitlis": (38.4021, 42.1085),
    "bolu": (40.7325, 31.6084),
    "burdur": (37.7183, 30.2823),
    "bursa": (40.1826, 29.0676),
    "canakkale": (40.1575, 26.4118),
    "cankiri": (40.6009, 33.6175),
    "corum": (40.7980, 34.6300),
    "denizli": (37.8098, 29.0728),
    "diyarbakir": (37.9144, 40.2296),
    "duzce": (40.8438, 31.1565),
    "edirne": (41.6759, 26.5587),
    "elazig": (38.6818, 39.2267),
    "erzincan": (39.7469, 39.4910),
    "erzurum": (39.9201, 41.2656),
    "eskisehir": (39.7767, 30.5206),
    "gaziantep": (37.0662, 37.3773),
    "giresun": (41.0317, 38.3391),
    "gumushane": (40.4560, 39.4488),
    "hakkari": (37.5719, 43.7408),
    "hatay": (36.4018, 36.2232),
    "igdir": (39.9218, 44.0468),
    "isparta": (37.7643, 30.5535),
    "izmir": (38.4193, 27.1214),
    "kirklareli": (41.4624, 27.0188),
    "kirsehir": (39.1458, 34.1639),
    "kocaeli": (40.7654, 29.9408),
    "konya": (37.8746, 32.4932),
    "kutahya": (39.4167, 29.9833),
    "malatya": (38.2740, 38.5195),
    "manisa": (38.6191, 27.4289),
    "kahramanmaras": (37.5735, 36.9275),
    "mardin": (37.3129, 40.7351),
    "mugla": (37.2221, 28.6257),
    "mus": (38.9462, 41.7408),
    "nevsehir": (38.6245, 34.7239),
    "nigde": (37.9667, 34.6833),
    "ordu": (40.9839, 37.8764),
    "osmaniye": (37.2136, 36.2814),
    "riza": (41.0456, 38.9328),
    "sakarya": (40.7731, 30.3948),
    "samsun": (41.2867, 36.3300),
    "sanliurfa": (37.1674, 38.7955),
    "siirt": (37.9333, 41.9500),
    "sinop": (42.0268, 35.1511),
    "sivas": (39.7767, 37.0244),
    "sirnak": (37.5219, 42.4611),
    "tekirdag": (40.9781, 27.0871),
    "tokat": (40.6474, 36.5544),
    "trabzon": (41.0053, 39.7225),
    "tunceli": (39.1079, 39.4910),
    "usak": (38.6823, 29.4058),
    "van": (38.5012, 43.3730),
    "yalova": (40.6500, 29.2667),
    "yozgat": (39.8267, 34.8075),
    "zonguldak": (41.4564, 31.7987),
    "aksaray": (38.4625, 34.0278),
    "karaman": (37.1759, 33.2287),
    "kirikkale": (39.8468, 33.5153),
    # Türkçe karakter içeren isimler — klasör isimlerine göre eşleştiriyoruz
    "istanbul": (41.0064, 28.9784),
    "karabuk": (41.4169, 32.5322),
    "kars": (40.6106, 43.1006),
    "kastamonu": (41.3781, 33.7752),
    "kayseri": (38.7294, 35.4897),
    "kilis": (36.7184, 37.1212),
    "mersin": (36.8121, 34.6415),
    "rize": (41.0456, 38.9328),
}


def parse_txt(text):
    """Txt içerisindeki enlem/boy lam satırını alır."""
    for line in text.splitlines():
        m = IL_RE.match(line.strip())
        if m:
            return round(float(m.group(1)), 6), round(float(m.group(2)), 6)
    return None


def main():
    if not BASE.exists():
        print("data/sehirler klasörü yok!")
        return

    db.sehirl.delete_many({})
    sehir_count = ilce_count = 0

    for il_dir in BASE.iterdir():
        if not il_dir.is_dir():
            continue
        il_name = il_dir.name.lower()
        lat, lng = IL_MERKEZLERI.get(il_name, (None, None))

        merkez_txt = il_dir / "merkez.txt"
        coords = (
            parse_txt(merkez_txt.read_text(encoding="utf-8"))
            if merkez_txt.exists()
            else None
        )
        if not coords and lat is not None:
            coords = (lat, lng)
        if coords:
            db.sehirl.insert_one(
                {
                    "type": "il",
                    "name": il_name.title(),
                    "city": il_name.title(),
                    "latitude": coords[0],
                    "longitude": coords[1],
                }
            )
            sehir_count += 1
        else:
            print(f"UYARI: {il_name} il koordinatı yok")

        for f in il_dir.iterdir():
            if f.is_file() and f.suffix == ".txt" and f.stem.lower() != "merkez":
                ilce_name = f.stem.lower().replace(" merkez", "").replace("_", " ")
                coords = parse_txt(f.read_text(encoding="utf-8"))
                if not coords and lat is not None:
                    coords = (lat, lng)
                if coords:
                    db.sehirl.insert_one(
                        {
                            "type": "ilce",
                            "name": ilce_name.title(),
                            "city": il_name.title(),
                            "district": ilce_name.title(),
                            "latitude": coords[0],
                            "longitude": coords[1],
                        }
                    )
                    ilce_count += 1

    print(f"Toplam il: {sehir_count}, toplam ilçe: {ilce_count}")
    print(f"DB toplam: {db.sehirl.count_documents({})}")


if __name__ == "__main__":
    main()
