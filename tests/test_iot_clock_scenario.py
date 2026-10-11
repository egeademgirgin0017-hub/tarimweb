# -*- coding: utf-8 -*-
"""Şartname Senaryo K — Saat yanlış (§7, Aşama 9 hata senaryoları).

Senaryo adımları:
1. Cihazın saati yanlıştır veya bilinmiyordur.
2. Yeni ölçüm oluşturulur.
3. Ölçümün zamanı ve zaman güvenilirliği işlenir.

Bu dosya gerçek ingestion yolunu (`POST /api/iot/data`) test eder:
- `clock_reliability` verilmezse/UNKNOWN ise cihaz zamanı kesin kabul
  edilmez; sunucu alım zamanı birincil, cihaz değeri `reported_timestamp`
  olarak metadata'da saklanır (§7).
- NTP_SYNCED/RTC ise cihaz zamanı birincildir ve kaybolmaz.
- `clock_reliability` alanı eski istemciler için opsiyoneldir; eksikliği
  isteği kırmaz, yalnızca güvenilirliği UNKNOWN'ya indirger (geriye dönük
  uyumluluk §23).

Saf model çözümlemesi `test_iot_message_model.py`'de; burada uçtan uca
senaryo kanıtlanır. Donanım gerektirmez (§21).
"""

import uuid
from datetime import datetime

from conftest import register_user


def _cihaz_kur(client, mongodb, etiket):
    """Yetkili bir cihaz + sahibi kullanıcı kurar (device-token akışı)."""
    from app.core.security import hash_device_token

    email = f"clock-{uuid.uuid4().hex[:8]}@ciftci.com"
    register_user(client, email=email)
    user_id = str(mongodb.users.find_one({"email": email})["_id"])
    farm_id = str(
        mongodb.farms.insert_one(
            {"user_id": user_id, "name": etiket, "city": "Konya"}
        ).inserted_id
    )
    token = f"tok-{uuid.uuid4().hex[:8]}"
    device_id = f"ESP-{uuid.uuid4().hex[:8]}"
    result = mongodb.devices.insert_one(
        {
            "user_id": user_id,
            "farm_id": farm_id,
            "device_id": device_id,
            "device_name": "Senaryo K Sensör",
            "device_token_hash": hash_device_token(token),
            "authorized": True,
            "status": "online",
        }
    )
    return {
        "token": token,
        "device_id": device_id,
        # Route metadata'ya `str(device["_id"])` yazar (canonical_id).
        "canonical_id": str(result.inserted_id),
        "user_id": user_id,
    }


class TestSenaryoKSaatYanlis:
    """Senaryo K — yanlış/unknown saat ingestion'da işlenir."""

    def _post(self, client, ctx, reading, **extra):
        payload = {
            "device_id": ctx["device_id"],
            "readings": [reading],
            **extra,
        }
        return client.post(
            "/api/iot/data",
            json=payload,
            headers={"device-token": ctx["token"]},
        )

    def _kayit_bul(self, mongodb, device_id):
        return list(
            mongodb.sensor_readings.find(
                {"metadata.device_id": device_id},
                {"_id": 0, "timestamp": 1, "metadata": 1},
            )
        )

    def test_bilinmeyen_saat_sunucu_zamani_kabul_eder(self, client, mongodb):
        """Adım 3: UNKNOWN saat → sunucu zamanı birincil, cihaz değeri ikincil."""
        ctx = _cihaz_kur(client, mongodb, "Senaryo K unknown")
        yanlis_cihaz_zamani = "1999-01-01T00:00:00"  # bariz yanlış saat

        r = self._post(
            client,
            ctx,
            {
                "type": "temperature",
                "value": 21.5,
                "timestamp": yanlis_cihaz_zamani,
            },
        )
        assert r.status_code == 200, r.get_data(as_text=True)

        kayit = self._kayit_bul(mongodb, ctx["canonical_id"])
        assert len(kayit) == 1
        meta = kayit[0]["metadata"]

        # Cihaz zamanı kesin kabul edilmedi (§7): sunucu zamanı yakın olmalı.
        fark_saniye = abs((kayit[0]["timestamp"] - datetime.utcnow()).total_seconds())
        assert fark_saniye < 120, "yanlış saat sunucu zamanı olarak kaydedildi"

        # Cihaz değeri kaybolmadı; raporlanmış alan + güvenilirlik metadata'da.
        assert meta["clock_reliability"] == "unknown"
        assert str(meta["reported_timestamp"]).startswith("1999-01-01")

    def test_clock_reliability_verilmezse_unknown_sayilir(self, client, mongodb):
        """Eski istemci (alan yok) → UNKNOWN muamelesi; istek kırılmaz (§23)."""
        ctx = _cihaz_kur(client, mongodb, "Senaryo K eski istemci")

        r = self._post(
            client,
            ctx,
            {"type": "humidity", "value": 55.0, "timestamp": "1999-01-01T00:00:00"},
        )
        assert r.status_code == 200, r.get_data(as_text=True)

        kayit = self._kayit_bul(mongodb, ctx["canonical_id"])
        assert len(kayit) == 1
        meta = kayit[0]["metadata"]
        assert meta["clock_reliability"] == "unknown"
        assert "reported_timestamp" in meta

    def test_ntp_synced_cihaz_zamani_birincildir(self, client, mongodb):
        """NTP_SYNCED → cihaz zamanı güvenilir; birincil olarak korunur."""
        ctx = _cihaz_kur(client, mongodb, "Senaryo K ntp")
        guvenilir_zaman = "2026-01-01T08:30:00"

        r = self._post(
            client,
            ctx,
            {"type": "temperature", "value": 23.0, "timestamp": guvenilir_zaman},
            clock_reliability="ntp",
        )
        assert r.status_code == 200, r.get_data(as_text=True)

        kayit = self._kayit_bul(mongodb, ctx["canonical_id"])
        assert len(kayit) == 1
        meta = kayit[0]["metadata"]
        assert meta["clock_reliability"] == "ntp"
        # Cihaz zamanı birincil: 2026'da kalır, sunucu zamanına çekilmez.
        assert kayit[0]["timestamp"].year == 2026
        assert "reported_timestamp" not in meta

    def test_bilinmeyen_clock_degeri_guvenli_tarafa_duser(self, client, mongodb):
        """Bozuk clock_reliability değeri → UNKNOWN gibi, güvenli taraf (§10.2)."""
        ctx = _cihaz_kur(client, mongodb, "Senaryo K bozuk deger")

        r = self._post(
            client,
            ctx,
            {"type": "light", "value": 800, "timestamp": "1999-01-01T00:00:00"},
            clock_reliability="garbage-value",
        )
        assert r.status_code == 200, r.get_data(as_text=True)

        kayit = self._kayit_bul(mongodb, ctx["canonical_id"])
        assert len(kayit) == 1
        meta = kayit[0]["metadata"]
        assert meta["clock_reliability"] == "garbage-value"
        # Mutlak güven yok → sunucu zamanı birincil.
        fark_saniye = abs((kayit[0]["timestamp"] - datetime.utcnow()).total_seconds())
        assert fark_saniye < 120
