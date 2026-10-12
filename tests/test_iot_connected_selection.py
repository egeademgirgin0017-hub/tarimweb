# -*- coding: utf-8 -*-
"""select_connected_method + is_usable_state dal kapsamı testleri (§4.1, §4.2).

Mevcut test_iot_comms.py yalnızca `select_best_method` (yöntem mevcut mu?)
listesini kapsıyordu. `select_connected_method` — her yöntemin GERÇEK
ConnectionState'ine bakıp veri taşıyabilen yöntemi seçen üretim yolu —
hiç test edilmemişti. Bu dosya 0% olan dalları kapatır:

- öncelik listesinde LOCAL_STORAGE atlanır (satır 142)
- CONNECTED seçilir (satır 144-149)
- DEGRADED de taşınabilir sayılır (satır 144-149)
- öncelikte olmayan ama durumu iyi yöntem fallback ile seçilir (satır 152-160)
- fallback döngüsünde LOCAL_STORAGE atlanır (satır 153)
- hiçbir yöntem kullanılamazsa LOCAL_STORAGE (satır 162-167)
- is_usable_state: CONNECTED/DEGRADED True, diğer 6 durum False
"""

from unittest.mock import patch

import pytest

from app.iot.comms_manager import CommunicationManager
from app.iot.models import CommunicationMethod
from app.iot.models import ConnectionState


class TestSelectConnectedMethod:
    """select_connected_method dalları."""

    @patch("app.iot.comms_manager.db")
    def test_priority_list_skips_local_storage(self, mock_db):
        """Öncelik listesindeki LOCAL_STORAGE atlanır, kullanılabilir olsa bile.

        LOCAL_STORAGE bir "son çaredir"; veri taşıyabilen bir yöntem varken
        öncelik sırasının başından seçilmemelidir.
        """
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.LOCAL_STORAGE,
                CommunicationMethod.WIFI,
            ]
        }
        states = {
            CommunicationMethod.LOCAL_STORAGE: ConnectionState.CONNECTED,
            CommunicationMethod.WIFI: ConnectionState.CONNECTED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.WIFI

    @patch("app.iot.comms_manager.db")
    def test_connected_selected_from_priority(self, mock_db):
        """Bağlı yöntem öncelik sırasından seçilir."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.CONNECTED,
            CommunicationMethod.GSM: ConnectionState.CONNECTED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.WIFI

    @patch("app.iot.comms_manager.db")
    def test_degraded_is_usable(self, mock_db):
        """DEGRADED de veri taşıyabilir sayılır (§4.2)."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
            CommunicationMethod.GSM: ConnectionState.DEGRADED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.GSM

    @patch("app.iot.comms_manager.db")
    def test_unusable_states_skipped_in_priority(self, mock_db):
        """Öncelikteki taşıyamayan durumlar (AUTH_FAILED/RATE_LIMITED vb.) atlanır."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.AUTHENTICATION_FAILED,
            CommunicationMethod.GSM: ConnectionState.RATE_LIMITED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.LOCAL_STORAGE

    @patch("app.iot.comms_manager.db")
    def test_fallback_to_method_not_in_priority(self, mock_db):
        """Tercih listesinde olmayan ama durumu iyi yöntem fallback ile seçilir."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
            CommunicationMethod.GSM: ConnectionState.DISCONNECTED,
            CommunicationMethod.LORA: ConnectionState.CONNECTED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.LORA

    @patch("app.iot.comms_manager.db")
    def test_fallback_skips_local_storage(self, mock_db):
        """Fallback döngüsü de LOCAL_STORAGE'ı atlar (satır 153)."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [CommunicationMethod.WIFI]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
            CommunicationMethod.LOCAL_STORAGE: ConnectionState.CONNECTED,
            CommunicationMethod.LORA: ConnectionState.CONNECTED,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        # LOCAL_STORAGE atlandığı için LORA seçilir, asla LOCAL_STORAGE değil
        # (son çare sadece hiç usable kalmadığında döner).
        assert selected == CommunicationMethod.LORA

    @patch("app.iot.comms_manager.db")
    def test_all_unusable_returns_local_storage(self, mock_db):
        """Hiçbir yöntem taşıyamıyorsa LOCAL_STORAGE (kuyrukta beklet)."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [
                CommunicationMethod.WIFI,
                CommunicationMethod.GSM,
            ]
        }
        states = {
            CommunicationMethod.WIFI: ConnectionState.DISCONNECTED,
            CommunicationMethod.GSM: ConnectionState.MODEM_ERROR,
            CommunicationMethod.LORA: ConnectionState.CONNECTING,
        }
        selected = CommunicationManager.select_connected_method("device_001", states)
        assert selected == CommunicationMethod.LOCAL_STORAGE

    @patch("app.iot.comms_manager.db")
    def test_empty_states_returns_local_storage(self, mock_db):
        """Boş durum haritası güvenli tarafta: LOCAL_STORAGE."""
        mock_db.communication_config.find_one.return_value = {
            "priority_order": [CommunicationMethod.WIFI]
        }
        selected = CommunicationManager.select_connected_method("device_001", {})
        assert selected == CommunicationMethod.LOCAL_STORAGE


class TestIsUsableState:
    """is_usable_state: §4.2 kuralının tam matrisi (2 True / 6 False)."""

    @pytest.mark.parametrize(
        "state",
        [ConnectionState.CONNECTED, ConnectionState.DEGRADED],
        ids=["connected", "degraded"],
    )
    def test_usable(self, state):
        assert CommunicationManager.is_usable_state(state) is True

    @pytest.mark.parametrize(
        "state",
        [
            ConnectionState.CONNECTING,
            ConnectionState.DISCONNECTED,
            ConnectionState.AUTHENTICATION_FAILED,
            ConnectionState.MODEM_ERROR,
            ConnectionState.RATE_LIMITED,
            ConnectionState.UNKNOWN,
        ],
        ids=[
            "connecting",
            "disconnected",
            "auth_failed",
            "modem_error",
            "rate_limited",
            "unknown",
        ],
    )
    def test_not_usable(self, state):
        assert CommunicationManager.is_usable_state(state) is False
