from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app
from app.database import db

app = create_app()
with app.app_context():
    email = "egeademgirgin0017@gmail.com"
    new_pw = "admin123"
    db.users.update_one(
        {"email": email},
        {"$set": {"password_hash": generate_password_hash(new_pw)}},
    )
    u = db.users.find_one({"email": email})
    print("admin:", u.get("email"), "role:", u.get("role"))
    print("pw_ok:", check_password_hash(u["password_hash"], new_pw))
