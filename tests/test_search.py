from pathlib import Path

import pytest

from decreta import similarity
from decreta.cli import main
from decreta.entry import Entry
from decreta.project import Project
from decreta.search import (
    MOST_BY_MEANING,
    SHORTLIST_SIZE,
    search,
    shortlisted,
    shortlisted_by_word_overlap,
    shortlisted_with_fts5,
)
from decreta.vectors import vectors_of
from tests.helpers import FakeModel, an_entry

# Kept before any test replaces it, for the one test that uses the real model.
REAL_MODEL = similarity.model

PAYMENTS = an_entry(
    id="2026-11-21-use-the-queue-for-payments-a1b2",
    title="Use the queue for payments",
    body="Never call the payments API directly. Send a message to the queue.",
)
POSTGRES = an_entry(
    id="2026-11-21-use-postgres-for-the-ledger-c3d4",
    title="Use Postgres for the ledger",
    body="Joins matter more than horizontal scale here.",
)
TABS = an_entry(
    id="2026-11-21-tabs-not-spaces-e5f6",
    title="Tabs, not spaces",
    body="Each developer picks their own indent width.",
)


def test_shortlisted_ranks_the_entry_that_matches_the_query_first() -> None:
    entries = [POSTGRES, TABS, PAYMENTS]

    shortlist = shortlisted(entries, "how do payments reach the queue")

    assert shortlist[0] == PAYMENTS


def test_shortlisted_is_empty_for_no_entries_or_a_query_with_no_words() -> None:
    assert shortlisted([], "payments") == []
    assert shortlisted([PAYMENTS], "???") == []


def test_shortlisted_does_not_crash_on_query_characters_fts5_treats_specially() -> None:
    for tricky in ['payments "API"', "payments-queue", "payments*", "payments AND queue"]:
        shortlisted([PAYMENTS, POSTGRES], tricky)


def many_entries_matching(word: str, count: int) -> list[Entry]:
    return [
        an_entry(id=f"2026-11-21-widget-{index}-{index:04x}", title=f"Decision {index}", body=word)
        for index in range(count)
    ]


def test_shortlisted_with_fts5_never_returns_more_than_the_cap() -> None:
    entries = many_entries_matching("widget", SHORTLIST_SIZE + 5)

    assert len(shortlisted_with_fts5(entries, "widget")) == SHORTLIST_SIZE


def test_shortlisted_by_word_overlap_never_returns_more_than_the_cap() -> None:
    entries = many_entries_matching("widget", SHORTLIST_SIZE + 5)

    assert len(shortlisted_by_word_overlap(entries, "widget")) == SHORTLIST_SIZE


CENTS = an_entry(
    id="2026-11-21-keep-prices-in-cents-a7b8",
    title="Keep prices in cents",
    body="Whole numbers of cents, never floats.",
)


def vectors_for_entries(project: Project, entries: list[Entry]) -> dict[str, list[float]]:
    vectors = vectors_of(project, entries)
    assert vectors is not None
    return vectors


def test_search_ranks_by_meaning_even_with_no_word_in_common(
    project: Project, fake_model: FakeModel
) -> None:
    entries = [POSTGRES, TABS, CENTS]

    found = search(entries, "how is money stored", vectors_for_entries(project, entries))

    assert found == [CENTS]


def test_search_adds_exact_keyword_matches_after_those_found_by_meaning(
    project: Project, fake_model: FakeModel
) -> None:
    fts5_note = an_entry(id="2026-11-21-fts5-index-b9c0", title="FTS5 index", body="Fast.")
    entries = [CENTS, fts5_note, POSTGRES]

    found = search(entries, "FTS5 prices", vectors_for_entries(project, entries))

    assert found == [CENTS, fts5_note]


def test_search_shows_at_most_ten_by_meaning(project: Project, fake_model: FakeModel) -> None:
    entries = [
        an_entry(id=f"2026-11-21-cents-{index}-{index:04x}", title=f"Cents {index}", body="")
        for index in range(MOST_BY_MEANING + 5)
    ]

    found = search(entries, "money", vectors_for_entries(project, entries))

    assert len(found) == MOST_BY_MEANING


def test_search_without_the_model_is_the_keyword_shortlist() -> None:
    entries = [PAYMENTS, POSTGRES]

    assert search(entries, "payments", None) == shortlisted(entries, "payments")


def test_the_search_command_finds_by_meaning(
    alice: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_model: FakeModel,
) -> None:
    monkeypatch.chdir(alice)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    capsys.readouterr()

    assert main(["search", "which database"]) == 0

    assert "Use Postgres" in capsys.readouterr().out


def test_the_search_command_without_the_model_finds_by_keyword(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    capsys.readouterr()

    assert main(["search", "why postgres"]) == 0

    assert "Use Postgres" in capsys.readouterr().out


def is_real_model_cached() -> bool:
    return any(similarity.model_folder().glob("models--*bge-small*"))


@pytest.mark.skipif(not is_real_model_cached(), reason="the real model is not downloaded")
def test_the_real_model_finds_a_decision_worded_differently(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("decreta.similarity.model", REAL_MODEL)
    entries = [POSTGRES, TABS, CENTS, PAYMENTS]

    found = search(entries, "how should amounts of money be stored", vectors_of(project, entries))

    assert found[0] == CENTS
