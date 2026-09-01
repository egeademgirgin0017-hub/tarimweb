import os

content = '''@devices_bp.route("/<device_id>/stats", methods=["GET"])
@user_auth_required
def device_stats(device_id):
    try:
        oid = ObjectId(device_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Cihaz bulunamadi"}), 404
    device = db.devices.find_one({"_id": oid, "user_id": request.user_id})
    if not device:
        return jsonify({"error": "Cihaz bulunamadi"}), 404
    device_id_str = str(device["_id"])
    from datetime import timedelta
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)
    readings = list(db.sensor_readings.find({"metadata.device_id": device_id_str, "timestamp": {"$gte": since}}).sort("timestamp", -1))
    stats = {"device_id": device_id_str, "device_name": device.get("device_name"), "status": device.get("status"), "total_readings": len(readings), "period_hours": 24}
    if readings:
        soil_values = [r.get("soil_moisture") for r in readings if r.get("soil_moisture") is not None]
        temp_values = [r.get("temperature") for r in readings if r.get("temperature") is not None]
        humidity_values = [r.get("humidity") for r in readings if r.get("humidity") is not None]
        stats["soil_moisture"] = {"avg": round(sum(soil_values) / len(soil_values), 1) if soil_values else None, "min": min(soil_values) if soil_values else None, "max": max(soil_values) if soil_values else None, "latest": soil_values[0] if soil_values else None}
        stats["temperature"] = {"avg": round(sum(temp_values) / len(temp_values), 1) if temp_values else None, "min": min(temp_values) if temp_values else None, "max": max(temp_values) if temp_values else None, "latest": temp_values[0] if temp_values else None}
        stats["humidity"] = {"avg": round(sum(humidity_values) / len(humidity_values), 1) if humidity_values else None, "min": min(humidity_values) if humidity_values else None, "max": max(humidity_values) if humidity_values else None, "latest": humidity_values[0] if humidity_values else None}
        stats["last_reading_at"] = readings[0]["timestamp"].isoformat() + "Z" if readings[0].get("timestamp") else None
    return jsonify(stats), 200
'''

routes_path = r'C:\Users\egead\PycharmProjects\tarimplatform\app\devices\routes.py'
with open(routes_path, 'a', encoding='utf-8') as f:
    f.write(content)
print('Done')
