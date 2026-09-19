#!/usr/bin/env python3
"""Veritabanı migrasyon scripti."""

from datetime import UTC, datetime
import os

from pymongo import MongoClient

MIGRATIONS = [
    {"version": 1, "description": "İlk şema", "up": lambda db: None},
    {
        "version": 2,
        "description": "AI predisyon koleksiyonu",
        "up": lambda db: (
            db.create_collection("ai_predictions") if "ai_predictions" not in db.list_collection_names() else None
        ),
    },
    {
        "version": 3,
        "description": "Audit log indeksleri",
        "up": lambda db: db.audit_logs.create_index([("user_id", 1), ("timestamp", -1)]),
    },
]


def run_migrations():
    """Migrasyonları çalıştır."""
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(uri)
    db = client["tarim_platform"]

    # Migrasyon geçmişi
    if "migrations" not in db.list_collection_names():
        db.create_collection("migrations")

    applied = {m["version"] for m in db.migrations.find({}, {"version": 1})}

    for migration in MIGRATIONS:
        if migration["version"] not in applied:
            print(f"  🔄 Migrasyon {migration['version']}: {migration['description']}")
            migration["up"](db)
            db.migrations.insert_one(
                {
                    "version": migration["version"],
                    "description": migration["description"],
                    "applied_at": datetime.now(UTC),
                }
            )
            print(f"  ✅ Tamamlandı")

    print("✅ Migrasyonlar güncel!")


if __name__ == "__main__":
    run_migrations()
