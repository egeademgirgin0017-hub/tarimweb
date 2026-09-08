"""VAPID anahtari uretimi (Web Push icin).

Kullanim:
    python scripts/generate_vapid_keys.py

Ciktiyi .env dosyasina ekleyin:
    VAPID_PUBLIC_KEY=...
    VAPID_PRIVATE_KEY=...
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def generate_vapid_keys():
    """Yeni VAPID key pair uretir (base64url formatinda)."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_bytes = private_key.private_numbers().private_value.to_bytes(32, "big")
    public_bytes = private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return (
        base64.urlsafe_b64encode(private_bytes).rstrip(b"=").decode(),
        base64.urlsafe_b64encode(public_bytes).rstrip(b"=").decode(),
    )


if __name__ == "__main__":
    priv, pub = generate_vapid_keys()
    print(f"VAPID_PUBLIC_KEY={pub}")
    print(f"VAPID_PRIVATE_KEY={priv}")
    print("\nBu degerleri .env dosyaniza ekleyin.")
