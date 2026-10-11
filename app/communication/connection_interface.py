"""TOPRAK - Bağlantı sözleşmeleri (interface).

Her haberleşme yönteminin ortak arayüzünü tanımlar:

    is_available() -> bool
        Donanıma ve yapılandırmaya göre yöntemin kullanılıp kullanılmayacağını
        söyler. Gerçek donanım yokken testlerde sahte (sabit) implementasyonlar
        kullanılabilir; ancak üretimde sahte başarı dönmemelidir (§21).

    get_connection_state() -> ConnectionState
        Mevcut bağlantı durumunu döndürür.

    send(data: bytes, timeout: float) -> SendResult
        Veriyi gönderir. Ekutsuz/hatalı gönderimlerde hata döndürür; mesajın
        kuyruğa alınması gibi bir işlem asla yapmaz. Bu, yalnızca muhafaza alanı.

    request_ack(message_id: str, timeout: float) -> bool
        Alındı onayı ister. Modem desteği yoksa False döndürebilir.

    get_capabilities() -> Dict[str, Any]
        Yöntemin gerçek yeteneklerini döndürür. Örn: {max_payload: 242, supports_ack: False, ...}
"""

from __future__ import annotations

from abc import ABC
from abc import abstractmethod
from enum import Enum
from typing import Any
from typing import Dict
from typing import Optional

from app.iot.models import ConnectionState


class SendResult(Enum):
    SUCCESS = "success"
    TEMPORARY_FAILURE = "temporary_failure"
    PERMANENT_FAILURE = "permanent_failure"
    NO_DESTINATION = "no_destination"


class ConnectionInterface(ABC):
    """Haberleşme yönteminin temel sözleşmesi (§21)."""

    @abstractmethod
    def is_available(self) -> bool:
        """Yöntem kullanılıyor mu, donanıma sahip mi?"""

    @abstractmethod
    def get_connection_state(self) -> ConnectionState:
        """Bağlantı durumunu döndür."""

    @abstractmethod
    def send(self, data: bytes, timeout: float) -> SendResult:
        """Veriyi gönder; hatayı ortada bırak."""

    @abstractmethod
    def request_ack(self, message_id: str, timeout: float) -> bool:
        """Alındı onayı ister; desteklenmiyorsa False."""

    @abstractmethod
    def get_capabilities(self) -> Dict[str, Any]:
        """Gerçek yeteneklerini döndür."""

    def get_last_response(self) -> Optional[Dict[str, Any]]:
        """Son `send()` çağrısında sunucudan alınan yanıtı döndürür.

        Sunucu tarafı mesaj-bazlı kabul yanıtı (`results[]`, §13.1) taşıyan
        adaptörler (gerçek HTTP/MQTT) bunu doldurur; istemci kuyruktan hangi
        mesajları çıkaracağını kesin bilir (kısmi başarı — Senaryo E).

        Desteklenmeyen / mock adaptörlerde `None` döner. Bu durumda çağıran
        yanıtı doğrulayamaz ve güvenli tarafta kalıp hiçbir mesajı kabul
        saymamalıdır (§10.2). Varsayılan uygulama geriye dönük uyumluluk için
        `None` döndürür; somut adaptörler gerekirse override eder.
        """
        return None
