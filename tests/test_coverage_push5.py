"""Kapsam bosluklari: sulama tahmin modeli (ai/services)."""

import pickle

import pytest

import ai.services
from ai.services import IrrigationPredictor


def test_irrigation_predictor_loads_existing_model(tmp_path, monkeypatch):
    path = tmp_path / "model.pkl"
    path.write_bytes(pickle.dumps({"dummy": True}))
    monkeypatch.setattr(ai.services, "MODEL_PATH", str(path))
    predictor = IrrigationPredictor()
    assert predictor.model == {"dummy": True}


def test_irrigation_predictor_predict_branches(tmp_path, monkeypatch):
    monkeypatch.setattr(ai.services, "MODEL_PATH", str(tmp_path / "yok.pkl"))
    predictor = IrrigationPredictor()

    dry = predictor.predict({"soil_moisture": 10, "temperature": 35, "humidity": 20})
    assert dry["needs_irrigation"] is True
    assert dry["duration_minutes"] >= 10
    assert dry["confidence"] == 0.85

    mild = predictor.predict({"soil_moisture": 40, "temperature": 20, "humidity": 60})
    assert mild["needs_irrigation"] is False
    assert mild["duration_minutes"] == 0
    assert mild["reason"] == "Toprak nemı düşük"

    default = predictor.predict({})
    assert default["needs_irrigation"] is False
    assert default["reason"] == "Sulama gerekli değil"


def test_irrigation_predictor_train_branches(tmp_path, monkeypatch):
    monkeypatch.setattr(ai.services, "MODEL_PATH", str(tmp_path / "models" / "m.pkl"))
    predictor = IrrigationPredictor()

    with pytest.raises(ValueError):
        predictor.train([])
    with pytest.raises(ValueError):
        predictor.train([{"soil_moisture": 10, "needs_irrigation": 1}])

    # Tek sinifli az veri: stratify kapatilir + az-veri uyarisi tetiklenir
    predictor.train([{"soil_moisture": 10, "needs_irrigation": 1}] * 3)
    assert predictor.model is not None
    assert (tmp_path / "models" / "m.pkl").is_file()

    mixed = [
        {"soil_moisture": 10, "needs_irrigation": 1},
        {"soil_moisture": 60, "needs_irrigation": 0},
    ] * 5
    predictor.train(mixed)
    assert predictor.validation_accuracy is not None
