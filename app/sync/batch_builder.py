"""TOPRAK - Batch builder (§10.2).

Senkronizasyon için mesajları uygun boyutlara ayırır.
Kısmi başarıyı destekler; paket başına hata yönetimi yapar.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from typing import Dict
from typing import List

logger = logging.getLogger(__name__)


class BatchBuilder:
    r"""
    Paket tanımlar.

    /!\ Önemli:
    - max_records: Evrak başına mesaj sayısı limiti (sample: 100).
    - max_bytes:   Paketin yaklaşık byte boyutu (sample: 50_000).
    - Mesaj verisi JSON'da serileştirildiğinde hesaplanır.
    """

    def __init__(self, max_records: int = 100, max_bytes: int = 50_000):
        self.max_records = max_records
        self.max_bytes = max_bytes

    def build(
        self,
        entries: List[Dict[str, Any]],
    ) -> List[List[Dict[str, Any]]]:
        """
        Gelen girişleri paketlere böler.
        Return: List of batches. Boş giriş listesi için boş liste.
        """
        if not entries:
            return []

        batches: List[List[Dict[str, Any]]] = []
        current: List[Dict[str, Any]] = []
        approx_bytes = 0

        for entry in entries:
            entry_bytes = len(json.dumps(entry.get("data", {}), default=str))

            if current and (
                approx_bytes + entry_bytes > self.max_bytes
                or len(current) >= self.max_records
            ):
                batches.append(current)
                current = []
                approx_bytes = 0

            current.append(entry)
            approx_bytes += entry_bytes

            if len(current) >= self.max_records:
                batches.append(current)
                current = []
                approx_bytes = 0

        if current:
            batches.append(current)

        logger.info(
            "BatchBuilder: %d entries -> %d batches", len(entries), len(batches)
        )
        return batches
