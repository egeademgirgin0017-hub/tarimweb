"""
Advanced Enterprise-Grade IoT Communication Architecture.
Distributed mesh networking, ML anomaly detection, edge computing, predictive maintenance.
"""

import hashlib
import uuid
from datetime import datetime
from datetime import timedelta
from enum import Enum
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

from pydantic import BaseModel
from pydantic import Field

# ===== ADVANCED COMMUNICATION PROTOCOLS =====


class ProtocolType(str, Enum):
    """İleri haberleşme protokolleri."""

    MQTT = "mqtt"  # Pub/sub lightweight
    COAP = "coap"  # Constrained Application Protocol
    LORA_LORAWAN = "lorawan"  # Long Range WAN
    NB_IOT = "nb_iot"  # Narrowband IoT
    THREAD = "thread"  # Mesh networking
    ZIGBEE = "zigbee"  # Low power mesh
    WIFI_MESH = "wifi_mesh"  # Mesh networking
    SATELLITE_NTN = "satellite"  # Non-Terrestrial Network


class NetworkTopology(str, Enum):
    """Ağ topolojileri."""

    STAR = "star"  # Central gateway
    MESH = "mesh"  # Multi-hop, self-healing
    HYBRID = "hybrid"  # Star + Mesh fallback
    TREE = "tree"  # Hierarchical


class DataCompression(str, Enum):
    """Veri sıkıştırma algoritmaları."""

    NONE = "none"
    GZIP = "gzip"
    ZSTD = "zstd"  # Better compression ratio
    LZ4 = "lz4"  # Ultra-fast
    HUFFMAN = "huffman"  # Time-series optimized


class EncryptionAlgorithm(str, Enum):
    """Şifreleme algoritmaları."""

    AES_256_GCM = "aes_256_gcm"
    CHACHA20_POLY1305 = "chacha20_poly1305"
    RSA_HYBRID = "rsa_hybrid"  # Public key for key exchange
    ECC = "ecc"  # Elliptic Curve for IoT


# ===== ADVANCED MESH NETWORKING =====


class MeshNode(BaseModel):
    """Mesh ağındaki cihaz düğümü."""

    node_id: str
    device_id: str
    hop_count: int = 0  # Gateway'e olan mesafe
    signal_strength: int  # dBm
    neighbors: List[str] = []  # Komşu node'lar
    is_gateway: bool = False
    is_relay: bool = False  # Veri geçişi yapıyor mu
    last_seen: datetime
    battery_level: int


class MeshRoute(BaseModel):
    """Mesh ağında bir rota."""

    source_id: str
    destination_id: str
    path: List[str]  # [node1 -> node2 -> node3]
    hop_count: int
    signal_quality: float  # 0-1
    latency_ms: int
    throughput_bps: int
    created_at: datetime
    expires_at: datetime


class MeshTopologySnapshot(BaseModel):
    """Ağ topolojisinin snapshot'ı (monitoring için)."""

    timestamp: datetime
    total_nodes: int
    gateway_count: int
    relay_count: int
    network_diameter: int  # Max hop count
    average_latency_ms: float
    packet_loss_percent: float
    mesh_health_score: float  # 0-100


# ===== ADVANCED SENSOR DATA =====


class SensorMetrics(BaseModel):
    """Sensör okuması + kalite metriği."""

    sensor_type: str
    value: float
    unit: str
    timestamp: datetime
    accuracy: float  # 0-1 (sensör güvenilirliği)
    confidence: float  # 0-1 (veri kalitesi)
    signal_to_noise_ratio: float  # dB
    calibration_age_days: int


class TimeSeriesDataPoint(BaseModel):
    """Zaman serisi veri noktası (TS DB için)."""

    device_id: str
    farm_id: str
    sensor_type: str
    timestamp: datetime
    value: float
    compressed_data: Optional[bytes] = None  # Compressed value + metadata
    compression_algo: DataCompression = DataCompression.NONE


class AggregatedSensorData(BaseModel):
    """Aggregated veriler (downsampled, farklı zaman aralıkları)."""

    device_id: str
    sensor_type: str
    period: str  # "1m", "5m", "1h", "1d"
    timestamp: datetime
    min_value: float
    max_value: float
    avg_value: float
    median_value: float
    stddev: float
    sample_count: int


# ===== ML-BASED ANOMALY DETECTION =====


class AnomalyType(str, Enum):
    """Anomali türleri."""

    OUTLIER = "outlier"  # Tek veri noktası
    TREND = "trend"  # Yönlü anomali
    SEASONALITY_BREAK = "seasonality_break"  # Mevsimsel bozulma
    SPIKE = "spike"  # Ani yükseliş
    DRIFT = "drift"  # Yavaş değişim
    PATTERN_CHANGE = "pattern_change"  # Davranış değişimi


class DetectionModel(str, Enum):
    """ML modelleri."""

    ISOLATION_FOREST = "isolation_forest"  # Unsupervised
    AUTOENCODER = "autoencoder"  # Deep learning
    LSTM = "lstm"  # Time series
    ARIMA = "arima"  # Statistical
    PROPHET = "prophet"  # Facebook's forecasting


class AnomalyAlert(BaseModel):
    """Algılanan anomali."""

    alert_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    device_id: str
    farm_id: str
    anomaly_type: AnomalyType
    severity: str  # "low", "medium", "high", "critical"
    confidence: float  # 0-1
    detected_at: datetime
    affected_period_start: datetime
    affected_period_end: datetime
    description: str
    predicted_impact: Optional[str] = None  # Tahmini sonuç
    recommended_action: Optional[str] = None
    acknowledged: bool = False
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None


# ===== PREDICTIVE MAINTENANCE =====


class ComponentHealthStatus(BaseModel):
    """Cihaz bileşen sağlığı."""

    component_id: str
    component_type: str  # "battery", "sensor", "radio", "processor"
    health_score: float  # 0-100
    estimated_remaining_life_hours: int
    failure_probability_percent: float  # 0-100
    last_maintenance: datetime
    next_maintenance_recommended: datetime
    maintenance_history: List[Dict[str, Any]] = []


class PredictiveAlert(BaseModel):
    """Öngörülü bakım uyarısı."""

    alert_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    device_id: str
    component_id: str
    prediction_type: str  # "battery_depletion", "sensor_drift", "memory_leak"
    estimated_failure_days: int
    probability_percent: float
    created_at: datetime
    priority: str  # "low", "medium", "high"
    recommended_action: str


# ===== EDGE COMPUTING =====


class EdgeComputeTask(BaseModel):
    """Edge cihazında çalışacak task."""

    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    device_id: str
    task_type: str  # "aggregation", "filtering", "ml_inference", "compression"
    code: str  # MicroPython, Lua, veya WebAssembly
    parameters: Dict[str, Any]
    resource_limit: Dict[str, int]  # {"memory_mb": 32, "cpu_percent": 50}
    schedule: Optional[str] = None  # Cron expression
    created_at: datetime
    deployed_at: Optional[datetime] = None
    last_executed_at: Optional[datetime] = None


class EdgeAnalyticsResult(BaseModel):
    """Edge cihazda yapılan analiz sonucu."""

    device_id: str
    task_id: str
    timestamp: datetime
    processing_time_ms: int
    memory_used_mb: int
    result: Dict[str, Any]
    status: str  # "success", "error"


# ===== ADVANCED DATA ENCRYPTION & SIGNING =====


class EncryptedPayload(BaseModel):
    """Şifreli veri payload'u."""

    payload_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    device_id: str
    encryption_algo: EncryptionAlgorithm
    encrypted_data: str  # Base64
    iv: str  # Initialization vector
    auth_tag: str  # Authentication tag (GCM için)
    signature: str  # HMAC signature
    key_id: str  # Hangi key kullanıldı
    created_at: datetime


class KeyManagement(BaseModel):
    """Anahtarların yönetimi."""

    key_id: str
    device_id: Optional[str] = None  # Device-specific key
    algorithm: EncryptionAlgorithm
    key_version: int
    created_at: datetime
    rotated_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: bool


# ===== DATA COMPRESSION ANALYTICS =====


class CompressionStats(BaseModel):
    """Veri sıkıştırma istatistikleri."""

    device_id: str
    period: str  # "1h", "1d"
    timestamp: datetime
    original_bytes: int
    compressed_bytes: int
    compression_ratio: float  # 0-1
    compression_algo: DataCompression
    time_saved_percent: float  # Transmission time saved


# ===== DISTRIBUTED GATEWAY ARCHITECTURE =====


class GatewayNode(BaseModel):
    """Dağıtılmış gateway mimarisi."""

    gateway_id: str
    name: str
    location: Dict[str, float]  # lat, lon
    protocols_supported: List[ProtocolType]
    network_topology: NetworkTopology
    max_devices: int
    current_device_count: int
    uptime_percent: float
    data_throughput_mbps: float
    storage_capacity_gb: int
    storage_used_gb: int
    connected_to_cloud: bool
    backup_gateway_id: Optional[str] = None  # Redundancy
    last_health_check: datetime


class GatewayRedundancy(BaseModel):
    """Gateway yedekleme ve failover."""

    primary_gateway_id: str
    secondary_gateway_id: str
    failover_strategy: str  # "automatic", "manual"
    last_failover: Optional[datetime] = None
    failover_count: int
    sync_status: str  # "synced", "out_of_sync"


# ===== ADVANCED MONITORING & ANALYTICS =====


class SystemMetrics(BaseModel):
    """Sistem-çapında metriler."""

    timestamp: datetime
    total_devices_online: int
    total_devices_offline: int
    total_data_points_per_minute: int
    average_latency_ms: float
    packet_loss_percent: float
    storage_utilization_percent: float
    network_bandwidth_mbps: float
    active_alerts_count: int
    ml_model_inference_time_ms: float


class PerformanceBenchmark(BaseModel):
    """Performans benchmark'u."""

    timestamp: datetime
    protocol: ProtocolType
    message_size_bytes: int
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    throughput_messages_per_sec: int
    cpu_usage_percent: float
    memory_usage_mb: int
    compression_ratio: float


# ===== VISUALIZATION & REPORTING =====


class DashboardWidget(BaseModel):
    """Dashboard widget tanımı."""

    widget_id: str
    widget_type: str  # "gauge", "timeseries", "heatmap", "3dmap"
    title: str
    device_ids: List[str]
    sensor_types: List[str]
    time_range: str  # "1h", "24h", "7d", "30d"
    refresh_interval_seconds: int
    parameters: Dict[str, Any]


class ReportGenerationJob(BaseModel):
    """Rapor oluşturma işi."""

    job_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    report_type: str  # "daily", "weekly", "monthly", "custom"
    farm_id: str
    period_start: datetime
    period_end: datetime
    include_sections: List[
        str
    ]  # ["summary", "anomalies", "predictions", "maintenance"]
    format: str  # "pdf", "excel", "json"
    status: str  # "pending", "processing", "completed", "failed"
    created_at: datetime
    completed_at: Optional[datetime] = None
    file_path: Optional[str] = None
    file_size_mb: Optional[float] = None
