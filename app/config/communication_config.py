"""TOPRAK - Haberlesme yapilandirma ayarlari (config/communication_config.py).

Gonderim araligi, kritical kontrol araligi, toplu gonderen araligi,
baglanti tercih sırasi, baglanti kontrol zaman aşımı, yeniden deneme
politikası, toplu gönderim boyutu, kuyruk kapasitesi, kritik olay
önceligi, LoRa sürücüsü etkinliği, hücresel modemin etkinliği,
uydu modemin etkinliği, sunucu adresi, cihaz kimlik bilgileri,
TLS ayarları, günlükleme seviyesi.

Örnek değerler; ancak mevcut .env, Python yapilandirma dosyalari
ve ESP-IDF yapilandirmasıyla uyumlu hale getirilmelidir.
"""

from __future__ import annotations

import os
from typing import Any
from typing import Dict
from typing import List

DEFAULT_CONFIG: Dict[str, Any] = {
    # Ölçüm ve zamanlama
    "sensor_read_interval_seconds": 1,
    "critical_check_interval_seconds": 10,
    "normal_record_interval_seconds": 3600,
    "bulk_send_interval_seconds": 60,
    "critical_retry_interval_seconds": 5,
    "connection_check_interval_seconds": 15,
    # Paket boyutu
    "max_records_per_batch": 100,
    "max_batch_size_bytes": 50_000,
    # Yöntem tercih sırası
    "default_priority_order": [
        "wifi",
        "gsm",
        "lora",
        "satellite",
        "local_storage",
    ],
    # Bağlantı
    "connection_timeout_seconds": 30,
    "connect_timeout_seconds": 10,
    "max_retry_attempts": 8,
    "max_retry_delay_seconds": 300,
    # Kuyruk
    "queue_max_entries": 50_000,
    "queue_warning_threshold": 40_000,
    "queue_critical_threshold": 45_000,
    # Priorite (sample P0-P3)
    "priority_levels": {
        "P0": 0,
        "P1": 1,
        "P2": 2,
        "P3": 3,
    },
    # Donanim
    "lora_enabled": False,
    "cellular_enabled": True,
    "satellite_enabled": False,
    # Sunucu
    "server_url": "https://api.toprak.local",
    "server_port": 443,
    "device_auth_token": "",  # nosec - Botlanti kodu indexden alınır (.env ile doldurulur)
    # Güvenlik
    "tls_enabled": True,
    "tls_ca_cert": "/etc/ssl/certs/ca-certificates.crt",
    # Logging
    "log_level": "INFO",
    "log_dir": "logs",
    "log_rotation_days": 30,
}


def load_config(env_file: str = ".env") -> Dict[str, Any]:
    """
    .env dosyasindan yapilandirma ayarlarini okur ve DEFAULT_CONFIG ile
    birleştirir. Her ayarin varsayilan degeri yoksa DEFAULT_CONFIG'den
    alinir.
    """
    config = dict(DEFAULT_CONFIG)

    if os.path.exists(env_file):
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, raw_value = line.partition("=")
                key = key.strip()
                value: Any = raw_value.strip()
                if isinstance(value, str) and value.lower() in ("true", "false"):
                    value = value.lower() == "true"
                elif isinstance(value, str) and value.isdigit():
                    value = int(value)
                config[key] = value

    return config
