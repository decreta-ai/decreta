import pytest

from decreta.entry import InvalidEntryError
from decreta.entry_file import EntryFileError, entry_as_text, entry_from_text
from tests.helpers import an_entry

A_FULL_ENTRY = an_entry(
    visibility="team",
    teams=("payments",),
    contributors=("bob@example.com", "session:abc123"),
    sources=("https://github.com/acme/shop/pull/12", "Slack: 'yes, ship it: today'"),
    paths=("src/payments/", "src/a,b.py"),
    tags=("payments", "queue"),
    related=("2026-11-20-queue-architecture-beef",),
    branch="feature/refunds",
    base_commit="3f2a9c1e5b7d",
    is_locked=True,
    replaces="2026-10-01-call-payments-directly-ffff",
    why_changed="Direct calls double-charged customers in March",
)


def test_an_entry_survives_being_written_and_read_back() -> None:
    assert entry_from_text(entry_as_text(A_FULL_ENTRY)) == A_FULL_ENTRY


def test_list_items_keep_their_commas_and_colons() -> None:
    read_back = entry_from_text(entry_as_text(A_FULL_ENTRY))

    assert read_back.paths == ("src/payments/", "src/a,b.py")
    assert read_back.sources[1] == "Slack: 'yes, ship it: today'"
    assert read_back.tags == ("payments", "queue")
    assert read_back.related == ("2026-11-20-queue-architecture-beef",)


def test_empty_optional_fields_come_back_empty() -> None:
    read_back = entry_from_text(entry_as_text(an_entry()))

    assert read_back.teams == ()
    assert read_back.branch is None
    assert read_back.contributors == ()


def test_the_file_is_readable_by_a_person() -> None:
    text = entry_as_text(A_FULL_ENTRY)

    assert text.startswith("---\nid: 2026-11-21-use-the-queue-for-payments-a1b2\n")
    assert "title: Use the queue for payments\n" in text
    assert "contributors:\n  - bob@example.com\n  - session:abc123\n" in text
    assert text.endswith(
        "---\nNever call the payments API directly. Send a message to the queue.\n"
    )


@pytest.mark.parametrize(
    "body",
    [
        "",
        "First paragraph.\n\n- a point\n\n---\n\nAfter a horizontal rule.\n",
        "    indented code block\n",
        "a markdown line break  \nnext line",
        "\n\nstarts with blank lines",
    ],
)
def test_the_body_is_kept_exactly_as_written(body: str) -> None:
    assert entry_from_text(entry_as_text(an_entry(body=body))).body == body


def test_unknown_header_lines_are_ignored_so_older_versions_can_read_newer_files() -> None:
    text = entry_as_text(an_entry()).replace("type: decision\n", "type: decision\nmood: happy\n")

    assert entry_from_text(text) == an_entry()


def test_a_header_with_windows_line_endings_is_read_correctly() -> None:
    header_with_windows_endings = entry_as_text(an_entry(body="")).replace("\n", "\r\n")

    read_back = entry_from_text(header_with_windows_endings + "Line one\r\nLine two\r\n")

    assert read_back.title == "Use the queue for payments"
    assert read_back.body == "Line one\r\nLine two\r\n"


def test_a_trailing_z_is_read_as_utc() -> None:
    text = entry_as_text(an_entry()).replace(
        "decided_at: 2026-11-21T13:00:00+00:00", "decided_at: 2026-11-21T13:00:00Z"
    )

    assert entry_from_text(text) == an_entry()


@pytest.mark.parametrize(
    ("broken_text", "message"),
    [
        ("", "must start"),
        ("no header at all", "must start"),
        ("---\nid: x\n", "never closed"),
        ("---\nthis line has no colon\n---\n", "no ':'"),
        ("---\nid: x\ntype: decision\n---\n", "missing"),
        ("---\n  - orphan item\n---\n", "outside a list"),
        ("---\ntype: decision\ntype: fact\n---\n", "more than once"),
        ("---\nid: x\ntype: opinion\ntitle: t\n---\n", "Unknown entry type"),
    ],
)
def test_broken_files_raise_a_clear_error(broken_text: str, message: str) -> None:
    with pytest.raises(EntryFileError, match=message):
        entry_from_text(broken_text)


def test_a_repeated_visibility_line_cannot_widen_who_sees_an_entry() -> None:
    text = entry_as_text(an_entry(visibility="private")).replace(
        "visibility: private\n", "visibility: private\nvisibility: company\n"
    )

    with pytest.raises(EntryFileError, match="more than once"):
        entry_from_text(text)


@pytest.mark.parametrize(
    ("written", "message"),
    [("decided_at: soon", "is not a date"), ("decided_at: 2026-11-21T13:00:00", "no timezone")],
)
def test_bad_dates_are_reported_as_file_errors(written: str, message: str) -> None:
    text = entry_as_text(an_entry()).replace("decided_at: 2026-11-21T13:00:00+00:00", written)

    with pytest.raises(EntryFileError, match=message):
        entry_from_text(text)


def test_a_file_with_an_invalid_entry_is_rejected() -> None:
    text = entry_as_text(an_entry()).replace("visibility: company", "visibility: team")

    with pytest.raises(InvalidEntryError):
        entry_from_text(text)


def test_an_invalid_entry_is_never_written() -> None:
    with pytest.raises(InvalidEntryError):
        entry_as_text(an_entry(sources=("one line\nvisibility: company",)))


def test_an_entry_of_an_older_kind_is_read_as_a_decision() -> None:
    text = entry_as_text(an_entry(tags=("payments",))).replace(
        "type: decision", "type: architecture"
    )

    entry = entry_from_text(text)

    assert (entry.type, entry.tags) == ("decision", ("payments", "architecture"))


def test_an_older_architecture_entry_already_tagged_in_capitals_is_not_tagged_twice() -> None:
    text = entry_as_text(an_entry(tags=("Architecture",))).replace(
        "type: decision", "type: architecture"
    )

    assert entry_from_text(text).tags == ("Architecture",)


def test_an_older_architecture_entry_at_the_tag_limit_gains_no_tag() -> None:
    full = tuple(f"tag-{number}" for number in range(50))
    text = entry_as_text(an_entry(tags=full)).replace("type: decision", "type: architecture")

    assert entry_from_text(text).tags == full


def test_several_teams_are_written_so_an_older_decreta_reads_the_first() -> None:
    entry = an_entry(visibility="team", teams=("payments", "search", "données"))
    text = entry_as_text(entry)
    assert '\nteam: payments\nother_teams: ["search", "données"]\n' in text
    assert entry_from_text(text) == entry
    assert "other_teams" not in entry_as_text(an_entry(visibility="team", teams=("payments",)))


@pytest.mark.parametrize("others", ["search", "[7]", '{"search": 1}', "[" * 100_000])
def test_other_teams_that_are_not_a_list_of_names_are_refused(others: str) -> None:
    text = entry_as_text(an_entry(visibility="team", teams=("payments", "search")))
    with pytest.raises(EntryFileError):
        entry_from_text(text.replace('["search"]', others))
