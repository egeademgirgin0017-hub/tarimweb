"""AI sohbet onay belgeleri icin TTL index testleri.

Dogrulananlar:
- Iki onay koleksiyonunda da ``expires_at`` uzerinde ``expireAfterSeconds=0``
  TTL index'i tanimlidir (BSON datetime alan).
- ``ensure_indexes`` tekrar cagrildiginda hata vermez/idempotenttir.
- TTL monitoru belgeyi silmeden once uygulama seviyesindeki son-kullanma
  kontrolu suresi dolmus tokeni reddeder.
- Suresi dolmamis token normal calisir.
- Mevcut replay/kullanici-izolasyonu/eşzamanlilik davranisi degismez
  (diger test dosyalarinda ayrintili olarak kapsanir).
"""

from __future__ import annotations

from datetime import datetime
from datetime import timedelta

import pytest

from ai.services import assistant_tools
from ai.services import chat_history

CONFIRMATION_TTL_INDEXES = {
    "ai_chat_confirmations": "idx_ai_chat_confirmations_ttl",
    "ai_chat_history_confirmations": "idx_ai_chat_history_confirmations_ttl",
}


def _ttl_index(mongodb, collection_name: str, index_name: str) -> dict:
    info = mongodb[collection_name].index_information()
    assert index_name in info, info
    return info[index_name]


def test_confirmation_collections_have_expires_at_ttl_indexes(app, mongodb):
    db = assistant_tools._confirmation_collection().database
    assert db.name == mongodb.name

    from app.database import db_instance

    # Startup'ta zaten calisir; burada acikca ve idempotent oldugunu goster.
    db_instance.ensure_indexes(app)
    db_instance.ensure_indexes(app)

    for collection_name, index_name in CONFIRMATION_TTL_INDEXES.items():
        index = _ttl_index(mongodb, collection_name, index_name)
        assert index["key"] == [("expires_at", 1)]
        assert index["expireAfterSeconds"] == 0
        # Ayni isimde tek index olmali (idempotent).
        matching = [
            name
            for name, spec in mongodb[collection_name].index_information().items()
            if spec.get("key") == [("expires_at", 1)]
        ]
        assert matching == [index_name]


def test_expired_assistant_tool_confirmation_rejected_before_ttl_deletion(app, mongodb):
    """TTL silmeden once uygulama seviyesinde reddedilmeli."""
    owner = "ttl-kullanici"
    token = assistant_tools.create_confirmation(
        owner, assistant_tools.TOOLS["mark_all_notifications_read"], {}, "ttl"
    )
    digest = assistant_tools.confirmation_token_digest(token)
    mongodb["ai_chat_confirmations"].update_one(
        {"_id": digest},
        {"$set": {"expires_at": datetime.utcnow() - timedelta(minutes=1)}},
    )
    # Belge hala fiziksel olarak duruyor (TTL monitoru gecikmeli calisir).
    assert mongodb["ai_chat_confirmations"].find_one({"_id": digest}) is not None

    with pytest.raises(assistant_tools.ToolError) as excinfo:
        assistant_tools.consume_confirmation(owner, token)
    assert excinfo.value.status == 400
    assert "suresi doldu" in str(excinfo.value)
    assert mongodb["ai_chat_confirmations"].find_one({"_id": digest})["used"] is False


def test_expired_history_purge_confirmation_rejected_before_ttl_deletion(app, mongodb):
    owner = "ttl-kullanici"
    token = chat_history.create_purge_confirmation(owner)
    digest = assistant_tools.confirmation_token_digest(token)
    mongodb["ai_chat_history_confirmations"].update_one(
        {"_id": digest},
        {"$set": {"expires_at": datetime.utcnow() - timedelta(minutes=1)}},
    )
    assert (
        mongodb["ai_chat_history_confirmations"].find_one({"_id": digest})
        is not None
    )

    with pytest.raises(assistant_tools.ToolError) as excinfo:
        chat_history.consume_purge_confirmation(owner, token)
    assert excinfo.value.status == 400
    assert "suresi doldu" in str(excinfo.value)
    assert (
        mongodb["ai_chat_history_confirmations"].find_one({"_id": digest})["used"]
        is False
    )


@pytest.mark.parametrize("kind", ["assistant_tools", "chat_history"])
def test_valid_confirmation_still_works_with_ttl_index(app, mongodb, kind):
    owner = "ttl-gecerli-kullanici"
    if kind == "assistant_tools":
        collection_name = "ai_chat_confirmations"
        token = assistant_tools.create_confirmation(
            owner, assistant_tools.TOOLS["mark_all_notifications_read"], {}, "gecerli"
        )
        doc = assistant_tools.consume_confirmation(owner, token)
        assert doc["used"] is False  # dondurulen belge kullanim oncesi halidir
    else:
        collection_name = "ai_chat_history_confirmations"
        token = chat_history.create_purge_confirmation(owner)
        assert chat_history.consume_purge_confirmation(owner, token) is None

    stored = mongodb[collection_name].find_one(
        {"_id": assistant_tools.confirmation_token_digest(token)}
    )
    assert stored["used"] is True
    assert isinstance(stored["expires_at"], datetime)
