from decreta.visibility import Reader, can_see, is_seen_by_every_reader_of
from tests.helpers import an_entry

ALICE = Reader("alice@example.com", teams=("payments",))
BOB = Reader("bob@example.com", teams=("payments",))
CAROL = Reader("carol@example.com", teams=("search",))


def test_everyone_can_see_a_company_entry() -> None:
    entry = an_entry(visibility="company")

    assert all(can_see(reader, entry) for reader in (ALICE, BOB, CAROL))


def test_only_the_team_and_the_author_can_see_a_team_entry() -> None:
    entry = an_entry(visibility="team", teams=("payments",), author="dave@example.com")

    assert can_see(ALICE, entry)
    assert not can_see(CAROL, entry)
    assert can_see(Reader("dave@example.com"), entry)


def test_only_the_author_can_see_a_private_entry() -> None:
    entry = an_entry(visibility="private", author="alice@example.com")

    assert can_see(ALICE, entry)
    assert not can_see(BOB, entry)


def test_an_entry_for_several_teams_is_seen_by_each() -> None:
    entry = an_entry(visibility="team", teams=("payments", "search"), author="dave@example.com")
    assert can_see(Reader("eve@example.com", ("search",)), entry)
    assert not can_see(Reader("eve@example.com", ("growth",)), entry)


def test_an_entry_may_only_name_entries_all_of_its_readers_can_see() -> None:
    company = an_entry(visibility="company")
    payments = an_entry(visibility="team", teams=("payments",))
    other_team = an_entry(visibility="team", teams=("search",))
    both = an_entry(visibility="team", teams=("payments", "search"))
    private = an_entry(visibility="private")

    assert is_seen_by_every_reader_of(company, company)
    assert not is_seen_by_every_reader_of(company, payments)
    assert not is_seen_by_every_reader_of(company, private)
    assert is_seen_by_every_reader_of(payments, company)
    assert is_seen_by_every_reader_of(payments, payments)
    assert not is_seen_by_every_reader_of(payments, other_team)
    assert is_seen_by_every_reader_of(payments, both)
    assert not is_seen_by_every_reader_of(both, payments)
    assert is_seen_by_every_reader_of(private, payments)
