"""Örnek veri tohumlama (idempotent, veri SİLMEZ).

Ne yapar:
    Kullanıcı, tarla ve cihaz örneklerini **upsert** ile yazar. Aynı komut
    kaç kez çalıştırılırsa çalıştırılsın veri birebir aynı kalır.

Eski davranış (kaldırıldı):
    - Tüm koleksiyonları ``delete_many({})`` ile boşaltıyordu → üretimdeki
      veriyi silen bir mayındı.
    - ``MONGO_DB_NAME`` için ``os.getenv`` varsayılanı kullanıyordu; env
      değişkeni unutulduğunda canlı veritabanına bağlanıp silme yapabiliyordu.
    - Ürettiği kayıtlar üretim şemasıyla uyumsuzdu: kullanıcılar
      ``password`` yerine ``password_hash`` yazdığı ve ``email_verified``
      atamadığı için giriş yapamıyordu; cihazlar ``device_token_hash``
      ve ``authorized`` taşımadığı için heartbeat gönderemiyordu.

Kullanım:
    python scripts/seed_sample_data.py                 # varsayılan örnek veri
    python scripts/seed_sample_data.py --db test       # başka veritabanı
    python scripts/seed_sample_data.py --dry-run       # yazmadan raporla

Güvenlik:
    Hedef veritabanı adı ``tarim_platform`` (üretim) ise ve ``--force``
    verilmemişse script hiçbir şey yazmadan çıkar. Böylece yanlışlıkla
    üretim verisine dokunulamaz.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC
from datetime import datetime
from pathlib import Path

# Proje kökünü sys.path'e ekle (doğrudan `python scripts/...` ile çalıştırıldığında
# `app` paketi bulunabilsin diye).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from werkzeug.security import generate_password_hash  # noqa: E402

from app.core.config import Config  # noqa: E402
from app.core.security import hash_device_token  # noqa: E402

# Üretim veritabanı adı — bu ada yazmak için açık --force gerekir.
#
# DİKKAT: Bu, uygulamanın gerçekten bağlandığı veritabanıdır
# (`Config.MONGO_DB_NAME`, varsayılan "tarim_web"). Sabit bir metin
# kullanmak yanlış olurdu: koruma "tarim_platform"u korurken gerçek
# üretim veritabanına parametresiz çalıştırmayla yazmaya izin verirdi.
PROD_DB_NAME = Config.MONGO_DB_NAME

# Örnek kayıtların tanımı. Alan adları app/ altındaki üretim şemasıyla
# birebir aynıdır (users/routes.py, farms/routes.py, devices/service.py).
SAMPLE_USERS = [
    {
        "email": "admin@ciftci.com",
        "password": "Admin123!",
        "name": "Sistem Yöneticisi",
        "role": "admin",
    },
    {
        "email": "ciftci@ciftci.com",
        "password": "Ciftci123!",
        "name": "Ahmet Çiftçi",
        "role": "user",
    },
]

SAMPLE_FARMS = [
    {
        "email": "ciftci@ciftci.com",  # sahibi olan kullanıcının e-postası
        "name": "Konya Şeker Pancarı Tarlası",
        "city": "Konya",
        "latitude": 37.8746,
        "longitude": 32.4932,
        "area_hectares": 12.5,
    },
    {
        "email": "ciftci@ciftci.com",
        "name": "Ankara Buğday Tarlası",
        "city": "Ankara",
        "latitude": 39.9334,
        "longitude": 32.8597,
        "area_hectares": 8.0,
    },
]

SAMPLE_DEVICES = [
    {
        "email": "ciftci@ciftci.com",
        "device_id": "ESP32-SENSOR-0001",
        "device_name": "Toprak Nem Sensörü #1",
        "device_type": "esp32",
        "device_token": "seed-device-token-0001",
        "authorized": True,
    },
    {
        "email": "ciftci@ciftci.com",
        "device_id": "ESP32-SENSOR-0002",
        "device_name": "Hava Durumu Sensörü #2",
        "device_type": "esp32",
        "device_token": "seed-device-token-0002",
        "authorized": True,
    },
]


def _now():
    """Mongo'nun istediği timezone-aware UTC zaman damgası."""
    return datetime.now(UTC)


def get_client(db_name):
    """Verilen veritabanına bağlanan MongoClient döndürür.

    ``db_name`` verilmezse ``Config.MONGO_DB_NAME`` kullanılır; canlı DB'ye
    yanlışlıkla bağlanmamak için ad ayrıca doğrulanır (bkz. ``main``).
    """
    from pymongo import MongoClient

    return MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=5000)[db_name]


def seed_users(db):
    """Kullanıcıları upsert eder. Dönüş: e-posta -> ObjectId."""
    created = {}
    for spec in SAMPLE_USERS:
        result = db.users.update_one(
            {"email": spec["email"]},
            {
                "$set": {
                    "name": spec["name"],
                    "role": spec["role"],
                    # Üretim şeması: hash'lenmiş parola `password_hash`
                    # alanında saklanır (auth/service.py:109 `check_password_hash`
                    # buradan okur). Eski seed `password` yazıyordu → giriş imkânsız.
                    "password_hash": generate_password_hash(spec["password"]),
                    # login bu alanı zorunlu tutuyor; yoksa giriş reddedilir.
                    "email_verified": True,
                    "updated_at": _now(),
                },
                "$setOnInsert": {
                    "created_at": _now(),
                    "login_attempts": 0,
                },
            },
            upsert=True,
        )
        # `upserted_id` yalnızca İLK çalıştırmada doludur; ikinci koşuda None döner
        # ve str(None) -> "None" olarak farms.user_id'ye yazılırdı (sessiz veri
        # bozulması). Bu yüzden gerçek _id veritabanından yeniden okunur.
        if result.upserted_id is not None:
            created[spec["email"]] = result.upserted_id
        else:
            created[spec["email"]] = db.users.find_one(
                {"email": spec["email"]}, {"_id": 1}
            )["_id"]
    return created


def seed_farms(db, user_ids):
    """Tarlaları sahibine bağlı olarak upsert eder.

    ``farms.user_id`` üretimde **string**'dir (auth katmanı
    ``request.user_id = str(user["_id"])`` yazar); bu yüzden burada da
    ``str()`` ile yazılır.
    """
    farms = []
    for spec in SAMPLE_FARMS:
        owner = str(user_ids[spec["email"]])
        result = db.farms.update_one(
            {"name": spec["name"], "user_id": owner},
            {
                "$set": {
                    "city": spec["city"],
                    "latitude": spec["latitude"],
                    "longitude": spec["longitude"],
                    "area_hectares": spec["area_hectares"],
                    "updated_at": _now(),
                },
                "$setOnInsert": {
                    "user_id": owner,
                    "created_at": _now(),
                    "status": "active",
                },
            },
            upsert=True,
        )
        farms.append(result.upserted_id)
    return farms


def seed_devices(db, user_ids):
    """Cihazları upsert eder.

    ``device_token_hash`` ve ``authorized`` olmadan heartbeat isteği 403
    döner; ikisi de yazıldığı için örnek cihazlar gerçekten bağlanabilir.
    """
    devices = []
    for spec in SAMPLE_DEVICES:
        owner = str(user_ids[spec["email"]])
        result = db.devices.update_one(
            {"device_id": spec["device_id"]},
            {
                "$set": {
                    "device_name": spec["device_name"],
                    "device_type": spec["device_type"],
                    "user_id": owner,
                    "device_token_hash": hash_device_token(spec["device_token"]),
                    "authorized": spec["authorized"],
                    "status": "offline",
                    "updated_at": _now(),
                },
                "$setOnInsert": {
                    "device_id": spec["device_id"],
                    "created_at": _now(),
                },
            },
            upsert=True,
        )
        devices.append(result.upserted_id)
    return devices


def run_seed(db, dry_run=False):
    """Tüm tohumlama adımlarını çalıştırır; özet döndürür."""
    if dry_run:
        return {
            "database": db.name,
            "dry_run": True,
            "users": [u["email"] for u in SAMPLE_USERS],
            "farms": [f["name"] for f in SAMPLE_FARMS],
            "devices": [d["device_id"] for d in SAMPLE_DEVICES],
        }

    user_ids = seed_users(db)
    farms = seed_farms(db, user_ids)
    devices = seed_devices(db, user_ids)

    return {
        "database": db.name,
        "dry_run": False,
        "users": len(user_ids),
        "farms": len(farms),
        "devices": len(devices),
        "user_ids": user_ids,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Örnek veri tohumla (idempotent)")
    parser.add_argument(
        "--db",
        default=None,
        help=(
            "Hedef veritabanı adı. Verilmezse Config.MONGO_DB_NAME kullanılır; "
            "bu üretim veritabanıysa --force zorunludur."
        ),
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Yazmadan, sadece planı raporla"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=f"'{PROD_DB_NAME}' üretim veritabanına yazmayı onayla",
    )
    args = parser.parse_args(argv)

    db_name = args.db or Config.MONGO_DB_NAME
    if not db_name:
        print("HATA: veritabanı adı belirlenemedi (Config.MONGO_DB_NAME boş).")
        return 1

    # Güvenlik: üretim veritabanına yanlışlıkla dokunulmasını engelle.
    if db_name == PROD_DB_NAME and not args.force:
        print(
            f"HATA: '{PROD_DB_NAME}' üretim veritabanıdır; yazmak için "
            "--force gerekir. Bu koruma kaldırılırsa geri alınamaz."
        )
        return 1

    if args.dry_run:
        summary = {
            "database": db_name,
            "dry_run": True,
            "users": [u["email"] for u in SAMPLE_USERS],
            "farms": [f["name"] for f in SAMPLE_FARMS],
            "devices": [d["device_id"] for d in SAMPLE_DEVICES],
        }
        print("Tohumlama planı (dry-run):")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        return 0

    try:
        db = get_client(db_name)
    except Exception as exc:  # noqa: BLE001 — CLI sınırı, yığın izi gereksiz
        print(f"HATA: MongoDB'ye bağlanılamadı: {exc}")
        return 1

    try:
        summary = run_seed(db)
    except Exception as exc:  # noqa: BLE001 — CLI sınırı
        print(f"HATA: tohumlama başarısız: {type(exc).__name__}: {exc}")
        return 1

    print("Tohumlama tamamlandı (mevcut kayıtlar güncellendi, hiçbir şey silinmedi):")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    # Üretim DILEKTİ: eksik MONGO_URI'ye karşı erken ve anlaşılır hata.
    if not os.getenv("MONGO_URI") and not Config.MONGO_URI:
        print("HATA: MONGO_URI tanımlı değil (.env dosyasını kontrol et).")
        raise SystemExit(1)
    raise SystemExit(main())
