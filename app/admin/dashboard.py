"""Admin: ozet panel ve platform istatistikleri."""

from datetime import datetime

from flask import jsonify
from flask import request

from app.admin import admin_bp
from app.admin.helpers import _require_admin
from app.core.security import user_auth_required
from app.database import db


@admin_bp.route("/overview", methods=["GET"])
@user_auth_required
def admin_overview():
    """Kullanici bazli tarla ve cihaz takibi (admin).

    Optimizasyon: kullanıcı başına ayrı sorgu (N+1) yerine tüm tarlalar ve
    cihazlar tek seferde çekilip Python tarafında kullanıcı bazlı gruplanır.
    """
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    users = list(db.users.find({}, {"name": 1, "email": 1, "city": 1, "role": 1}))

    # Toplu çekim: 2 sorgu (kullanıcı sayısından bağımsız)
    farms_by_user = {}
    for f in db.farms.find({}):
        farms_by_user.setdefault(f.get("user_id"), []).append(f)

    devices_by_user = {}
    for d in db.devices.find({}):
        devices_by_user.setdefault(d.get("user_id"), []).append(d)

    overview = []
    for u in users:
        uid = str(u["_id"])
        # 9.63 DÜZELTME: `farms_by_user` / `devices_by_user` anahtarları
        # BELGEDEKİ DEĞERDEN (`user_id`, yani ObjectId) türetiliyordu, ama
        # burada `str(uid)` ile aranıyordu. ObjectId("...") == "..." Python'da
        # **False** döndüğü için hiçbir eşleşme olmuyordu.
        #
        # Canlı doğrulama: 1 tarla + 1 cihazı olan kullanıcı panelde
        #   farm_count=0, device_count=0, devices=[]
        # olarak görünüyordu — yani admin paneli TÜM kullanıcı istatistiklerini
        # sıfır gösteriyordu.
        farms = farms_by_user.get(u["_id"]) or farms_by_user.get(uid, [])
        devices = devices_by_user.get(u["_id"]) or devices_by_user.get(uid, [])

        farm_list = []
        farm_name_by_id = {}
        for f in farms:
            fid = str(f["_id"])
            farm_name_by_id[fid] = f.get("name")
            farm_list.append(
                {
                    "name": f.get("name"),
                    "city": f.get("city"),
                    "district": f.get("district"),
                    "latitude": f.get("latitude"),
                    "longitude": f.get("longitude"),
                }
            )

        device_list = []
        online = 0
        for d in devices:
            if d.get("status") == "online":
                online += 1
            device_list.append(
                {
                    "name": d.get("device_name"),
                    "status": d.get("status"),
                    "location": d.get("location"),
                    "farm": (
                        farm_name_by_id.get(str(d.get("farm_id")))
                        if d.get("farm_id")
                        else None
                    ),
                    "last_seen": (
                        d.get("last_seen").isoformat() + "Z"
                        if isinstance(d.get("last_seen"), datetime)
                        else None
                    ),
                }
            )

        overview.append(
            {
                "user_id": uid,
                "name": u.get("name"),
                "email": u.get("email"),
                "city": u.get("city"),
                "role": u.get("role", "user"),
                "farm_count": len(farm_list),
                "device_count": len(device_list),
                "online_devices": online,
                "farms": farm_list,
                "devices": device_list,
            }
        )

    return (
        jsonify(
            {
                "count": len(overview),
                "users": overview,
            }
        ),
        200,
    )


@admin_bp.route("/stats", methods=["GET"])
@user_auth_required
def admin_stats():
    """Platform istatistikleri (admin)."""
    if not _require_admin(request.user_id):
        return jsonify({"error": "Yetkisiz erişim"}), 403

    stats = {
        "total_users": db.users.count_documents({}),
        "total_farms": db.farms.count_documents({}),
        "total_devices": db.devices.count_documents({}),
        "total_readings": db.sensor_readings.count_documents({}),
        "total_crops": db.crops.count_documents({}),
        "total_valves": db.irrigation.count_documents({}),
        "total_notifications": db.notifications.count_documents({}),
        "online_devices": db.devices.count_documents({"status": "online"}),
    }

    return jsonify(stats), 200
