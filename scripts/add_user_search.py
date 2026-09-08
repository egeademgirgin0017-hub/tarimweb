import os

content = '''

@users_bp.route("/search", methods=["GET"])
@user_auth_required
def search_users():
    """Kullanici arama (admin yetkisi gerekli)."""
    # Admin yetkisi kontrolu
    current_user = db.users.find_one({"_id": ObjectId(request.user_id)})
    if not current_user or current_user.get("role") != "admin":
        return jsonify({"error": "Yetkisiz erisim"}), 403

    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"count": 0, "users": []}), 200

    # Email veya isme gore ara
    users = list(db.users.find({
        "$or": [
            {"email": {"$regex": query, "$options": "i"}},
            {"name": {"$regex": query, "$options": "i"}}
        ]
    }).limit(50))

    results = []
    for u in users:
        results.append({
            "user_id": str(u["_id"]),
            "name": u.get("name"),
            "email": u.get("email"),
            "city": u.get("city"),
            "role": u.get("role", "user"),
            "created_at": u.get("created_at").isoformat() + "Z" if isinstance(u.get("created_at"), datetime) else None,
        })

    return jsonify({"count": len(results), "users": results}), 200
'''

routes_path = r"C:\Users\egead\PycharmProjects\tarimplatform\app\users\routes.py"
with open(routes_path, "a", encoding="utf-8") as f:
    f.write(content)
print("Done")
