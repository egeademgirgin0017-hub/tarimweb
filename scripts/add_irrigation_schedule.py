import os

content = '''

@irrigation_bp.route("/<valve_id>/schedule", methods=["POST"])
@user_auth_required
def schedule_irrigation(valve_id):
    """Zamanli sulama ayarla."""
    try:
        oid = ObjectId(valve_id)
    except (InvalidId, TypeError):
        return jsonify({"error": "Vana bulunamadi"}), 404

    valve = db.irrigation.find_one({"_id": oid, "user_id": request.user_id})
    if not valve:
        return jsonify({"error": "Vana bulunamadi"}), 404

    data = request.get_json(silent=True) or {}
    schedule = data.get("schedule")
    duration_minutes = data.get("duration_minutes")

    if not schedule:
        return jsonify({"error": "schedule zorunludur"}), 400

    updates = {"schedule": str(schedule).strip()}
    if duration_minutes is not None:
        try:
            updates["duration_minutes"] = int(duration_minutes)
        except (TypeError, ValueError):
            return jsonify({"error": "duration_minutes gecerli bir sayi olmalidir"}), 400

    db.irrigation.update_one({"_id": oid}, {"$set": updates})
    valve.update(updates)

    valve["_id"] = str(valve["_id"])
    for key, value in list(valve.items()):
        if isinstance(value, datetime):
            valve[key] = value.isoformat() + "Z"

    return jsonify(valve), 200
'''

routes_path = r'C:\Users\egead\PycharmProjects\tarimplatform\app\irrigation\routes.py'
with open(routes_path, 'a', encoding='utf-8') as f:
    f.write(content)
print('Done')
