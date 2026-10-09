"""Admin paneli modulu.

Blueprint burada tanimlanir; endpointler domain bazli alt modullerde tutulur:
- helpers.py   : ortak yardimcilar (_require_admin, serializer'lar)
- users.py     : kullanici yonetimi
- dashboard.py : ozet panel + platform istatistikleri
- devices.py   : IoT cihaz yonetimi
- farms.py     : ciftlik/tarla yonetimi
- esp.py       : ESP32 simulator veri uretimi
- ota.py       : OTA firmware yonetimi
- audit.py     : audit log sorgulama
"""

from flask import Blueprint

from app.admin.helpers import _get_user_by_id  # noqa: F401
from app.admin.helpers import _require_admin  # noqa: F401
from app.admin.helpers import _require_yonetici  # noqa: F401
from app.admin.helpers import _serialize_device
from app.admin.helpers import _serialize_user

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

# Alt moduller route'lari admin_bp'ye kaydeder (import edilme sart).
from app.admin import audit  # noqa: E402,F401
from app.admin import control  # noqa: E402,F401
from app.admin import dashboard
from app.admin import devices
from app.admin import esp
from app.admin import farms
from app.admin import ota
from app.admin import users

__all__ = [
    "admin_bp",
    "_require_admin",
    "_require_yonetici",
    "_get_user_by_id",
    "_serialize_device",
    "_serialize_user",
]
