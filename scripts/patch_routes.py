p = "C:/Users/egead/PycharmProjects/tarimplatform/app/routes.py"
with open(p) as f:
    c = f.read()
old = "    from app.notifications import notifications_bp"
new = "    from app.api.notification_settings import bp as notification_settings_bp\n    from app.notifications import notifications_bp"
c = c.replace(old, new)
# Add registration
old2 = "    app.register_blueprint(notifications_bp)"
new2 = "    app.register_blueprint(notification_settings_bp)\n    app.register_blueprint(notifications_bp)"
c = c.replace(old2, new2)
with open(p, "w") as f:
    f.write(c)
print("OK")
