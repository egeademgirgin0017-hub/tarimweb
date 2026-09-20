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

from app.admin.helpers import (  # noqa: F401
    _require_admin,
    _serialize_device,
    _serialize_user,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

# Alt moduller route'lari admin_bp'ye kaydeder (import edilme sart).
from app.admin import (  # noqa: E402,F401
    audit,
    dashboard,
    devices,
    esp,
    farms,
    ota,
    users,
)

__all__ = ["admin_bp", "_require_admin", "_serialize_device", "_serialize_user"]
