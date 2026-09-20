"""Gecici SALT-OKUNUR kontrol: pytest altinda app HANGI DB'ye baglaniyor?

tests/conftest.py'yi pytest'in yaptigi gibi import eder, app'i olusturur ve
db_instance.db.name'i yazdirir. HICBIR drop/silme islemi YAPMAZ.
"""

import tests.conftest  # noqa: F401  (conftest env kurulumu yapiyor mu?)
from app import create_app  # noqa: E402
from app.database import db_instance  # noqa: E402

app = create_app()
app.config.update(TESTING=True)

print()
print("app.config MONGO_DB_NAME :", app.config.get("MONGO_DB_NAME"))
print("db_instance.db.name      :", db_instance.db.name)
print()
if db_instance.db.name == "tarim_web":
    print(
        ">>> TEHLIKE: Testler CANLI DB'ye bagli! drop_database cagrilirsa veri kaybi olur."
    )
else:
    print(">>> GUVENLI: Testler ayri test DB'sine bagli.")
