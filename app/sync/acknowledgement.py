# -*- coding: utf-8 -*-
"""TOPRAK - Sunucu kabul yanıtı işleme (app/sync/acknowledgement.py).

Şartname §16 dosya yapısı: `sync/acknowledgement.py`.

Toplu senkronizasyonda sunucu her mesaj için tek tek kabul sonucu döner
(§13.1)::

    {"results": [{"message_id": "m1", "status": "accepted"}, ...]}

Bu modül o yanıtı ayrıştırıp mesaj bazlı eşleyen ve sınıflandıran **saf**
fonksiyonlar içerir; kuyruk güncellemesi/IO yapmaz. Böylece
`app/sync/sync_engine.py` ve `app/iot/comms_manager.py::SyncManager.run_sync_batch`
aynı yorumu paylaşır (DRY) ve kabul davranışı testlerle kilitlenir.

Güvenlik kuralı (§10.2): yanıt doğrulanamazsa hiçbir mesaj kabul sayılmaz.
`parse_results` geçersiz yanıtta boş eşleme döner; çağıran yanıtta olmayan
`message_id`'yi `resolve_status` ile "rejected" görür (sunucu o mesajı
görmedi demektir — güvenli taraf).
"""

from __future__ import annotations

from typing import Any
from typing import Dict

# Kanonik kabul durumları (§13.1). Sunucu yanıtı bu üç değerden biriyle gelir.
ACCEPTED = "accepted"
DUPLICATE = "duplicate"
REJECTED = "rejected"

# İstemcinin kuyruktan çıkarıp çıkaramayacağı (başarılı kabul) durumlar.
# `duplicate` de başarıdır: sunucu mesajı zaten kaydettiği için istemci
# kuyruktan çıkarır ama yeni kayıt üretmez (Senaryo D, §9).
_ACCEPTING = frozenset({ACCEPTED, DUPLICATE})


def normalize_status(status: Any) -> str:
    """Durumu kanonik değere indirger.

    Bilinmeyen/eksik/bozuk durum güvenli tarafta `rejected` sayılır (§13.1,
    §10.2). Böylece sunucu beklenmedik bir değer döndürdüğünde istemci
    yanlışlıkla kabul etmez.
    """
    if status in _ACCEPTING or status == REJECTED:
        return str(status)
    return REJECTED


def parse_results(response: Any) -> Dict[Any, str]:
    """Sunucu yanıtından `message_id -> status` eşlemesi çıkarır.

    Yanıt dict değilse, `results` listesi yoksa veya bozuksa boş sözlük
    döner. Boş eşleme çağıranda tüm mesajların `rejected` sayılmasına yol
    açar (§10.2 — doğrulanamayan yanıtta hiçbir mesaj kabul edilmez).
    """
    if not isinstance(response, dict):
        return {}
    results = response.get("results")
    if not isinstance(results, list):
        return {}
    mapping: Dict[Any, str] = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        message_id = item.get("message_id")
        if message_id is None:
            continue
        mapping[message_id] = normalize_status(item.get("status"))
    return mapping


def resolve_status(mapping: Dict[Any, str], message_id: Any) -> str:
    """Bir mesajın kabul sonucunu ver; yanıtta yoksa `rejected` (§10.2)."""
    return mapping.get(message_id, REJECTED)


def is_accepted(status: str) -> bool:
    """İstemcinin kuyruktan çıkarabileceği (accepted/duplicate) sonuç mu?"""
    return status in _ACCEPTING


def is_duplicate(status: str) -> bool:
    """Sonuç mükerrer kabul mü (yeni kayıt üretilmedi, Senaryo D)?"""
    return status == DUPLICATE
