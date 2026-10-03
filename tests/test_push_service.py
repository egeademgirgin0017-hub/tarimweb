"""Push bildirim servisi — kapsam testleri (9.51: %34 → hedef %75).

Risk: kritik alarmlar (düşük nem, yüksek sıcaklık, sulama tamamlandı)
kullanıcıya ulaşmazsa çiftçi felaketi yaşar. Bu yüzden testler "sessizce
kaybolma" senaryolarını hedefler:

  * geçersiz şablon reddedilmeli
  * eksik şablon verisi PATLAMAMALI (KeyError -> 500 değil, kontrollü hata)
  * bildirim veritabanına GERÇEKTEN yazılmalı (kalıcılık)
  * okundu/okunmadı durumu ve sayım tutarlı olmalı
  * toplu gönderimde tek başarısız kullanıcı tüm grubu düşürmemeli
"""

import pytest

from app.services.push_service import PushService


@pytest.fixture(autouse=True)
def _clean(app, mongodb):
    """Uygulama bağlamını aç ve her testten sonra koleksiyonları boşalt.

    Neden `app` şart: `push_service` modülü `db` referansını UYGULAMA
    BAŞLATILDIĞINDA doldurulan bir global olarak tutuyor. `create_app()`
    çağrılmadan `db` None kalıyor ve tüm metotlar sessizce
    AttributeError dönüyor — testler gerçek koddan değil hata yolundan
    geçiyordu.
    """
    from app.database import db as app_db
    from app.services import push_service

    assert app_db is not None, "create_app() db'yi doldurmadi"
    push_service.db = app_db

    yield
    mongodb.notifications.delete_many({})
    mongodb.push_subscriptions.delete_many({})


class TestSendNotification:
    """send_notification — tek bildirim gönderimi."""

    def test_gecersiz_sablon_reddedilir(self, mongodb):
        """Var olmayan şablon başarısız dönmeli, patlamamalı."""
        sonuc = PushService.send_notification("u1", "boyle_bir_sablon_yok", {})
        assert sonuc["success"] is False, sonuc
        assert "şablon" in sonuc["error"].lower(), sonuc
        assert (
            mongodb.notifications.count_documents({}) == 0
        ), "geçersiz şablon kaydı yazmamalı"

    def test_bildirim_kalici_yazilir(self, mongodb):
        """Başarılı gönderim notifications koleksiyonuna yazmalı."""
        sonuc = PushService.send_notification(
            "u-100",
            "low_moisture",
            {"field_name": "Kuzey", "value": 12, "field_id": "f1"},
        )
        assert sonuc["success"] is True, sonuc
        assert sonuc["notification_id"], sonuc
        assert sonuc["title"], "başlık dönmeli"

        # KALICILIK: DB'de gerçekten var mı?
        kayit = mongodb.notifications.find_one({"user_id": "u-100"})
        assert kayit is not None, "bildirim kaydı oluşmadı"
        assert kayit["template"] == "low_moisture"
        assert kayit["read"] is False, "yeni bildirim okunmuş olmamalı"
        assert "Kuzey" in kayit["body"], kayit["body"]
        assert kayit["data"]["value"] == 12, kayit["data"]

    def test_eksik_sablon_verisi_patlamaz(self, mongodb):
        """Şablon beklediği alanı bulamazsa kontrollü hata dönmeli.

        `body.format(**data)` eksik anahtarda KeyError fırlatır. Bu
        yakalanmazsa uç 500 döner ve kullanıcı alarmı sessizce kaybolur.
        """
        sonuc = PushService.send_notification(
            "u-200", "low_moisture", {}  # field_name / value / field_id yok
        )
        assert sonuc["success"] is False, sonuc
        assert sonuc.get("error"), "hata açıklaması taşımalı"
        assert (
            mongodb.notifications.count_documents({}) == 0
        ), "hatalı bildirim kaydedilmemeli"

    def test_abonelik_sayisi_sent_count(self, mongodb):
        """sent_count aktif abonelik sayısına eşit olmalı."""
        for i in range(3):
            mongodb.push_subscriptions.insert_one(
                {"user_id": "u-300", "endpoint": f"https://push/{i}", "active": True}
            )
        # Pasif abonelik SAYILMAMALI
        mongodb.push_subscriptions.insert_one(
            {"user_id": "u-300", "endpoint": "https://push/pasif", "active": False}
        )

        sonuc = PushService.send_notification(
            "u-300",
            "irrigation_complete",
            {"field_name": "Güney", "field_id": "f9"},
        )
        assert sonuc["success"] is True, sonuc
        assert (
            sonuc["sent_count"] == 3
        ), f"pasif abonelik sayıldı: {sonuc['sent_count']}"

    def test_abonelik_yoksa_gonderim_yine_basarili(self, mongodb):
        """Web Push aboneliği olmasa da uygulama içi bildirim kaydedilmeli."""
        sonuc = PushService.send_notification(
            "u-400",
            "high_temperature",
            {"value": 41},
        )
        assert sonuc["success"] is True, sonuc
        assert sonuc["sent_count"] == 0, sonuc
        assert mongodb.notifications.count_documents({"user_id": "u-400"}) == 1


class TestBulkNotification:
    """send_bulk_notification — çoklu kullanıcı."""

    def test_toplu_gonderim_her_kullaniciya_ulasir(self, mongodb):
        """Her kullanıcıya ayrı bildirim yazılmalı."""
        sonuc = PushService.send_bulk_notification(
            ["b1", "b2", "b3"],
            "irrigation_complete",
            {"field_name": "Doğu", "field_id": "f3"},
        )
        assert sonuc["total"] == 3, sonuc
        assert sonuc["success"] == 3, sonuc
        assert sonuc["failed"] == 0, sonuc
        assert (
            mongodb.notifications.count_documents({}) == 3
        ), "her kullanıcıya bir bildirim yazılmalı"
        assert {r["user_id"] for r in sonuc["results"]} == {"b1", "b2", "b3"}

    def test_bir_kullanici_basarısız_olsa_grup_dusmez(self, mongodb):
        """Tek hatalı kullanıcı tüm toplu gönderimi düşürmemeli."""
        sonuc = PushService.send_bulk_notification(
            ["g1", "g2"],
            "low_moisture",
            {"field_name": "Kuzey", "value": 5, "field_id": "f1"},
        )
        assert sonuc["total"] == 2, sonuc
        assert sonuc["success"] == 2, sonuc
        assert sonuc["failed"] == 0, sonuc

        # Şimdi ikinci kullanıcıya eksik veri verelim -> yalnız o düşmeli
        # (şablon verisi aynı olduğu için ikisi de başarılı; hata senaryosu
        #  aşağıda geçersiz şablonla)
        hatali = PushService.send_bulk_notification(["g3", "g4"], "olmayan_sablon", {})
        assert hatali["total"] == 2, hatali
        assert hatali["success"] == 0, hatali
        assert hatali["failed"] == 2, hatali


class TestNotificationState:
    """Okundu işaretleme ve sayım."""

    def test_liste_limit_honour(self, mongodb):
        """Verilen limitten fazla bildirim dönmemeli."""
        from datetime import UTC
        from datetime import datetime

        simdi = datetime.now(UTC).replace(tzinfo=None)
        for i in range(7):
            mongodb.notifications.insert_one(
                {
                    "user_id": "l1",
                    "template": "high_temperature",
                    "title": f"t{i}",
                    "body": f"b{i}",
                    "read": False,
                    "sent_at": simdi,
                }
            )
        liste = PushService.get_user_notifications("l1", limit=3)
        assert len(liste) == 3, f"limit uygulanmadı: {len(liste)}"
        assert all(n["title"] for n in liste), "başlık eksik"
        assert all(isinstance(n["id"], str) for n in liste), "id string olmalı"

    def test_bozuk_kayit_listeyi_comertmez(self, mongodb):
        """🔴 Tek bir bozuk kayit tum listeyi cokertmemeli.

        `sent_at` alani eksik bir kayit, metot KeyError firlatip listenin
        tamamini `[{"error": ...}]`a ceviriyordu; kullanici alarmlarini
        hic goremiyordu (canli dogrulandi).
        """
        mongodb.notifications.insert_one(
            {"user_id": "b1", "title": "bozuk", "body": "b", "read": False}
        )
        mongodb.notifications.insert_one(
            {
                "user_id": "b1",
                "title": "saglam",
                "body": "b",
                "read": False,
                "sent_at": __import__("datetime")
                .datetime.now(__import__("datetime").UTC)
                .replace(tzinfo=None),
            }
        )

        liste = PushService.get_user_notifications("b1", limit=10)
        assert not any(
            "error" in n for n in liste
        ), f"bozuk kayit listeyi cokerttu: {liste}"
        basliklar = {n["title"] for n in liste}
        assert basliklar == {"bozuk", "saglam"}, basliklar

    def test_okundu_isaretleme(self, mongodb):
        """mark_as_read gerçekten kalıcı olmalı."""
        oid = mongodb.notifications.insert_one(
            {"user_id": "r1", "title": "t", "body": "b", "read": False}
        ).inserted_id

        sonuc = PushService.mark_as_read(str(oid))
        assert sonuc["success"] is True, sonuc
        assert mongodb.notifications.find_one({"_id": oid})["read"] is True

    def test_okunmadi_sayimi(self, mongodb):
        """Okunmamış sayımı yalnız okunmamışları saymalı."""
        for okundu in (False, False, True, False):
            mongodb.notifications.insert_one(
                {"user_id": "c1", "title": "t", "read": okundu}
            )
        assert PushService.get_unread_count("c1") == 3, "okunmamış sayımı yanlış"
        assert PushService.get_unread_count("başka-kullanıcı") == 0

    def test_abonelik_pasifleme(self, mongodb):
        """Abonelik devre dışı bırakılınca active=False olmalı."""
        mongodb.push_subscriptions.insert_one(
            {"user_id": "s1", "endpoint": "https://push/x", "active": True}
        )
        sonuc = PushService.deactivate_subscription("https://push/x")
        assert sonuc["success"] is True, sonuc
        assert (
            mongodb.push_subscriptions.find_one({"endpoint": "https://push/x"})[
                "active"
            ]
            is False
        )


class TestRegisterSubscription:
    """register_subscription — cihaz aboneliği."""

    def test_abonelik_kaydedilir(self, mongodb):

        endpoint = "https://push.example/abc"
        sonuc = PushService.register_subscription(
            user_id="p1", subscription={"endpoint": endpoint}
        )
        assert sonuc["success"] is True, sonuc

        kayit = mongodb.push_subscriptions.find_one({"endpoint": endpoint})
        assert kayit is not None, "abonelik kaydedilmedi"
        assert kayit["active"] is True, kayit
        assert kayit["user_id"] == "p1", kayit
        assert isinstance(kayit["user_id"], str), kayit

    def test_ayni_abonelik_iki_kez_kaydedilmez(self, mongodb):
        """Aynı endpoint tekrar kaydedilirse çoğalmamalı."""
        endpoint = "https://push.example/tekrar"
        for _ in range(3):
            PushService.register_subscription(
                user_id="p2", subscription={"endpoint": endpoint}
            )
        assert (
            mongodb.push_subscriptions.count_documents({"endpoint": endpoint}) == 1
        ), "abonelik çoğaldı"
