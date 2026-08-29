# TOPRAK — Flask API konteyner imajı
FROM python:3.12-slim

WORKDIR /app

# Bağımlılıkları önce kopyala (layer cache'i korur)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Uygulama kodunu kopyala
COPY app ./app
COPY frontend ./frontend
COPY .env.example ./.env.example

ENV MONGO_URI=mongodb://mongo:27017/
ENV MONGO_DB_NAME=tarim_web
ENV SECRET_KEY=dev-secret-change-me

EXPOSE 5000

CMD ["python", "-m", "app.main"]