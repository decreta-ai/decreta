from collections.abc import Callable

import pytest

from decreta.entry import Entry
from decreta.selection import entries_shown_to, is_shown_to
from decreta.stage import Stage
from decreta.visibility import Reader
from tests.helpers import an_entry

ALICE = Reader("alice@example.com", teams=("payments",))
BOB = Reader("bob@example.com", teams=("payments",))
CAROL = Reader("carol@example.com", teams=("search",))


def stages(**stage_by_id: Stage) -> Callable[[Entry], Stage]:
    """Every entry is current unless a test says otherwise."""

    def stage_for(entry: Entry) -> Stage:
        return stage_by_id.get(entry.id, "current")

    return stage_for


def test_a_private_entry_is_never_shown_to_someone_else_even_when_current() -> None:
    private = an_entry(visibility="private", author="alice@example.com")

    assert not is_shown_to(BOB, private, "current")
    assert is_shown_to(ALICE, private, "current")


def test_a_team_entry_is_not_shown_outside_the_team_even_when_current() -> None:
    team_entry = an_entry(visibility="team", teams=("payments",))

    assert not is_shown_to(CAROL, team_entry, "proposed")
    assert is_shown_to(BOB, team_entry, "proposed")


def test_a_local_entry_is_shown_only_to_its_author() -> None:
    entry = an_entry(author="alice@example.com")

    assert is_shown_to(ALICE, entry, "local")
    assert not is_shown_to(BOB, entry, "local")


def test_an_abandoned_entry_is_shown_to_nobody() -> None:
    assert not is_shown_to(ALICE, an_entry(author="alice@example.com"), "abandoned")


@pytest.mark.parametrize("stage", ["proposed", "current"])
def test_proposed_and_current_company_entries_are_shown_to_anyone(stage: Stage) -> None:
    assert is_shown_to(CAROL, an_entry(author="alice@example.com"), stage)


def test_a_replaced_entry_is_hidden_from_whoever_is_shown_its_replacement() -> None:
    old = an_entry(id="old")
    new = an_entry(id="new", replaces="old")

    assert entries_shown_to(BOB, [old, new], stages()) == [new]


def test_a_private_replacement_does_not_hide_the_old_entry_from_others() -> None:
    old = an_entry(id="old", visibility="company")
    private_new = an_entry(
        id="new", visibility="private", author="alice@example.com", replaces="old"
    )

    assert entries_shown_to(BOB, [old, private_new], stages()) == [old]
    assert entries_shown_to(ALICE, [old, private_new], stages()) == [private_new]


def test_a_replacement_that_is_still_local_does_not_hide_the_old_entry_from_others() -> None:
    old = an_entry(id="old")
    new = an_entry(id="new", author="alice@example.com", branch="feature/x", replaces="old")

    assert entries_shown_to(BOB, [old, new], stages(new="local")) == [old]
    assert entries_shown_to(ALICE, [old, new], stages(new="local")) == [new]


def test_an_abandoned_replacement_brings_the_old_entry_back() -> None:
    old = an_entry(id="old")
    new = an_entry(id="new", replaces="old")

    assert entries_shown_to(BOB, [old, new], stages(new="abandoned")) == [old]


def test_an_entry_replaced_twice_stays_hidden_even_if_the_middle_step_is_private() -> None:
    first = an_entry(id="first")
    private_middle = an_entry(
        id="middle", visibility="private", author="alice@example.com", replaces="first"
    )
    latest = an_entry(id="latest", replaces="middle")

    assert entries_shown_to(BOB, [first, private_middle, latest], stages()) == [latest]


def test_entries_that_replace_each_other_are_both_shown_rather_than_both_lost() -> None:
    one = an_entry(id="one", replaces="two")
    two = an_entry(id="two", replaces="one")

    assert entries_shown_to(BOB, [one, two], stages()) == [one, two]


def test_a_replacement_of_an_entry_that_no_longer_exists_is_still_shown() -> None:
    new = an_entry(id="new", replaces="deleted-long-ago")

    assert entries_shown_to(BOB, [new], stages()) == [new]
