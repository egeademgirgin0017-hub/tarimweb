"""Opsiyonel LLM tabanli niyet yonlendiricisi.

Bu modul yalnizca sunucu tarafinda yapilandirildiginda devreye girer
(``AI_LLM_ENABLED=true`` + ``AI_LLM_API_KEY`` + ``AI_LLM_MODEL``).
Model yalnizca allowlist'teki bir araci ve parametrelerini *secer*; hicbir
ciktisi kod/sorgu olarak calistirilmaz. Secim ardindan cagiran katman
(:class:`ai.services.chat_assistant.AssistantService`) araci ve parametreleri
yeniden dogrular, sahiplik kontrolleri aracin kendi icinde yapilir.

Guvenlik notlari:
- API anahtari yalnizca ``Authorization`` basliginda kullanilir; loglanmaz,
  sohbet gecmisine veya istemciye gonderilmez.
- Istek/yanit boyutu ve zaman asimi sinirlidir; otomatik tekrar denenmez.
- Hata/timeout durumunda ``None`` doner ve deterministik kural tabanli
  yonlendirme devreye girer.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import requests

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT = 8.0
MAX_TIMEOUT = 20.0
MAX_MESSAGE_CHARS = 2000
MAX_RESPONSE_BYTES = 200_000
MAX_TOKENS = 500

_TRUTHY = {"1", "true", "yes", "on"}

_READ_CHUNK_BYTES = 8192
MAX_ERROR_BODY_BYTES = 4096


def _declared_content_length_exceeds(response: requests.Response) -> bool:
    """Gecerli ve limit ustu bir Content-Length varsa erkenden reddet.

    Eksik veya sayisal olmayan baslik guvenilmez sayilir; bu durumda karar
    gercek parca okumasina birakilir.
    """
    raw = response.headers.get("Content-Length")
    if raw is None:
        return False
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return False
    return value > MAX_RESPONSE_BYTES


def _read_limited(
    response: requests.Response, limit: int = MAX_RESPONSE_BYTES
) -> bytes | None:
    """Yaniti parca parca oku; ``limit`` asilirsa hemen ``None`` don.

    Butun govde bellekte biriktirilmez: limit asildigi anda okuma durur ve
    cagiran katman (``with``) baglantiyi kapatir.
    """
    body = bytearray()
    for chunk in response.iter_content(chunk_size=_READ_CHUNK_BYTES):
        if not chunk:
            continue
        body.extend(chunk)
        if len(body) > limit:
            return None
    return bytes(body)


def _enabled() -> bool:
    return str(os.getenv("AI_LLM_ENABLED", "")).strip().lower() in _TRUTHY


def is_configured() -> bool:
    """LLM yonlendiricisi icin gerekli sunucu tarafi ayarlar var mi?"""
    return bool(
        _enabled()
        and os.getenv("AI_LLM_API_KEY", "").strip()
        and os.getenv("AI_LLM_MODEL", "").strip()
    )


def _timeout() -> float:
    try:
        value = float(os.getenv("AI_LLM_TIMEOUT", DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    return min(max(value, 1.0), MAX_TIMEOUT)


def _endpoint() -> str:
    base = (os.getenv("AI_LLM_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def _tool_schema(tools: list[Any]) -> list[dict[str, Any]]:
    schema = []
    for tool in tools:
        schema.append(
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            }
        )
    return schema


def _system_prompt(tools: list[Any]) -> str:
    return (
        "Sen TOPRAK tarim platformunun arac yonlendiricisisin. "
        "Kullanicinin mesajina en uygun TEK araci sec. "
        "Baska arac uyduramaz, parametre uyduramazsin. "
        "Kullanici kimligi (user_id/uid/owner_id) parametresi gonderme; "
        "kimlik sunucuda belirlenir. Emin degilsen tool degerini null yap. "
        "Yalnizca su JSON semasinda yanit ver: "
        '{"tool": "<arac_adi>"|null, "params": {}}. '
        "Kullanilabilir araclar: " + json.dumps(_tool_schema(tools), ensure_ascii=False)
    )


def _extract_json(content: Any) -> dict[str, Any] | None:
    if not isinstance(content, str):
        return None
    text = content.strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except (TypeError, ValueError):
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except (TypeError, ValueError):
        return None


def select_tool(
    user: dict[str, Any], message: str, tools: list[Any]
) -> dict[str, Any] | None:
    """LLM'den arac secimi ister; herhangi bir hata/gecersizlikte None doner."""
    if not is_configured() or not tools:
        return None
    text = (message or "").strip()
    if not text:
        return None
    text = text[:MAX_MESSAGE_CHARS]

    payload = {
        "model": os.getenv("AI_LLM_MODEL", "").strip(),
        "messages": [
            {"role": "system", "content": _system_prompt(tools)},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
    }
    try:
        with requests.post(
            _endpoint(),
            headers={
                "Authorization": "Bearer " + os.getenv("AI_LLM_API_KEY", "").strip(),
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=_timeout(),
            stream=True,
        ) as response:
            if response.status_code != 200:
                # Hata govdesi okunmaz/loglanmaz; yalnizca sinirli miktarda
                # tuketilip baglanti kapatilir (sir sizdirilmaz).
                _read_limited(response, MAX_ERROR_BODY_BYTES)
                logger.warning(
                    "LLM yonlendirme basarisiz: status=%s", response.status_code
                )
                return None
            if _declared_content_length_exceeds(response):
                logger.warning("LLM yaniti boyut siniri asiyor: status=200")
                return None
            body_bytes = _read_limited(response)
            if body_bytes is None:
                logger.warning("LLM yaniti boyut siniri asiyor: status=200")
                return None
            body = json.loads(body_bytes)
            content = body["choices"][0]["message"]["content"]
            selection = _extract_json(content)
    except (requests.RequestException, TimeoutError) as exc:
        logger.warning("LLM yonlendirme hatasi: %s", type(exc).__name__)
        return None
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        logger.warning("LLM yaniti beklenmeyen bicimde: %s", type(exc).__name__)
        return None

    if not selection or selection.get("tool") is None:
        return None
    if not isinstance(selection.get("tool"), str):
        return None
    raw_params = selection.get("params")
    if raw_params is None:
        params: dict[str, Any] = {}
    elif isinstance(raw_params, dict):
        params = raw_params
    else:
        return None
    return {"tool": selection["tool"], "params": params}
