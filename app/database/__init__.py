from pymongo import MongoClient
from app.core.config import Config

# serverSelectionTimeoutMS: MongoDB ulaşılamadığında 30 saniye beklemek yerine
# hızlıca hata vermesini sağlar (uygulama başlangıcını kilitlemez).
client = MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=3000)
db = client[Config.MONGO_DB_NAME]