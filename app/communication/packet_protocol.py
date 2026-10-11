"""TOPRAK - Paket şeması ve bütünlük kontrolü (§7).

Tüm haberleşme modülleri ortak JSON tabanlı bir veri modeli kullanır.
Bu paket, şema sürümü, benzersiz kimlik, öncelik, zaman damgası gibi
zorunlu alanları tanımlar.

Not: Gerçek uygulama katmanında bu model, cihaz tarafında
JSON <-> ikili protokol dönüşümü için kullanılacaktır. Her iki
format arsında deterministik ve test edilebilir dönüşüm katmanı
olması gerekir (§7).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from typing import Dict

SCHEMA_VERSION = 1

PRIORITY_LEVELS = {
    "P0": 0,
    "P1": 1,
    "P2": 2,
    "P3": 3,
}


def build_message(
    device_id: str,
    message_type: str,
    payload: Dict[str, Any],
    *,
    priority: str = "P2",
    gateway_id: str | None = None,
    metadata: Dict[str, Any] | None = None,
    sequence_number: int | None = None,
) -> Dict[str, Any]:
    """
    YAPILANDIRMA (§19): Şema sürümü ve tüm alanlar bu yöntemle üretilir;
    kaynak koda sabit yazılmaz.
    """
    if priority not in PRIORITY_LEVELS:
        raise ValueError(f"bilinmeyen priorite {priority!r}")

    message: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "message_id": f"msg-{sequence_number or 0:08d}",
        "device_id": device_id,
        "message_type": message_type,
        "priority": priority,
        "created_at": datetime.now().isoformat() + "Z",
        "sequence_number": sequence_number or 0,
        "payload": payload,
    }

    if gateway_id:
        message["gateway_id"] = gateway_id

    if metadata:
        message["metadata"] = metadata

    return message


def validate_message(msg: Dict[str, Any]) -> None:
    """Gelen mesajın şemaya uygun olduğunu doğrular (§13.1)."""
    required = {
        "schema_version",
        "message_id",
        "device_id",
        "message_type",
        "priority",
        "created_at",
        "sequence_number",
        "payload",
    }
    missing = required - set(msg.keys())
    if missing:
        raise ValueError(f"eksik alanlar: {missing}")

    if msg.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"desteklendiği en yeni sürüme sahip değil: {msg.get('schema_version')}"
        )

    if msg.get("priority") not in PRIORITY_LEVELS:
        raise ValueError(f"geçersiz öncelik: {msg.get('priority')}")
