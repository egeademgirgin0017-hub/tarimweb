"""
Model Kayit Defteri (Registry)
===============================
Egitilmis ML modelleri icin surum takibi. Her egitim:
- `ai/models/registry.json` dosyasina metrikler ve surum bilgisi yazar.
- `ai/models/<version>/` klasorune model kopyasi cikarilabilir.

Kullanim:
    from ai.services.model_registry import load_registry, save_model_registry
"""

import json
import os
from datetime import UTC
from datetime import datetime
from typing import Any
from typing import cast

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "models")
REGISTRY_PATH = os.path.join(MODEL_DIR, "registry.json")

FEATURES = ["soil_moisture", "temperature", "humidity", "light", "wind_speed"]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds") + "Z"


def load_registry() -> dict:
    """Mevcut model kayitlarini getir (dosya yoksa varsayilan)."""
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            return cast(dict, json.load(f))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {"models": [], "updated_at": None}


def save_model_registry(
    model_name: str,
    version: str,
    metrics: dict,
    extra: dict | None = None,
) -> dict:
    """Bir modelin egitim sonucunu registry'e ekler ve dosyaya yazar."""
    registry = load_registry()
    models = [m for m in registry.get("models", []) if m.get("model") != model_name]
    models.append(
        {
            "model": model_name,
            "version": version,
            "trained_at": _now_iso(),
            "metrics": metrics,
            **(extra or {}),
        }
    )
    registry = {"models": models, "updated_at": _now_iso()}
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False)
    return registry


def current_models() -> list:
    """En son egitilmis model ozetleri (kronolojik)."""
    registry = load_registry()
    models = registry.get("models", [])
    by_name: dict[str, dict] = {}
    for m in models:
        by_name[m.get("model")] = m  # son giren kazanir
    result = list(by_name.values())
    result.sort(key=lambda m: m.get("trained_at", ""), reverse=True)
    return result
