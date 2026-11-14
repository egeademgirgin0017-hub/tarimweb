#!/usr/bin/env python3
"""Training cycle script for cron-based automatic model retraining."""

import argparse
import json
import logging
import os
import sys

import joblib

# Project root ekle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.ml_service import YieldPredictor  # type: ignore[attr-defined]

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Tarim IoT - Model Egitim Dongusu")
    parser.add_argument(
        "--crop-type",
        type=str,
        default="buğday",
        help="Urun tipi (default: buğday) [buğday, mısır, domates, patates]",
    )
    parser.add_argument(
        "--min-records",
        type=int,
        default=100,
        help="Egitim icin minimum kayit sayisi 30 gün içinde (default: 100)",
    )
    parser.add_argument(
        "--verify-model",
        action="store_true",
        help="Egitimden sonra kaydedilen modeli dogrula ve yukle",
    )
    parser.add_argument(
        "--model-path",
        type=str,
        default=None,
        help="Model dosya yolu (varsayilan: yield_model.pkl)",
    )
    parser.add_argument(
        "--output-format",
        type=str,
        choices=["text", "json"],
        default="text",
        help="Cikis formatı (default: text)",
    )
    return parser.parse_args()


def check_model_persistence(model_path: str) -> bool:
    """Kaydedilen modeli dogrula ve yuklemeye calis."""
    try:
        model = joblib.load(model_path)
        logger.info("Model basariyla yuklendi: " + model_path)
        logger.info("  Model turu: " + type(model).__name__)
        if hasattr(model, "n_features_in_"):
            logger.info("  Girdi ozellik sayisi: " + str(model.n_features_in_))
        if hasattr(model, "tree_"):
            logger.info("  Karar agaci derinligi: " + str(model.tree_.max_depth))
        return True
    except Exception as e:
        logger.error("Model yuklenemedi: " + model_path)
        logger.error("  Hata: " + str(e))
        return False


def format_training_result(result: dict, format_type: str = "text") -> str:
    """Egitim sonucunu formatla."""
    if format_type == "json":
        return json.dumps(result, ensure_ascii=False, indent=2, default=str)

    # Text format (varsayilan)
    lines = []
    lines.append("=" * 60)
    lines.append("Tarim IoT - Model Egitim Dongusu")
    lines.append("=" * 60)

    lines.append("")
    lines.append("Parametreler:")
    lines.append("  Urun tipi: " + result.get("crop_type", "bilinmiyor"))
    lines.append("  Minimum kayit sayisi: " + str(result.get("min_records", 100)))

    lines.append("")
    if result.get("triggered"):
        lines.append("BAŞARILI MODEL EĞİTİMİ TETİKLENDİ")
        lines.append("=" * 60)
        lines.append("  Eğitim örnekleri: " + str(result.get("training_samples", 0)))
        lines.append("  Model yolu: " + str(result.get("model_path", "")))
        lines.append("  Mesaj: " + str(result.get("message", "")))

        data_check = result.get("data_check", {})
        lines.append(
            "  30 gün kayit sayisi: " + str(data_check.get("total_records_30d", 0))
        )
        lines.append("  Cihaz sayısı: " + str(data_check.get("device_count_30d", 0)))
        lines.append("  Minimum gereklilik: " + str(data_check.get("min_records", 100)))
        lines.append(
            "  Ver yeterliliği: "
            + ("YETIRI" if data_check.get("condition_met") else "YETERSIZ")
        )

        # Model Özellikleri
        model_path = result.get("model_path", "")
        if model_path and os.path.exists(model_path):
            try:
                model = joblib.load(model_path)
                lines.append("")
                lines.append("  Model Özellikleri:")
                if hasattr(model, "n_features_in_"):
                    lines.append(
                        "    Giriş özellik sayısı: " + str(model.n_features_in_)
                    )
                if hasattr(model, "feature_importances_"):
                    lines.append(
                        "    Özellik önemleri: "
                        + ", ".join(
                            [
                                f"{k}: {v:.3f}"
                                for k, v in enumerate(model.feature_importances_)
                            ]
                        )
                    )
                if hasattr(model, "tree_"):
                    lines.append(
                        "    Karar agacı derinliği: " + str(model.tree_.max_depth)
                    )
            except Exception:
                pass

        # Model persistence kontrolü
        verify_model = result.get("verify_model", False)
        if verify_model:
            model_path = result.get("model_path", "")
            if model_path and os.path.exists(model_path):
                lines.append("")
                lines.append("  Model Doğrulaması:")
                if check_model_persistence(model_path):
                    lines.append("    Model doğrulama başarılı!")
                else:
                    lines.append("    ⚠️ Model doğrulama uyarısı!")

        lines.append("")
        lines.append("Model başarıyla yeniden eğitildi ve kaydedildi!")
    else:
        lines.append("--- YETERLI VERİ YOK - EĞİTİM YAPILMADI ---")
        lines.append("=" * 60)
        data_check = result.get("data_check", {})
        total_records = data_check.get("total_records_30d", 0)
        min_records_val = data_check.get("min_records", 100)
        lines.append("  30 gün kayit sayisi: " + str(total_records))
        lines.append("  Minimum gereklilik: " + str(min_records_val))
        lines.append("  Eksik: " + str(min_records_val - total_records) + " kayit")
        lines.append("")
        lines.append("Yeterli veri toplanana kadar eğitim yapılmayacaktır.")
        lines.append("   Sensörlerinizin veri göndermesini bekleyin.")

    lines.append("")
    lines.append("=" * 60)
    lines.append("Eğitim döngüsü tamamlandı")
    lines.append("=" * 60)

    return "\n".join(lines)


def main() -> None:
    """Model egitim dongusunu baslat."""
    args = parse_args()

    crop_type = args.crop_type
    min_records = args.min_records
    verify_model = args.verify_model
    model_path = args.model_path
    output_format = args.output_format

    # Geçersiz krop tip uyarıları
    valid_crop_types = ["buğday", "mısın", "domates", "patates"]
    if crop_type not in valid_crop_types:
        logger.warning(
            "'"
            + crop_type
            + "' kabul edilmemis tar tipi. Gecerli: "
            + ", ".join(valid_crop_types)
        )

    print("=" * 60)
    print("Tarim IoT - Model Egitim Dongusu")
    print("=" * 60)

    print("")
    print("Parametreler:")
    print("  Urun tipi: " + crop_type)
    print("  Minimum kayit sayisi: " + str(min_records))

    # Logging yapilandirmasi
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler()],
    )

    logger.info("Veri kontrolu baslatiliyor...")
    logger.info("  Tar tipi: " + crop_type)
    logger.info("  Eşik degeri (min_records): " + str(min_records))

    # Yeterli veri mı kontrol et ve modeli egit
    print("")
    print("Veri kontrolu yapiliyor...")
    try:
        result = YieldPredictor.check_and_train_model(
            crop_type=crop_type,
            min_records=min_records,
        )
    except Exception as e:
        logger.error("Beklenmedik hata: " + str(e))
        print("")
        print("  Beklenmedik hata: " + str(e))
        print("")
        print("  Egitim dongusu iptal edildi.")
        sys.exit(1)

    # Sonuç parametresini ekle
    result["crop_type"] = crop_type
    result["min_records"] = min_records
    result["verify_model"] = verify_model

    # Sonucu formatla ve yaz
    output = format_training_result(result, output_format)
    print(output)

    # Özet bilgi
    logger.info("Eğitim döngüsü tamamlandı")
    if result.get("triggered"):
        logger.info(
            "Eğitim tetiklendi: "
            + str(result.get("training_samples", 0))
            + " örnek, "
            + "model: "
            + str(result.get("model_path", ""))
        )
    else:
        total_records = result.get("data_check", {}).get("total_records_30d", 0)
        min_records_val = result.get("data_check", {}).get("min_records", 100)
        logger.info(
            "Eğitim atlandı: "
            + str(total_records)
            + " kayit (gereklik: "
            + str(min_records_val)
            + ")"
        )


if __name__ == "__main__":
    main()
