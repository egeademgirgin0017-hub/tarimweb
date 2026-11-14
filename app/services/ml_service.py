#!/usr/bin/env python3
"""Machine Learning Service - Tarımsal tahmin ve analiz.

Bu modül:
- Verim tahmini (yield prediction)
- Hastalık riski tespiti
- Sulama optimizasyonu
- Anomali tespiti
- Toprak kalitesi analizi
- Özellik önem derecesi ve model metrikleri
- Veri kalitesi validation
"""

import logging
import json
import os
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from typing import cast
from typing import Dict
from typing import List
from typing import Optional

import numpy as np
import joblib
from sklearn.metrics import r2_score, mean_squared_error
from sklearn.inspection import permutation_importance

from app.database import db
from app.services.cache import cache
from ai.training.train_models import train_irrigation_model, train_duration_model

logger = logging.getLogger(__name__)

# Model training status cache
_model_trained = False
_model_metrics = {}

# Model storage directory
_MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models",
)


def save_model(model, filename: str) -> str:
    """Modeli dosyaya kaydet.

    Args:
        model: Eğitilmiş model objesi
        filename: Kaydedilecek dosya adı

    Returns:
        absolute_path: Kaydedilen dosya tam yolu
    """
    os.makedirs(_MODEL_DIR, exist_ok=True)
    path = os.path.join(_MODEL_DIR, filename)
    joblib.dump(model, path)
    logger.info(f"Model kaydedildi: {path}")
    return path


def load_model(filename: str):
    """Kaydedilmiş modeli dosyadan yükle.

    Args:
        filename: Yüklenecek dosya adı

    Returns:
        model: Yüklenen model objesi veya None
    """
    path = os.path.join(_MODEL_DIR, filename)
    if os.path.exists(path):
        model = joblib.load(path)
        logger.info(f"Model yüklendi: {path}")
        return model
    logger.warning(f"Model dosyası bulunamadı: {path}")
    return None


def get_model_path(filename: str) -> str:
    """Model dosya yolunu döndür.

    Args:
        filename: Dosya adı

    Returns:
        absolute_path: Absolute dosya yolu
    """
    return os.path.join(_MODEL_DIR, filename)


def model_exists(filename: str) -> bool:
    """Model dosyasının varlığını kontrol et.

    Args:
        filename: Kontrol edilecek dosya adı

    Returns:
        bool: Dosya varsa True
    """
    return os.path.exists(os.path.join(_MODEL_DIR, filename))


def clear_model_cache():
    """Model cache'ini temizle."""
    global _model_trained, _model_metrics
    _model_trained = False
    _model_metrics = {}
    logger.info("Model cache temizlendi")


def get_model_metrics_summary() -> dict:
    """Model eğitim metriklerinin özetini döndür.

    Returns:
        dict: Toplam eğitim sayısı, başarılı/eşleşme sayısı, ortalama metrikler
    """
    if not _model_metrics:
        return {"message": "No models trained yet", "count": 0}

    total = len(_model_metrics)
    r2_scores = [m.get("r2_score", 0) for m in _model_metrics.values() if m.get("r2_score") is not None]
    rmse_values = [m.get("rmse", 0) for m in _model_metrics.values() if m.get("rmse") is not None]

    summary = {
        "count": total,
        "trained_models": list(_model_metrics.keys()),
        "average_r2": round(np.mean(r2_scores), 4) if r2_scores else None,
        "average_rmse": round(np.mean(rmse_values), 4) if rmse_values else None,
        "models": {
            crop: {
                "r2_score": m.get("r2_score"),
                "rmse": m.get("rmse"),
                "records_used": m.get("records_used"),
                "quality_grade": m.get("quality_grade"),
            }
            for crop, m in _model_metrics.items()
        },
    }
    return summary

# Model storage directory
_MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models",
)


def calculate_r2_score(y_true: List[float], y_pred: List[float]) -> float:
    """R² (coefficient of determination) score hesapla.

    Args:
        y_true: Gerçek değerler
        y_pred: Tahmin edilen değerler

    Returns:
        R² score (0-1 arası, 1 tam eşleşme gösterir)
    """
    score = r2_score(y_true, y_pred)
    return round(score, 4)


def calculate_rmse(y_true: List[float], y_pred: List[float]) -> float:
    """RMSE (Root Mean Square Error) hesapla.

    Args:
        y_true: Gerçek değerler
        y_pred: Tahmin edilen değerler

    Returns:
        RMSE değeri
    """
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    return round(rmse, 4)


def get_feature_importance(
    model, X: np.ndarray, feature_names: List[str] | None = None
) -> Dict[str, float]:
    """Model özellik önem derecesini hesapla.

    Args:
        model: Eğitilmiş ML modeli
        X: Özellik matrisi
        feature_names: Özellik isimleri (opsiyonel)

    Returns:
        Özellik -> önem skoru eşleşmesinden oluşan sözlük
    """
    try:
        if hasattr(model, "feature_importances_"):
            importances = model.feature_importances_
        elif hasattr(model, "coef_"):
            importances = np.abs(model.coef_)
        else:
            importances = np.zeros(len(X[0]) if len(X) > 0 else 0)

        # Permutation importance için ek deneme
        if hasattr(model, "predict"):
            try:
                result = permutation_importance(
                    model, X, np.zeros(len(X)), n_repeats=10, random_state=42
                )
                importances = result.importances_mean
            except (ConnectionError, TimeoutError):
                pass

        if feature_names and len(feature_names) == len(importances):
            return dict(zip(feature_names, importances))
        elif feature_names:
            # Eksik isimler için otomana numaralandırma
            result = {}
            for i, imp in enumerate(importances):
                name = feature_names[i] if i < len(feature_names) else f"feature_{i}"
                result[name] = imp
            return result
        return {str(i): imp for i, imp in enumerate(importances)}
    except (ConnectionError, TimeoutError) as e:
        logger.warning(f"Feature importance hesaplanamadı: {e}")
        return {}


def validate_sensor_data(sensor_data: dict) -> dict:
    """Sensör verilerinin kalitesini validasyonu.

    Args:
        sensor_data: Kontrol edilecek sensör verileri

    Returns:
        Validasyon raporu dict'i
    """
    report = {
        "is_valid": True,
        "warnings": [],
        "missing_fields": [],
        "out_of_range": [],
    }

    required_fields = ["temperature", "soil_moisture", "ph"]
    optional_fields = ["humidity", "light_intensity", "co2"]

    # Gerekli alanları kontrol et
    for field in required_fields:
        if field not in sensor_data:
            report["missing_fields"].append(field)
            report["is_valid"] = False
        else:
            value = sensor_data[field]
            # Değer türü kontrolü
            if not isinstance(value, (int, float)):
                report["warnings"].append(f"{field} sayısal değer bekleniyordu")

    # Toprak nem aralığı (genel)
    if "soil_moisture" in sensor_data:
        sm = sensor_data["soil_moisture"]
        if not (0 <= sm <= 100):
            report["out_of_range"].append(
                f"soil_moisture {sm} % 0-100 aralığında olmalı"
            )

    # Sıcaklık aralığı
    if "temperature" in sensor_data:
        temp = sensor_data["temperature"]
        if not (-50 <= temp <= 100):
            report["out_of_range"].append(
                f"temperature {temp} °C uygun aralıkta değil"
            )

    # pH aralığı
    if "ph" in sensor_data:
        ph = sensor_data["ph"]
        if not (0 <= ph <= 14):
            report["out_of_range"].append(
                f"pH {ph} 0-14 aralığında olmalı"
            )

    # İsteğe bağlı alanlar için uyarılar
    for field in optional_fields:
        if field in sensor_data:
            value = sensor_data[field]
            if value is not None and not isinstance(value, (int, float)):
                report["warnings"].append(f"{field} sayısal değer bekleniyordu")

    return report


def validate_data_quality(result: dict) -> dict:
    """Eğitim verilerinin kalitesini validate et.

    Args:
        result: Result dict from check_and_train_model

    Returns:
        Kalite raporu dict'i
    """
    data_check = result.get("data_check", {})

    report = {
        "quality_score": 0,
        "total_records_30d": data_check.get("total_records_30d", 0),
        "device_count_30d": data_check.get("device_count_30d", 0),
        "warnings": [],
        "recommendations": [],
    }

    min_records = data_check.get("min_records", 100)
    total = data_check.get("total_records_30d", 0)

    # Kayıt sayısı kalitesi
    if total >= min_records * 1.2:
        report["quality_score"] += 30
    elif total >= min_records:
        report["quality_score"] += 15
        report["warnings"].append(
            f"Kayıt sayısı {total}, hedef {min_records}. Daha fazla veri önerilir."
        )
    else:
        report["warnings"].append(
            f"Yetersiz veri: {total} kayıt, {min_records} gereklidir."
        )
        report["recommendations"].append(
            "Daha uzun zaman aralığı veya daha fazla sensör eklenebilir."
        )

    # Cihaz sayısı kalitesi
    device_count = data_check.get("device_count_30d", 0)
    if device_count >= 3:
        report["quality_score"] += 25
    elif device_count >= 1:
        report["quality_score"] += 10
        report["warnings"].append(
            f"Cihaz sayısı {device_count}, önerilen en az 3 cihaz."
        )
    else:
        report["warnings"].append("Cihaz verisi bulunamadı.")
        report["recommendations"].append("Sensör cihazları eklenmeli.")

    # Veri çeşitliliği
    if total > 0:
        report["quality_score"] += 20

    # Quality score'u normalize et (0-100)
    report["quality_score"] = min(100, report["quality_score"])
    report["quality_grade"] = (
        "A" if report["quality_score"] >= 80
        else "B" if report["quality_score"] >= 60
        else "C" if report["quality_score"] >= 40
        else "D"
    )

    return report


def format_training_result(result: dict, format_type: str = "text") -> str:
    """Eğitim sonucunu formatla.

    Args:
        result: Eğitim sonucu dict'i
        format_type: "text" veya "json"

    Returns:
        formatlanmış sonuç string'i
    """
    if format_type == "json":
        return json.dumps(result, ensure_ascii=False, indent=2, default=str)

    # Text format (varsayılan)
    lines = []
    lines.append("=" * 60)
    lines.append("Tarim IoT - Model Egitim Dongusu")
    lines.append("=" * 60)

    lines.append("")
    lines.append("Parametreler:")
    lines.append(f"  Urun tipi: {result.get('crop_type', 'bilinmiyor')}")
    lines.append(f"  Minimum kayit sayisi: {str(result.get('min_records', 100))}")

    lines.append("")
    if result.get("triggered"):
        lines.append("BAŞARILI MODEL EĞİTİMİ TETİKLENDİ")
        lines.append("=" * 60)
        lines.append(f"  Eğitim örnekleri: {str(result.get('training_samples', 0))}")
        lines.append(f"  Model yolu: {str(result.get('model_path', ''))}")
        lines.append(f"  Mesaj: {str(result.get('message', ''))}")

        data_check = result.get("data_check", {})
        lines.append(f"  30 gün kayit sayisi: {str(data_check.get('total_records_30d', 0))}")
        lines.append(f"  Cihaz sayısı: {str(data_check.get('device_count_30d', 0))}")
        lines.append(f"  Minimum gereklilik: {str(data_check.get('min_records', 100))}")

        # Feature importance eklendi
        importance = result.get("feature_importance", {})
        if importance:
            lines.append("")
            lines.append("  Özellik Önem Derecesi:")
            for feature, score in sorted(
                importance.items(), key=lambda x: abs(x[1]), reverse=True
            ):
                lines.append(f"    {feature}: {score}")

        # R² score eklendi
        r2 = result.get("r2_score")
        if r2 is not None:
            lines.append("")
            lines.append("  Model Metrikleri:")
            lines.append(f"    R² Score: {str(r2)}")

        rmse = result.get("rmse")
        if rmse is not None:
            lines.append(f"    RMSE: {str(rmse)}")
    else:
        lines.append("--- YETERLI VERİ YOK - EĞİTİM YAPILMADI ---")
        lines.append("=" * 60)
        data_check = result.get("data_check", {})
        total_records = data_check.get("total_records_30d", 0)
        min_records_val = data_check.get("min_records", 100)
        lines.append(f"  30 gün kayit sayisi: {str(total_records)}")
        lines.append(f"  Minimum gereklilik: {str(min_records_val)}")
        lines.append(f"  Eksik: {str(min_records_val - total_records)} kayit")
        lines.append("")
        lines.append("Yeterli veri toplanana kadar eğitim yapılmayacaktır.")
        lines.append("   Sensörlerinizin veri göndermesini bekleyin.")

    lines.append("")
    lines.append("=" * 60)
    lines.append("Eğitim döngüsü tamamlandı")
    lines.append("=" * 60)

    return "\n".join(lines)


class IrrigationOptimizer:
    """Sulama optimizasyonu."""

    @staticmethod
    def get_irrigation_advice(field_id: str, crop_type: str) -> dict:
        """Tarla bazlı sulama tavsiyesi (cihaz + son sensör okuması).

        Cihaz veya okuma yoksa mevcut sözleşme korunur:
        ``{"error": "Cihaz verisi yok"}``.
        """
        device_ids = [
            d.get("device_id")
            for d in db.devices.find({"field_id": field_id}, {"device_id": 1})
            if d.get("device_id")
        ]
        if not device_ids:
            return {"error": "Cihaz verisi yok"}

        latest = db.sensor_readings.find_one(
            {"metadata.device_id": {"$in": device_ids}},
            sort=[("timestamp", -1)],
        )
        if not latest:
            return {"error": "Cihaz verisi yok"}

        # Kural tabanlı sulama kararı (tek kaynak: CropPredictor).
        from app.ml.predictor import CropPredictor

        reading = {
            "soil_moisture": latest.get("soil_moisture"),
            "temperature": latest.get("temperature"),
        }
        advice = CropPredictor.irrigation_recommendation(reading, crop_type)

        return {
            "field_id": field_id,
            "crop": crop_type,
            "action": (
                "sulama_gerekli"
                if advice.get("should_irrigate")
                else "sulama_gerekli_degil"
            ),
            "suggested_duration_minutes": advice.get("duration_minutes", 0),
            "reason": advice.get("reason", ""),
            "current_conditions": {
                "soil_moisture": reading["soil_moisture"],
                "temperature": reading["temperature"],
            },
        }