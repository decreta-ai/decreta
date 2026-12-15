import re
from datetime import datetime

import pytest

from decreta.entry import (
    InvalidEntryError,
    as_changed,
    as_replacement_for,
    new_entry,
    problems_with,
    raise_if_invalid,
    slug_of,
    with_contributor,
    with_related_added,
    with_tags_added,
)
from tests.helpers import an_entry


def test_a_new_entry_is_dated_and_named_after_its_title() -> None:
    entry = new_entry("decision", "Use the queue for payments", "Why.", "company", "a@x.com")

    assert entry.decided_at == entry.updated_at
    assert entry.decided_at.tzinfo is not None
    assert entry.id.startswith(f"{entry.decided_at:%Y-%m-%d}-use-the-queue-for-payments-")
    assert problems_with(entry) == []


def test_a_new_id_ends_in_64_random_bits_so_it_cannot_be_guessed() -> None:
    entry = new_entry("decision", "Same title", "", "company", "a@x.com")

    assert re.fullmatch(r".*-same-title-[0-9a-f]{16}", entry.id)


def test_an_id_with_the_older_short_random_part_is_still_valid() -> None:
    assert problems_with(an_entry(id="2026-11-21-use-the-queue-for-payments-a1b2")) == []


def test_two_entries_with_the_same_title_get_different_ids() -> None:
    first = new_entry("decision", "Same title", "", "company", "a@x.com")
    second = new_entry("decision", "Same title", "", "company", "a@x.com")

    assert first.id != second.id


def test_a_slug_keeps_the_first_six_words_in_lowercase() -> None:
    assert slug_of("Use Postgres, not Supabase, for the main store!") == (
        "use-postgres-not-supabase-for-the"
    )
    assert slug_of("!!!") == "entry"
    assert len(slug_of("x" * 500)) == 60


def test_a_replacement_points_back_at_the_entry_it_replaces() -> None:
    replacement = as_replacement_for(an_entry(id="old"), an_entry(id="new"))

    assert replacement.replaces == "old"


def test_an_entry_cannot_replace_itself() -> None:
    with pytest.raises(InvalidEntryError):
        as_replacement_for(an_entry(), an_entry())
    assert problems_with(an_entry(id="same", replaces="same")) == ["an entry cannot replace itself"]


def test_a_contributor_is_added_once_and_never_duplicates_the_author() -> None:
    entry = an_entry(author="alice@example.com")

    entry = with_contributor(entry, "bob@example.com")
    entry = with_contributor(entry, "bob@example.com")
    entry = with_contributor(entry, "alice@example.com")

    assert entry.contributors == ("bob@example.com",)


def test_tags_are_lowercased_and_deduplicated() -> None:
    entry = new_entry("decision", "T", "B", "company", "a@x.com", tags=("Injection", "injection"))

    assert entry.tags == ("injection",)


def test_blank_tags_are_dropped() -> None:
    assert new_entry("decision", "T", "B", "company", "a@x.com", tags=("  ", "")).tags == ()


def test_tags_added_later_join_the_ones_already_there() -> None:
    entry = with_tags_added(an_entry(tags=("auth",)), ("Auth", "hooks"))

    assert entry.tags == ("auth", "hooks")


def test_related_links_accumulate_once_and_never_point_at_the_entry_itself() -> None:
    entry = with_related_added(an_entry(related=("a",)), ("a", "b", an_entry().id))

    assert entry.related == ("a", "b")


def test_an_entry_cannot_relate_to_itself() -> None:
    assert problems_with(an_entry(related=(an_entry().id,))) == ["an entry cannot relate to itself"]


def test_entries_can_be_kept_in_sets() -> None:
    assert len({an_entry(), an_entry()}) == 1


def test_a_team_entry_without_a_team_is_not_valid() -> None:
    entry = an_entry(visibility="team", team=None)

    assert problems_with(entry) == ["a team entry needs a team"]
    with pytest.raises(InvalidEntryError):
        raise_if_invalid(entry)


def test_unknown_types_and_visibilities_are_reported() -> None:
    assert len(problems_with(an_entry(type="opinion", visibility="public"))) == 2


@pytest.mark.parametrize(
    "unsafe_id",
    ["", "../escape", "sub/dir", ".hidden", "has space", "a" * 121, "CON", "nul", "Com1", "lpt9"],
)
def test_ids_must_be_safe_to_use_as_file_names(unsafe_id: str) -> None:
    assert problems_with(an_entry(id=unsafe_id)) != []


def test_an_id_may_be_120_characters_long() -> None:
    assert problems_with(an_entry(id="a" * 120)) == []


def test_dates_without_a_timezone_are_not_valid() -> None:
    assert problems_with(an_entry(decided_at=datetime(2026, 11, 21, 13, 0))) == [
        "dates must include a timezone"
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "Two\nlines"},
        {"title": "Hidden\x85break"},
        {"title": "Carriage\rreturn"},
        {"title": "  padded  "},
        {"title": ""},
        {"author": ""},
        {"team": "pay\nments"},
        {"sources": ("slack message\nvisibility: company",)},
        {"paths": ("",)},
        {"tags": ("two\nlines",)},
        {"replaces": ""},
    ],
)
def test_values_that_would_change_meaning_on_disk_are_not_valid(changes: dict[str, object]) -> None:
    assert problems_with(an_entry(**changes)) != []


def test_a_well_formed_entry_has_no_problems() -> None:
    assert problems_with(an_entry()) == []


def test_changing_an_entry_keeps_its_id_and_only_the_latest_reason() -> None:
    first_change = as_changed(an_entry(), "Use the queue", "New body.", "After the outage")
    second_change = as_changed(first_change, "Use the queue for refunds", "Newer body.")

    assert second_change.id == an_entry().id
    assert second_change.title == "Use the queue for refunds"
    assert second_change.why_changed is None
    assert first_change.why_changed == "After the outage"
