"""Which entries a person's agent is shown.

This is the single gate every hook goes through. An entry is shown when the reader may
see it, its stage allows it, and nothing the reader is also shown replaces it, directly or
further down a chain of replacements.
"""

from collections.abc import Callable, Iterable

from decreta.entry import Entry
from decreta.stage import Stage
from decreta.visibility import Reader, can_see


def entries_shown_to(
    reader: Reader, entries: Iterable[Entry], stage_for: Callable[[Entry], Stage]
) -> list[Entry]:
    all_entries = list(entries)
    entries_by_id = {entry.id: entry for entry in all_entries}
    candidates = [entry for entry in all_entries if is_shown_to(reader, entry, stage_for(entry))]
    replaced_ids = {
        replaced_id
        for candidate in candidates
        for replaced_id in ids_replaced_by(candidate, entries_by_id)
    }
    return [entry for entry in candidates if entry.id not in replaced_ids]


def ids_replaced_by(entry: Entry, entries_by_id: dict[str, Entry]) -> set[str]:
    """Follows the chain through entries the reader cannot see, so a private step in the
    middle of a chain cannot let a stale entry back in. A chain that loops back to its
    start is ignored, so a bad edit shows both entries rather than hiding both."""
    replaced: list[str] = []
    next_id = entry.replaces
    while next_id is not None and next_id not in replaced:
        if next_id == entry.id:
            return set()
        replaced.append(next_id)
        next_entry = entries_by_id.get(next_id)
        next_id = next_entry.replaces if next_entry else None
    return set(replaced)


def is_shown_to(reader: Reader, entry: Entry, stage: Stage) -> bool:
    return can_see(reader, entry) and is_stage_shown_to(reader, entry, stage)


def is_stage_shown_to(reader: Reader, entry: Entry, stage: Stage) -> bool:
    if stage == "abandoned":
        return False
    if stage == "local":
        return reader.is_author_of(entry)
    return True
