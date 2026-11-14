from app import create_app

app = create_app()
print("App created successfully")

# Check rate limit configuration via app config
from app.core.config import RATELIMIT_STORAGE_URI

print(f"RATELIMIT_STORAGE_URI from config: {RATELIMIT_STORAGE_URI}")

print("All checks passed!")
