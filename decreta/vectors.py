"""Each entry's vector, kept in a cache file per entry folder under ~/.decreta/vectors, so
only new or retitled entries are embedded again. It lives outside the folder because a
decisions folder can sit inside the code repository, where it would be committed.
Embedding thousands on every record or search would cost seconds; reading them back costs
a fraction of that.

The hooks never come here, so the model is never loaded before an edit."""

import hashlib
import json
from pathlib import Path
from typing import Any, TypedDict

from decreta import similarity
from decreta.entry import Entry
from decreta.entry_folder import write_file_safely
from decreta.project import Project, decreta_home
from decreta.similarity import Vector

# Plenty to tell decisions apart, and it keeps the file under half the size.
DIGITS_KEPT = 4


class CachedVector(TypedDict):
    text_hash: str
    vector: Vector


Cache = dict[str, CachedVector]


def vectors_of(project: Project, entries: list[Entry]) -> dict[str, Vector] | None:
    """None without the embedding model installed, so the caller matches words instead."""
    vectors: dict[str, Vector] = {}
    for folder in project.folders:
        in_folder = [entry for entry in entries if project.folder_for(entry) == folder]
        cached = vectors_cached_in(folder, in_folder)
        if cached is None:
            return None
        vectors |= cached
    return vectors


def vectors_cached_in(folder: Path, entries: list[Entry]) -> dict[str, Vector] | None:
    cache = cache_in(folder)
    hashes = {entry.id: hash_of(entry) for entry in entries}
    stale = [entry for entry in entries if not is_cached(cache, entry.id, hashes[entry.id])]
    fresh = similarity.vectors_for([similarity.text_of(entry) for entry in stale])
    if fresh is None:
        return None
    kept = {entry_id: cache[entry_id] for entry_id in hashes if entry_id in cache}
    for entry, vector in zip(stale, fresh, strict=True):
        kept[entry.id] = {"text_hash": hashes[entry.id], "vector": rounded(vector)}
    if stale or kept.keys() != cache.keys():
        save_cache(folder, kept)
    return {entry_id: cached["vector"] for entry_id, cached in kept.items()}


def is_cached(cache: Cache, entry_id: str, text_hash: str) -> bool:
    return entry_id in cache and cache[entry_id].get("text_hash") == text_hash


def hash_of(entry: Entry) -> str:
    return hashlib.sha256(similarity.text_of(entry).encode("utf-8")).hexdigest()[:16]


def rounded(vector: Vector) -> Vector:
    return [round(value, DIGITS_KEPT) for value in vector]


def cache_in(folder: Path) -> Cache:
    """An unreadable cache only makes this run slower, never fail."""
    try:
        cache: Any = json.loads(cache_file_for(folder).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return cache if isinstance(cache, dict) else {}


def save_cache(folder: Path, cache: Cache) -> None:
    cache_file = cache_file_for(folder)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    write_file_safely(cache_file, json.dumps(cache, separators=(",", ":")))


def cache_file_for(folder: Path) -> Path:
    name = hashlib.sha256(str(folder.resolve()).encode("utf-8")).hexdigest()[:16]
    return decreta_home() / "vectors" / f"{name}.json"
