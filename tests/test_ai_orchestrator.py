"""ai_orchestrator ve bridge modülü için kapsam testleri."""

from app.services.ai_orchestrator import AIOrchestrator


def test_ai_orchestrator_import():
    """ai_orchestrator modülü import edilebilmeli."""
    from app.services import ai_orchestrator  # noqa: F401

    assert hasattr(ai_orchestrator, "AIOrchestrator")
    assert callable(ai_orchestrator.AIOrchestrator)


def test_orchestrator_initialization():
    """AIOrchestrator başlatıldığında boş dict'ler oluşturulmalı."""
    orch = AIOrchestrator()
    assert orch.predictions == {}
    assert orch.model_metrics == {}


def test_orchestrator_record_prediction():
    """Tahmin kaydedildikten sonra orchestrator'da saklanmalı."""
    orch = AIOrchestrator()
    orch.record_prediction("crop1", {"yield": 5.2, "confidence": 0.9})
    assert orch.predictions["crop1"] == {"yield": 5.2, "confidence": 0.9}


def test_orchestrator_get_metrics():
    """Metrikler toplandığında döngülenmalı."""
    orch = AIOrchestrator()
    orch.record_metrics("crop1", {"accuracy": 0.85, "f1": 0.8})
    metrics = orch.get_metrics("crop1")
    assert metrics == {"accuracy": 0.85, "f1": 0.8}
    assert orch.model_metrics["crop1"] == {"accuracy": 0.85, "f1": 0.8}
