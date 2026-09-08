import os

content = '''

@farms_bp.route("/<farm_id>/stats", methods=["GET"])
@user_auth_required
def farm_stats(farm_id):
    """Tarla ozeti - cihazlar, sensor okumaları ve sulama bilgileri."""
    try:
        oid = ObjectId(farm_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm = db.farms.find_one({"_id": oid, "user_id": request.user_id})
    if not farm:
        return jsonify({"error": "Tarla bulunamadi"}), 404

    farm_id_str = str(farm["_id"])

    # Tarlaya bagli cihazlar
    devices = list(db.devices.find({"farm_id": farm_id_str, "user_id": request.user_id}))
    device_ids = [str(d["_id"]) for d in devices]

    # Sensor okumalari sayisi
    total_readings = db.sensor_readings.count_documents({"metadata.device_id": {"$in": device_ids}})

    # Sulama vanaları
    valves = list(db.irrigation.find({"farm_id": farm_id_str, "user_id": request.user_id}))

    stats = {
        "farm_id": farm_id_str,
        "farm_name": farm.get("name"),
        "city": farm.get("city"),
        "district": farm.get("district"),
        "device_count": len(devices),
        "devices": [{"id": str(d["_id"]), "name": d.get("device_name"), "status": d.get("status")} for d in devices],
        "total_readings": total_readings,
        "valve_count": len(valves),
        "valves": [{"id": str(v["_id"]), "name": v.get("name"), "status": v.get("status")} for v in valves],
    }

    return jsonify(stats), 200
'''

routes_path = r"C:\Users\egead\PycharmProjects\tarimplatform\app\farms\routes.py"
with open(routes_path, "a", encoding="utf-8") as f:
    f.write(content)
print("Done")
