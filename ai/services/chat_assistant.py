"""Kural tabanli, allowlist destekli AI sohbet asistani.

Niyet tespiti deterministiktir ve yalnizca
:mod:`ai.services.assistant_tools` icindeki araclara yonlendirme yapar.
Opsiyonel LLM yalnizca sunucu tarafinda yapilandirildiysa devreye girer;
model yalnizca arac/parametre *secer*, ciktisi kod/sorgu olarak calistirilmaz.
LLM yoksa, hata verirse veya gecersiz secim yaparsa deterministik kurallar
devreye girer.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from ai.services.assistant_tools import TOOLS
from ai.services.assistant_tools import ToolError
from ai.services.assistant_tools import _fold
from ai.services.assistant_tools import _user_id_values
from ai.services.assistant_tools import available_tools
from ai.services.assistant_tools import consume_confirmation
from ai.services.assistant_tools import create_confirmation
from ai.services.assistant_tools import execute_tool
from ai.services.assistant_tools import resolve_tool
from ai.services.assistant_tools import validate_params

logger = logging.getLogger(__name__)

_OBJECT_ID_RE = re.compile(r"\b[0-9a-fA-F]{24}\b")
_STATUS_RE = re.compile(
    r"\b(active|inactive|offline|online|maintenance|bakim|bakım)\b", re.IGNORECASE
)
_MUTATION_VERB_RE = re.compile(
    r"\b(ayarla|ayar|degistir|değiştir|guncelle|güncelle|yap|olsun|al|ac|aç|kapat)\b",
    re.IGNORECASE,
)

_STATUS_NORMALIZE = {
    "bakim": "maintenance",
    "bakım": "maintenance",
}

# Yalnizca gercek yardim/navigasyon niyetleri; tek basina "nasil" sorusu
# veri sorgusunu golgeleyebiliyordu.
_HELP_HINTS = (
    "ne yapabilirim",
    "nasil kullan",
    "nasıl kullan",
    "hangi sayfa",
    "hangi sayfalar",
    "sayfalar",
    "sayfa",
    "menu",
    "menü",
    "yardim",
    "yardım",
    "nerede",
    "nasil giderim",
    "nasıl giderim",
)

_HELP_TOPICS = {
    "sulama": "sulama",
    "cihaz": "cihazlar",
    "sensor": "cihazlar",
    "sensör": "cihazlar",
    "tarla": "tarlalar",
    "parsel": "parseller",
    "ekim": "ekim",
    "urun": "ekim",
    "ürün": "ekim",
    "bildirim": "bildirimler",
    "uyari": "bildirimler",
    "uyarı": "bildirimler",
    "harita": "harita",
    "karsilastir": "karsilastirma",
    "karşılaştır": "karsilastirma",
    "ayar": "ayarlar",
    "toprak": "toprak",
    "gubre": "gubre",
    "gübre": "gubre",
    "hasat": "hasat",
    "donusum": "donusum",
    "dönüşüm": "donusum",
    "dongusu": "donusum",
    "döngüsü": "donusum",
    "rotasyon": "donusum",
    "rapor": "raporlar",
    "raporlama": "raporlar",
    "disa aktar": "raporlar",
    "dışa aktar": "raporlar",
}

_SENSOR_READING_WORDS = (
    "okuma",
    "okumalar",
    "olcum",
    "ölçüm",
    "son deger",
    "son değer",
    "veri",
)
_SENSOR_STATS_WORDS = (
    "istatistik",
    "ortalama",
    "avg",
    "min",
    "max",
    "ozet",
    "özet",
)

_GENERAL_REPLY = (
    "Merhaba! TOPRAK AI Asistani olarak hesabinizdaki verilerle yardimci "
    "olabilirim. Ornekler:\n"
    "- 'bugun tarlalarinin durumu nasil' / 'genel ozet'\n"
    "- 'cihazlarimi goster' / 'son olcumlerim'\n"
    "- 'son bir haftada en cok hangi cihaz uyari verdi'\n"
    "- 'misir kayitlarimi listele' / 'parsellerim'\n"
    "- 'sulama kararlarim' / 'sulama gecmisim' / 'sulama planlarim'\n"
    "- 'okunmamis bildirimlerim'\n"
    "- 'haritada neler var' / 'iki cihazi karsilastir <id1> <id2>'\n"
    "- 'tercihlerim' / 'uyari esiklerim'\n"
    "- 'cihazi bakima al' (onay ister)\n"
    "- 'sulama sayfasinda ne yapabilirim?'\n"
    "- 'toprak analizi nasil kullanilir' / 'rapor nasil indirilir'\n\n"
    "Yalnizca sizin erisebileceginiz verileri getiririm; veri degistiren "
    "islemler icin acik onayiniz gerekir."
)


class AssistantService:
    """Sohbet isteklerini allowlist'teki araclara yonlendirir."""

    # ── Public API ────────────────────────────────────────────────────

    def respond(
        self,
        user: dict[str, Any],
        message: str,
        tool: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        if tool:
            return self._route_tool(user, tool, params)

        detected = self._detect(user, message)
        if detected is None:
            detected = self._llm_detect(user, message)
        if detected is None:
            return self._plain_reply(_GENERAL_REPLY)
        name, detected_params = detected

        if name == "__need_device__":
            return self._need_device_reply(user)
        if name == "__need_crop__":
            return self._plain_reply(
                "Ekim kaydi olusturmak icin urun adini belirtin. "
                "Ornek: 'bugday ekim kaydi ekle'. Islem onayinizdan sonra uygulanir."
            )
        if name == "__need_two_devices__":
            return self._plain_reply(
                "Karsilastirma icin iki farkli cihaz kimligi gerekir. "
                "Ornek: 'iki cihazi karsilastir <cihaz1_id> <cihaz2_id>'."
            )
        if name == "__need_crop_record__":
            return self._plain_reply(
                "Silmek istediginiz ekim kaydinin kimligini belirtin. "
                "Onay olmadan hicbir kayit silinmez."
            )
        if name == "__need_valve__":
            return self._route_tool(user, "list_valves", {})
        if name == "__need_schedule__":
            return self._route_tool(user, "list_schedules", {})
        return self._route_tool(user, name, detected_params)

    def execute_confirmed(self, user: dict[str, Any], token: str) -> dict[str, Any]:
        """Kullanicinin kendi onay tokeni ile bekleyen islemi calistirir."""
        doc = consume_confirmation(str(user["_id"]), token)
        tool_name = doc.get("tool")
        tool = TOOLS.get(tool_name) if isinstance(tool_name, str) else None
        if not tool:
            # Onay kaydi bozulmussa islem yapilmaz.
            raise ToolError("Onaylanan islem artik gecerli degil", 400)

        # Savunma katmani: rol ve parametreler calistirma aninda yeniden kontrol.
        if tool.required_role and user.get("role", "user") != tool.required_role:
            raise ToolError("Bu islem icin yetkiniz yok", 403)
        params = doc.get("params") or {}
        validate_params(tool, params)

        result = execute_tool(tool, params, user)
        logger.info(
            "AI onayli islem calistirildi: tool=%s user=%s",
            tool.name,
            str(user.get("_id")),
        )
        return {
            "tool": tool.name,
            "data": result.get("data"),
            "reply": result.get("summary", "Islem tamamlandi."),
            "requires_confirmation": False,
        }

    # ── Yonlendirme ───────────────────────────────────────────────────

    def _route_tool(
        self, user: dict[str, Any], name: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        tool = resolve_tool(name, params, user)

        if tool.requires_confirmation:
            summary = (
                tool.preview(user, params)
                if tool.preview
                else "Bu islem onay gerektiriyor."
            )
            token = create_confirmation(str(user["_id"]), tool, params, summary)
            return {
                "tool": tool.name,
                "data": None,
                "reply": (
                    "Bu islem veri degistirecek ve onayiniz gerekiyor:\n"
                    f"{summary}\n"
                    "Geri alinamayacak islemlerde bu adim son sansinizdir. "
                    "Onayliyorsaniz 'Onayla' butonunu kullanin."
                ),
                "requires_confirmation": True,
                "confirmation": {
                    "token": token,
                    "tool": tool.name,
                    "summary": summary,
                    "params": params,
                },
            }

        result = execute_tool(tool, params, user)
        return {
            "tool": tool.name,
            "data": result.get("data"),
            "reply": result.get("summary", "Sonuc alindi."),
            "requires_confirmation": False,
        }

    def _plain_reply(self, text: str) -> dict[str, Any]:
        return {
            "tool": None,
            "data": None,
            "reply": text,
            "requires_confirmation": False,
        }

    def _need_device_reply(self, user: dict[str, Any]) -> dict[str, Any]:
        result = self._route_tool(user, "device_status", {})
        reply = (
            "Hangi cihaz icin islem yapmak istediginizi cihaz kimligiyle belirtin.\n"
            + result.get("reply", "")
        )
        return {
            "tool": "device_status",
            "data": result.get("data"),
            "reply": reply,
            "requires_confirmation": False,
        }

    # ── Opsiyonel LLM yonlendirmesi ───────────────────────────────────

    def _llm_detect(
        self, user: dict[str, Any], message: str
    ) -> tuple[str, dict[str, Any]] | None:
        """LLM varsa arac sec; gecersiz secim/hata durumunda None don."""
        try:
            from ai.services import llm_router

            if not llm_router.is_configured():
                return None
            selection = llm_router.select_tool(user, message, available_tools(user))
            if not selection:
                return None
            name = selection.get("tool")
            if not isinstance(name, str) or not name:
                return None
            params = selection.get("params") or {}
            # Arac/parametre/rol dogrulamasi burada; sahiplik arac icinde.
            resolve_tool(name, params, user)
            return name, params
        except ToolError:
            # Model registry disi arac veya gecersiz parametre secti.
            return None
        except (
            ImportError,
            AttributeError,
            TypeError,
            ValueError,
            KeyError,
            RuntimeError,
            OSError,
        ):
            # Eksik yapilandirma/bozuk secim/saglayici hatasi: kurallara don.
            logger.warning("LLM yonlendirmesi atlandi (kontrollu)")
            return None

    # ── Niyet tespiti ─────────────────────────────────────────────────

    def _detect(
        self, user: dict[str, Any], message: str
    ) -> tuple[str, dict[str, Any]] | None:
        text = _fold(message)
        if not text:
            return None

        device_id = self._extract_id(message)
        object_ids = _OBJECT_ID_RE.findall(message or "")

        # Yardim/navigasyon sorulari her zaman bilgi amaclidir.
        if any(hint in text for hint in _HELP_HINTS):
            matches = [
                (len(_fold(word)), page)
                for word, page in _HELP_TOPICS.items()
                if _fold(word) in text
            ]
            topic = max(matches, key=lambda item: item[0])[1] if matches else None
            return ("system_help", {"topic": topic} if topic else {})

        # Rapor indirme/disa aktarma sorusu dogrudan yardim sayfasina gider.
        if "rapor" in text and any(
            word in text
            for word in ("indir", "disa aktar", "excel", "pdf", "nasil", "nerede")
        ):
            return ("system_help", {"topic": "raporlar"})

        # Uyari ozeti: "son bir haftada en cok hangi cihaz uyari verdi"
        if any(word in text for word in ("uyari", "alert")) and any(
            marker in text
            for marker in ("en cok", "hangi cihaz", "son bir hafta", "son 7", "hafta")
        ):
            days = 7
            match = re.search(r"son\s+(\d{1,2})\s*g(u|ü)n", text)
            if match:
                days = min(max(int(match.group(1)), 1), 30)
            elif "ay" in text:
                days = 30
            return ("alert_summary", {"days": days})

        # Genel durum ozeti, varlik listelerinden once gelmeli:
        # "bugun tarlalarinin durumu nasil" -> dashboard_summary.
        if any(
            word in text for word in ("dashboard", "panel", "genel durum", "genel ozet")
        ):
            return ("dashboard_summary", {})
        if ("bugun" in text or "tarlalarin durumu" in text) and any(
            word in text for word in ("durum", "ozet", "nasil")
        ):
            return ("dashboard_summary", {})

        # Mutating: cihaz durumunu degistir ("bu cihazi bakima al").
        status_match = _STATUS_RE.search(text)
        has_device_word = any(word in text for word in ("cihaz", "sensor", "sensör"))
        if (
            has_device_word
            and (status_match or "bakim" in text)
            and _MUTATION_VERB_RE.search(text)
        ):
            status = status_match.group(1).casefold() if status_match else "maintenance"
            if "bakim" in text:
                status = "maintenance"
            status = _STATUS_NORMALIZE.get(status, status)
            target = device_id or self._resolve_device_by_text(user, message)
            if not target:
                return ("__need_device__", {})
            return ("set_device_status", {"device_id": target, "status": status})

        # Mutating: tum bildirimleri okundu isaretle.
        if any(word in text for word in ("bildirim", "bildiri", "uyari")):
            wants_read = any(
                word in text
                for word in ("okundu", "okunmus", "read-all", "hepsini oku")
            )
            if wants_read and _MUTATION_VERB_RE.search(text):
                if device_id and any(word in text for word in ("bildirim", "bildiri")):
                    return (
                        "mark_notification_read",
                        {"notification_id": device_id, "read": True},
                    )
                return ("mark_all_notifications_read", {})

        # Mutating: ekim kaydi sil (yalniz acik kimlikle).
        if any(word in text for word in ("ekim", "urun", "ürün", "ekin")) and any(
            word in text for word in ("sil", "kaldir", "kaldır")
        ):
            if object_ids:
                return ("delete_crop", {"crop_id": object_ids[0]})
            return ("__need_crop_record__", {})

        # Mutating: vana ac/kapat.
        if "vana" in text and _MUTATION_VERB_RE.search(text):
            valve_id = device_id
            if not valve_id:
                valve_id = self._resolve_valve_by_text(user, message)
            if not valve_id:
                return ("__need_valve__", {})
            status = "açık" if any(w in text for w in ("ac", "aç")) else "kapalı"
            if any(w in text for w in ("kapat", "kapa")):
                status = "kapalı"
            return ("set_valve_status", {"valve_id": valve_id, "status": status})

        # Mutating: sulama plani baslat/durdur/duraklat/devam.
        if any(word in text for word in ("sulama plani", "sulama planı", "plan")):
            action = None
            if any(
                word in text for word in ("baslat", "başlat", "calistir", "çalıştır")
            ):
                action = "start"
            elif any(word in text for word in ("durdur", "stop")):
                action = "stop"
            elif any(word in text for word in ("duraklat", "pause")):
                action = "pause"
            elif any(word in text for word in ("devam", "resume")):
                action = "resume"
            if action and _MUTATION_VERB_RE.search(text):
                if not device_id:
                    return ("__need_schedule__", {})
                return (
                    "set_schedule_status",
                    {"schedule_id": device_id, "action": action},
                )

        # Mutating: ekim kaydi olustur ("bugday ekim kaydi ekle").
        crop_match = re.search(
            r"^(.{2,60}?)\s+(?:icin\s+|için\s+)?(?:ekin|ekim|urun|ürün)\s+"
            r"(?:kaydi|kaydı|kayit|kayıt)?\s*(?:ekle|olustur|oluştur|kaydet)",
            text,
        )
        if crop_match:
            name = crop_match.group(1).strip(" .,!?:;")
            if not name:
                return ("__need_crop__", {})
            return ("create_crop", {"crop_name": name[:100]})
        if re.search(
            r"\b(ekin|ekim|urun|ürün)\b.*\b(ekle|olustur|oluştur|kaydet)\b", text
        ):
            return ("__need_crop__", {})

        # Admin arac yalnizca acikca istenirse denenir; rol kontrolu registry'de.
        if "admin" in text or "platform istatistik" in text or "tum kullanici" in text:
            return ("admin_platform_stats", {})

        # Karsilastirma iki kimlik ister.
        if any(word in text for word in ("karsilastir", "compare")):
            if len(object_ids) >= 2:
                return (
                    "compare_devices",
                    {"device_a": object_ids[0], "device_b": object_ids[1]},
                )
            return ("__need_two_devices__", {})

        # Bildirim listesi.
        if any(word in text for word in ("bildirim", "bildiri", "uyari", "alert")):
            unread = any(
                word in text
                for word in ("okunmamis", "okunmadi", "unread", "okunmayan")
            )
            return ("list_notifications", {"unread_only": True} if unread else {})

        # Tercih ve esikler.
        if any(word in text for word in ("esik", "esikler", "threshold")):
            return ("get_thresholds", {})
        if any(word in text for word in ("tercih", "bildirim ayar", "ayarlarim")):
            return ("get_preferences", {})

        # Harita.
        if any(word in text for word in ("harita", "konum")):
            return ("map_summary", {})

        # Vana / sulama planlari (okuma).
        if "vana" in text or "valf" in text:
            return ("list_valves", {})
        if any(word in text for word in ("sulama plan", "sulama program", "planlarim")):
            return ("list_schedules", {})

        # Sulama karar/gecmis.
        if any(word in text for word in ("sulama", "sulad", "sulan")):
            if any(word in text for word in ("gecmis", "karar", "history")):
                if device_id:
                    return ("irrigation_history", {"field_id": device_id})
                return ("irrigation_history", {})
            if device_id:
                return ("irrigation_latest", {"field_id": device_id})
            return ("irrigation_latest", {})

        # Sensor okumalari/istatistikleri.
        if any(
            word in text
            for word in (
                "sensor",
                "sensör",
                "sicaklik",
                "nem",
                "olcum",
                "okuma",
                "reading",
            )
        ):
            if device_id:
                if any(word in text for word in _SENSOR_READING_WORDS) and not any(
                    word in text for word in _SENSOR_STATS_WORDS
                ):
                    return ("device_readings", {"device_id": device_id})
                return ("device_stats", {"device_id": device_id})
            return ("device_status", {})

        # Cihaz.
        if any(word in text for word in ("cihaz", "batarya", "pil", "durum")):
            if device_id:
                return ("device_status", {"device_id": device_id})
            return ("device_status", {})

        # Tarla/parsel.
        if "parsel" in text:
            return ("list_fields", {})
        if any(word in text for word in ("tarla", "ciftlik", "çiftlik", "arazi")):
            return ("list_farms", {})

        # Ekim/urun listesi + Turkce arama terimi.
        if any(
            word in text
            for word in ("ekin", "ekim", "urun", "ürün", "hasat", "kayit", "kayıt")
        ):
            search = self._extract_crop_search(text)
            return ("list_crops", {"search": search} if search else {})

        if any(word in text for word in ("merhaba", "selam", "tesekkur", "sagol")):
            return None

        return None

    # ── Metinden kayit/cihaz cozumleme ────────────────────────────────

    @staticmethod
    def _extract_id(message: str) -> str | None:
        match = _OBJECT_ID_RE.search(message or "")
        return match.group(0) if match else None

    @staticmethod
    def _extract_crop_search(text: str) -> str | None:
        match = re.search(
            r"^(.{2,50}?)\s+(?:kayitlarimi|kayıtlarımı|kayitlarim|kayıtlarım|"
            r"urunlerimi|ürünlerimi|ekimlerimi|ekimlerim|kayitlarini|kayıtlarını)",
            text,
        )
        if match:
            value = match.group(1).strip(" .,!?:;")
            if value and value not in ("tum", "bana", "benim"):
                return value
        return None

    @staticmethod
    def _resolve_device_by_text(user: dict[str, Any], message: str) -> str | None:
        from app.database import db

        folded = _fold(message)
        matches: list[str] = []
        query = {"user_id": {"$in": _user_id_values(str(user["_id"]))}}
        for device in db.devices.find(query):
            name = _fold(device.get("device_name"))
            if len(name) >= 3 and name in folded:
                matches.append(str(device["_id"]))
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _resolve_valve_by_text(user: dict[str, Any], message: str) -> str | None:
        from app.database import db

        folded = _fold(message)
        matches: list[str] = []
        query = {"user_id": {"$in": _user_id_values(str(user["_id"]))}}
        for valve in db.irrigation.find(query):
            name = _fold(valve.get("name"))
            if len(name) >= 3 and name in folded:
                matches.append(str(valve["_id"]))
        return matches[0] if len(matches) == 1 else None
