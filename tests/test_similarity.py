from typing import Any

import pytest

from decreta import similarity

# Kept before any test replaces it.
REAL_MODEL = similarity.model

fastembed = pytest.importorskip("fastembed")


@pytest.fixture
def unloaded_model(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(similarity, "model", REAL_MODEL)
    monkeypatch.setattr(similarity, "may_download", True)
    REAL_MODEL.cache_clear()
    yield REAL_MODEL
    REAL_MODEL.cache_clear()


def test_a_model_that_cannot_load_counts_as_no_model(
    unloaded_model: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*arguments: object, **options: object) -> None:
        raise ValueError("Could not load model from any source")

    monkeypatch.setattr(fastembed, "TextEmbedding", refuses)

    assert unloaded_model() is None


def test_the_server_only_loads_a_model_already_downloaded(
    unloaded_model: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: dict[str, object] = {}
    monkeypatch.setattr(fastembed, "TextEmbedding", lambda *_, **options: asked.update(options))

    similarity.never_download_the_model()
    unloaded_model()

    assert asked["local_files_only"] is True
