"""
AI Model Registry Testleri
===========================
Surumlenen model kayitlari + tahmin gecmisi endpoint'i.
"""

from ai.services import model_registry
from ai.training import train_models


class TestModelRegistry:
    def test_load_registry_default(self):
        """Dosya yoksa guvenli varsayilan donmeli."""
        registry = model_registry.load_registry()
        assert "models" in registry
        assert isinstance(registry["models"], list)

    def test_save_and_load_roundtrip(self, tmp_path, monkeypatch):
        """Kaydet -> yukle -> kayit gorunmeli."""
        monkeypatch.setattr(model_registry, "MODEL_DIR", str(tmp_path))
        registry_path = tmp_path / "registry.json"
        monkeypatch.setattr(model_registry, "REGISTRY_PATH", str(registry_path))

        result = model_registry.save_model_registry(
            "test_model",
            "1.0.0",
            {"accuracy": 0.95},
            extra={"features": ["a", "b"]},
        )
        assert result["models"][0]["model"] == "test_model"
        assert result["models"][0]["version"] == "1.0.0"

        loaded = model_registry.load_registry()
        assert loaded["models"][0]["metrics"]["accuracy"] == 0.95

    def test_current_models_latest_wins(self, tmp_path, monkeypatch):
        """Ayni model iki kez kaydedilirse son surum gecerli sayilir."""
        monkeypatch.setattr(model_registry, "MODEL_DIR", str(tmp_path))
        registry_path = tmp_path / "registry.json"
        monkeypatch.setattr(model_registry, "REGISTRY_PATH", str(registry_path))

        model_registry.save_model_registry("m1", "1.0.0", {"accuracy": 0.9})
        model_registry.save_model_registry("m1", "2.0.0", {"accuracy": 0.97})
        model_registry.save_model_registry("m2", "1.0.0", {"accuracy": 0.8})

        models = model_registry.current_models()
        by_name = {m["model"]: m for m in models}
        assert by_name["m1"]["version"] == "2.0.0"
        assert set(by_name) == {"m1", "m2"}


class TestTrainingRegistry:
    def test_training_registers_models(self, tmp_path, monkeypatch):
        """Egitim sonrasi registry'de irrigation + duration gorunmeli."""
        monkeypatch.setattr(model_registry, "MODEL_DIR", str(tmp_path))
        registry_path = tmp_path / "registry.json"
        monkeypatch.setattr(model_registry, "REGISTRY_PATH", str(registry_path))

        train_models.train_irrigation_model()
        train_models.train_duration_model()

        models = model_registry.load_registry()["models"]
        names = {m["model"] for m in models}
        assert "irrigation_model" in names
        assert "duration_model" in names
        assert all(m["version"] for m in models)
        assert all(m["metrics"] for m in models)
