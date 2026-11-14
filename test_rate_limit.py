#!/usr/bin/env python
import os

os.environ["RATELIMIT_STORAGE_URI"] = "redis://localhost:6379/0"

from app import create_app

app = create_app()
print("App created successfully")
