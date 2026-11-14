from app import create_app

app = create_app()
print("App created successfully")
print("RATELIMIT_STORAGE_URI:", app.config.get("RATELIMIT_STORAGE_URI", "not set"))
print("SECRET_KEY set:", bool(app.config.get("SECRET_KEY")))
