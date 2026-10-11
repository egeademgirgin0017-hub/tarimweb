# -*- coding: utf-8 -*-
"""Şartname §16 `sync/acknowledgement.py` — sunucu kabul yanıtı işleme.

`acknowledgement` modülü, toplu senkronizasyonda sunucunun mesaj bazlı kabul
yanıtını (`results[]`, §13.1) ayrıştırıp sınıflandıran **saf** fonksiyonlardan
oluşur. `app/sync/sync_engine.py` ve `app/iot/comms_manager.py` aynı yorumu
paylaşır; bu testler o ortak davranışı kilitler.

Kapsam:
- `results[]` -> message_id/status eşlemesi (parse_results)
- accepted/duplicate -> kabul; bilinmeyen/eksik -> rejected (güvenli taraf, §10.2)
- Doğrulanamayan yanıt (dict değil / results yok / bozuk) -> boş eşleme,
  yani çağıranda hiçbir mesaj kabul sayılmaz (§10.2)
"""

import pytest

from app.sync.acknowledgement import ACCEPTED
from app.sync.acknowledgement import DUPLICATE
from app.sync.acknowledgement import REJECTED
from app.sync.acknowledgement import is_accepted
from app.sync.acknowledgement import is_duplicate
from app.sync.acknowledgement import normalize_status
from app.sync.acknowledgement import parse_results
from app.sync.acknowledgement import resolve_status

# ===== parse_results: eşleme =====


def test_parse_results_maps_message_ids_to_status():
    response = {
        "results": [
            {"message_id": "m1", "status": "accepted"},
            {"message_id": "m2", "status": "duplicate"},
            {"message_id": "m3", "status": "rejected"},
        ]
    }
    assert parse_results(response) == {
        "m1": ACCEPTED,
        "m2": DUPLICATE,
        "m3": REJECTED,
    }


def test_parse_results_skips_non_dict_items():
    response = {
        "results": ["garbage", None, 42, {"message_id": "m1", "status": "accepted"}]
    }
    mapping = parse_results(response)
    assert mapping == {"m1": ACCEPTED}


def test_parse_results_skips_entries_without_message_id():
    response = {
        "results": [{"status": "accepted"}, {"message_id": "m1", "status": "accepted"}]
    }
    assert parse_results(response) == {"m1": ACCEPTED}


# ===== normalize_status: güvenli taraf (§10.2) =====


def test_normalize_status_passes_known_statuses():
    assert normalize_status("accepted") == ACCEPTED
    assert normalize_status("duplicate") == DUPLICATE
    assert normalize_status("rejected") == REJECTED


def test_normalize_status_unknown_becomes_rejected():
    # Sunucu beklenmedik bir değer döndürdüğünde kabul edilmemeli.
    assert normalize_status("maybe") == REJECTED
    assert normalize_status("ACCEPTED") == REJECTED  # büyük/küçük harf de olmaz
    assert normalize_status(None) == REJECTED
    assert normalize_status("") == REJECTED


def test_parse_results_normalizes_unknown_status():
    response = {"results": [{"message_id": "m1", "status": "weird"}]}
    assert parse_results(response)["m1"] == REJECTED


# ===== Doğrulanamayan yanıt -> boş eşleme (§10.2) =====


def test_parse_results_non_dict_returns_empty():
    assert parse_results("corrupt") == {}
    assert parse_results(None) == {}
    assert parse_results([{"message_id": "m1"}]) == {}


def test_parse_results_missing_results_key_returns_empty():
    assert parse_results({"status": "ok"}) == {}
    assert parse_results({"results": "not-a-list"}) == {}
    assert parse_results({"results": None}) == {}


# ===== resolve_status: yanıtta yoksa rejected =====


def test_resolve_status_returns_rejected_for_unknown_message():
    mapping = {"m1": ACCEPTED}
    # Sunucu m2'yi yanıtlamamış (kaybolmuş) -> güvenli taraf rejected.
    assert resolve_status(mapping, "m2") == REJECTED


def test_resolve_status_returns_mapped_status():
    mapping = {"m1": DUPLICATE}
    assert resolve_status(mapping, "m1") == DUPLICATE


def test_resolve_status_on_empty_mapping_is_rejected():
    assert resolve_status({}, "anything") == REJECTED


# ===== is_accepted / is_duplicate =====


@pytest.mark.parametrize(
    "status,accepted,duplicate",
    [
        (ACCEPTED, True, False),
        (DUPLICATE, True, True),
        (REJECTED, False, False),
    ],
)
def test_is_accepted_and_is_duplicate(status, accepted, duplicate):
    assert is_accepted(status) is accepted
    assert is_duplicate(status) is duplicate
