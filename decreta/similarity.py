"""How alike two decisions are in meaning, with a small embedding model run on the CPU.

"Store money as cents" and "use floats for prices" share no words, yet they are about the
same thing; an embedding puts them close together. Closeness is not contradiction, so this
only finds which decisions belong side by side, and an agent or a person judges them.

The model (BAAI's bge-small-en through fastembed: 65 MB, about 0.9 s to load, a few
milliseconds a decision) is an optional install, `pip install decreta[embeddings]`. Without
it, every function here answers None and callers fall back to matching words. It is never
loaded by the hooks, so edits stay fast; only recording, searching and the server use it.

Titles are compared rather than whole bodies: measured on this repository's own decisions,
long bodies about one product all read alike, while titles kept apart what differs.
Chosen over model2vec's smaller potion-base-8M, which found 2 of 6 known overlaps among
each decision's three closest where this found 5.
"""

import os
from functools import cache
from pathlib import Path
from typing import Any

from decreta.entry import Entry

MODEL = "BAAI/bge-small-en-v1.5"
# Measured on this repository's decisions: one random pair in twenty is this alike, while
# most pairs where one decision replaced the other were alike at least this much.
OVERLAP_THRESHOLD = 0.70
LONGEST_TEXT = 300

Vector = list[float]

may_download = True


def is_available() -> bool:
    return model() is not None


def never_download_the_model() -> None:
    """For the server: the model is fetched when its image is built, never while it runs."""
    global may_download
    may_download = False


@cache
def model() -> Any:
    try:
        from fastembed import TextEmbedding
        from loguru import logger
    except ImportError:
        return None
    # Its own error lines would read as Decreta failing; without the model, words are matched.
    logger.disable("fastembed")
    try:
        return TextEmbedding(
            MODEL, cache_dir=str(model_folder()), local_files_only=not may_download
        )
    except Exception:
        # Offline on first use, a server without the model or a corrupt download: matching
        # words stands in, so a decision is never saved and then reported as failed.
        return None


def model_folder() -> Path:
    """Kept, unlike fastembed's default in the temporary folder, so it is downloaded once."""
    found = os.environ.get("FASTEMBED_CACHE_PATH")
    return Path(found) if found else Path.home() / ".cache" / "decreta" / "models"


def text_of(entry: Entry) -> str:
    return entry.title[:LONGEST_TEXT]


def vectors_for(texts: list[str]) -> list[Vector] | None:
    """Unit length, so their dot product is how alike they are, from -1 to 1."""
    found = model()
    if found is None or not texts:
        return None if found is None else []
    raw = found.embed(texts)
    return [unit(list(map(float, row))) for row in raw]


def unit(vector: Vector) -> Vector:
    length = sum(value * value for value in vector) ** 0.5
    return [value / length for value in vector] if length else vector


def likeness(first: Vector, second: Vector) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


def closest(target: Vector, candidates: dict[str, Vector], most: int) -> list[tuple[str, float]]:
    """The ids of the candidates most alike the target, most alike first, with their
    likeness."""
    scored = [(entry_id, likeness(target, vector)) for entry_id, vector in candidates.items()]
    return sorted(scored, key=lambda pair: pair[1], reverse=True)[:most]
