"""Gecici SALT-OKUNUR kontrol: Canli DB'de veri var mi? Test DB'leri durumu ne?

Bu script HICBIR sey silmez; yalnizca koleksiyon isimleri ve dokuman sayilarini yazar.
"""

from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/", serverSelectionTimeoutMS=3000)

print("== Mevcut veritabanlari ==")
for name in sorted(client.list_database_names()):
    print("  -", name)

for dbname in ("tarim_web", "tarim_web_test", "tarim_test"):
    db = client[dbname]
    cols = sorted(db.list_collection_names())
    print()
    print(f"== {dbname} == ({len(cols)} koleksiyon)")
    for c in cols[:25]:
        try:
            print(f"   {c:28s} {db[c].estimated_document_count():>8d} dokuman")
        except Exception as exc:  # noqa: BLE001
            print(f"   {c:28s} HATA: {exc}")
    if len(cols) > 25:
        print(f"   ... +{len(cols) - 25} koleksiyon daha")

client.close()
print()
print("READ-ONLY TAMAM (hicbir sey degistirilmedi)")
