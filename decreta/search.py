"""`decreta search QUERY`: the decisions closest in meaning to the query, with keyword
matches merged in for exact terms such as a function name. The agent that runs it is
Claude already and judges the list itself, so Decreta asks no model of its own. Without
the embedding model installed, the keyword matches alone."""

import re
import sqlite3

from decreta import similarity
from decreta.entry import Entry
from decreta.similarity import Vector

SHORTLIST_SIZE = 15
MOST_BY_MEANING = 10
MOST_EXACT_MATCHES_ADDED = 5
# Measured on Decreta's own decisions: the answers to a question scored 0.65 to 0.8 and
# unrelated decisions mostly below 0.6.
FAINTEST_LIKENESS = 0.6


def search(entries: list[Entry], query: str, vectors: dict[str, Vector] | None) -> list[Entry]:
    if vectors is None:
        return shortlisted(entries, query)
    by_meaning = closest_in_meaning(entries, query, vectors)
    shown = {entry.id for entry in by_meaning}
    exact = [entry for entry in shortlisted(entries, query) if entry.id not in shown]
    return by_meaning + exact[:MOST_EXACT_MATCHES_ADDED]


def closest_in_meaning(entries: list[Entry], query: str, vectors: dict[str, Vector]) -> list[Entry]:
    query_vectors = similarity.vectors_for([query])
    if not query_vectors:
        return []
    by_id = {entry.id: entry for entry in entries}
    candidates = {entry_id: vectors[entry_id] for entry_id in by_id if entry_id in vectors}
    ranked = similarity.closest(query_vectors[0], candidates, MOST_BY_MEANING)
    return [by_id[entry_id] for entry_id, likeness in ranked if likeness >= FAINTEST_LIKENESS]


def shortlisted(entries: list[Entry], query: str) -> list[Entry]:
    """Ranked by keyword match against the query, at most SHORTLIST_SIZE of them."""
    if not entries:
        return []
    try:
        return shortlisted_with_fts5(entries, query)
    except sqlite3.OperationalError:
        return shortlisted_by_word_overlap(entries, query)


def shortlisted_with_fts5(entries: list[Entry], query: str) -> list[Entry]:
    match = fts5_match_for(query)
    if match is None:
        return []
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE VIRTUAL TABLE decisions USING fts5(title, body)")
    connection.executemany(
        "INSERT INTO decisions(rowid, title, body) VALUES (?, ?, ?)",
        [(index, entry.title, entry.body) for index, entry in enumerate(entries)],
    )
    rows = connection.execute(
        "SELECT rowid FROM decisions WHERE decisions MATCH ? ORDER BY rank LIMIT ?",
        (match, SHORTLIST_SIZE),
    ).fetchall()
    return [entries[row[0]] for row in rows]


def fts5_match_for(query: str) -> str | None:
    words = re.findall(r"[a-zA-Z0-9]+", query)
    return " OR ".join(f'"{word}"' for word in words) if words else None


def shortlisted_by_word_overlap(entries: list[Entry], query: str) -> list[Entry]:
    """Used only where SQLite was built without FTS5."""
    query_words = words_in(query)
    if not query_words:
        return []
    scored = [(overlap_with(entry, query_words), entry) for entry in entries]
    by_score = sorted((pair for pair in scored if pair[0] > 0), key=lambda pair: pair[0])
    return [entry for _, entry in reversed(by_score[-SHORTLIST_SIZE:])]


def overlap_with(entry: Entry, query_words: set[str]) -> int:
    return len(query_words & words_in(f"{entry.title} {entry.body}"))


def words_in(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))
