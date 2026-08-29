import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "tarim_web")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    # Rate-limit depolaması: üretimde "redis://localhost:6379" kullanın
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    # JWT httpOnly cookie ayarları (üretimde SESSION_COOKIE_SECURE=true)
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    JWT_COOKIE_NAME = os.getenv("JWT_COOKIE_NAME", "token")