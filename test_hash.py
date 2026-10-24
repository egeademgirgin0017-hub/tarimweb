"""Test script for hashlib SHA-256."""
import hashlib
import sys

if __name__ == "__main__":
    result = hashlib.sha256(b"test").hexdigest()
    print(result)
    sys.exit(0)
