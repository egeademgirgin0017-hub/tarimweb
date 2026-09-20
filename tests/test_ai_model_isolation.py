"""Model artefakt izolasyonu testleri.

Egitim yapan testler gercek `ai/models/` dizinine yazarsa her kosu
`*.pkl` + `registry.json` dosyalarini degistirir; PR'lar sahte binary
diff ile kirlenir. Bu testler izolasyonun kalici oldugunu garanti eder.
"""

import os

from ai.services import model_registry
from ai.training import train_models

REPO_MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "ai", "models"
)


def _fingerprint(path: str) -> bytes | None:
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read()


class TestAiModelArtifactIsolation:
    """Egitim testleri repo icindeki model dosyalarini degistirmemeli."""

    def test_training_writes_to_temp_dir_only(self):
        """Egitim ciktilari fixture'in gecici dizinine gitmeli."""
        assert os.path.abspath(train_models.MODEL_DIR) != os.path.abspath(
            REPO_MODEL_DIR
        )
        assert os.path.abspath(train_models.IRRIGATION_MODEL).startswith(
            os.path.abspath(train_models.MODEL_DIR)
        )
        assert os.path.abspath(train_models.DURATION_MODEL).startswith(
            os.path.abspath(train_models.MODEL_DIR)
        )

    def test_registry_path_is_redirected(self):
        """Registry yolu da gecici dizine yonlendirilmeli."""
        assert os.path.abspath(model_registry.MODEL_DIR) == os.path.abspath(
            train_models.MODEL_DIR
        )
        assert os.path.abspath(model_registry.REGISTRY_PATH).startswith(
            os.path.abspath(train_models.MODEL_DIR)
        )

    def test_training_leaves_repo_artifacts_untouched(self):
        """Egitim sonrasi repo'daki pkl/registry icerigi degismemeli."""
        watched = [
            os.path.join(REPO_MODEL_DIR, "irrigation_model.pkl"),
            os.path.join(REPO_MODEL_DIR, "duration_model.pkl"),
            os.path.join(REPO_MODEL_DIR, "registry.json"),
        ]
        before = {p: _fingerprint(p) for p in watched}

        train_models.train_irrigation_model()
        train_models.train_duration_model()

        after = {p: _fingerprint(p) for p in watched}
        assert (
            after == before
        ), "Test egitimi repo icindeki ai/models dosyalarini degistirdi"
