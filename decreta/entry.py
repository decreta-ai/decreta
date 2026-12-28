"""What Decreta remembers: decisions, and topics that group them. A topic gathers the
decisions about one feature or area through `related`; Decreta makes topics itself, so a
person only ever records a decision."""

import re
import secrets
from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from typing import Literal, get_args

EntryType = Literal["decision", "topic"]
Visibility = Literal["private", "team", "company"]

ENTRY_TYPES: tuple[str, ...] = get_args(EntryType)
LONGEST_ID = 120
LONGEST_SLUG = 60
VISIBILITIES: tuple[str, ...] = get_args(Visibility)
WINDOWS_RESERVED_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"COM{number}" for number in range(1, 10)]
    + [f"LPT{number}" for number in range(1, 10)]
)


class InvalidEntryError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    id: str
    type: EntryType
    title: str
    body: str
    visibility: Visibility
    author: str
    decided_at: datetime
    updated_at: datetime
    # A team entry is seen by everyone in any of these.
    teams: tuple[str, ...] = ()
    contributors: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    repo: str | None = None
    branch: str | None = None
    base_commit: str | None = None
    replaces: str | None = None
    why_changed: str | None = None
    is_locked: bool = False


def new_entry(
    entry_type: EntryType,
    title: str,
    body: str,
    visibility: Visibility,
    author: str,
    teams: tuple[str, ...] = (),
    sources: tuple[str, ...] = (),
    paths: tuple[str, ...] = (),
    tags: tuple[str, ...] = (),
    related: tuple[str, ...] = (),
    repo: str | None = None,
    branch: str | None = None,
    base_commit: str | None = None,
) -> Entry:
    now = current_time()
    return Entry(
        id=new_entry_id(title),
        type=entry_type,
        title=title,
        body=body,
        visibility=visibility,
        author=author,
        decided_at=now,
        updated_at=now,
        teams=teams,
        sources=sources,
        paths=paths,
        tags=normalized_tags(tags),
        related=related,
        repo=repo,
        branch=branch,
        base_commit=base_commit,
    )


def as_replacement_for(old: Entry, new: Entry) -> Entry:
    """Only the new entry records the link, so a teammate never has to edit someone
    else's file for the old one to stop being shown."""
    if old.id == new.id:
        raise InvalidEntryError("An entry cannot replace itself")
    return replace(new, replaces=old.id, updated_at=current_time())


def as_changed(entry: Entry, title: str, body: str, why_changed: str | None = None) -> Entry:
    """The entry keeps its id, so its earlier versions live on in the decisions repo's
    history. The reason is only kept for the latest change, so it never grows into a log."""
    return replace(
        entry, title=title, body=body, why_changed=why_changed, updated_at=current_time()
    )


def with_contributor(entry: Entry, person: str) -> Entry:
    if person in entry.contributors or person == entry.author:
        return entry
    return replace(entry, contributors=(*entry.contributors, person), updated_at=current_time())


def with_tags_added(entry: Entry, tags: tuple[str, ...]) -> Entry:
    """Tags only ever accumulate; a decision's past topics still describe it."""
    return replace(entry, tags=normalized_tags((*entry.tags, *tags)), updated_at=current_time())


def with_sources_added(entry: Entry, sources: tuple[str, ...]) -> Entry:
    """A source, such as the commit the code went in, is added once and never taken away."""
    merged = tuple(dict.fromkeys((*entry.sources, *sources)))
    return replace(entry, sources=merged, updated_at=current_time())


def with_related_added(entry: Entry, ids: tuple[str, ...]) -> Entry:
    """Like tags, related links only accumulate, and an entry never relates to itself."""
    merged = tuple(dict.fromkeys(other for other in (*entry.related, *ids) if other != entry.id))
    return replace(entry, related=merged, updated_at=current_time())


def normalized_tags(tags: tuple[str, ...]) -> tuple[str, ...]:
    """Lowercased and de-duplicated, so 'Injection' and 'injection' are the same cluster."""
    cleaned = (tag.strip().lower() for tag in tags)
    return tuple(dict.fromkeys(tag for tag in cleaned if tag))


def new_entry_id(title: str) -> str:
    """The title is easy to guess, so the random part alone has to keep an id from being
    guessed by someone who may not see the entry. Entries are sorted by the dates inside
    them, so the id carries no date: ids made before this one did, and stay valid."""
    return f"{slug_of(title)}-{secrets.token_hex(8)}"


def slug_of(title: str) -> str:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join(words[:6])[:LONGEST_SLUG].rstrip("-") or "entry"


def current_time() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def raise_if_invalid(entry: Entry) -> None:
    problems = problems_with(entry)
    if problems:
        raise InvalidEntryError(f"Entry {entry.id!r} is not valid: {'; '.join(problems)}")


def problems_with(entry: Entry) -> list[str]:
    return [
        *problems_with_the_id(entry.id),
        *problems_with_the_choices(entry),
        *problems_with_the_dates(entry),
        *problems_with_the_text_values(entry),
    ]


def problems_with_the_id(entry_id: str) -> list[str]:
    """The id is a file name on every teammate's machine, so it must be one that every
    operating system can write."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", entry_id):
        return ["the id may only use letters, digits, '-' and '_'"]
    if len(entry_id) > LONGEST_ID:
        return [f"the id may be at most {LONGEST_ID} characters long"]
    if entry_id.upper() in WINDOWS_RESERVED_NAMES:
        return ["the id may not be a name Windows reserves, such as CON or NUL"]
    return []


def problems_with_the_choices(entry: Entry) -> list[str]:
    problems = []
    if entry.type not in ENTRY_TYPES:
        problems.append(f"type must be one of {', '.join(ENTRY_TYPES)}")
    if entry.visibility not in VISIBILITIES:
        problems.append(f"visibility must be one of {', '.join(VISIBILITIES)}")
    if entry.visibility == "team" and not entry.teams:
        problems.append("a team entry needs a team")
    if entry.replaces == entry.id:
        problems.append("an entry cannot replace itself")
    if entry.id in entry.related:
        problems.append("an entry cannot relate to itself")
    return problems


def problems_with_the_dates(entry: Entry) -> list[str]:
    if entry.decided_at.tzinfo is None or entry.updated_at.tzinfo is None:
        return ["dates must include a timezone"]
    return []


def problems_with_the_text_values(entry: Entry) -> list[str]:
    """Every value except the body is written on one header line, so a line break or
    stray padding inside one would change what the file means when it is read back."""
    problems = [
        f"{name} must be a single line with no padding and must not be empty"
        for name, value in text_values_of(entry)
        if not is_clean_single_line(value)
    ]
    # Postgres cannot store it, and no decision needs one.
    if any("\x00" in value for _, value in [*text_values_of(entry), ("body", entry.body)]):
        problems.append("text must not contain a NUL character")
    return problems


def text_values_of(entry: Entry) -> list[tuple[str, str]]:
    values: list[tuple[str, str]] = []
    for field in fields(Entry):
        value = getattr(entry, field.name)
        if field.name == "body" or value is None or isinstance(value, (datetime, bool)):
            continue
        if isinstance(value, tuple):
            values.extend((field.name, item) for item in value)
        else:
            values.append((field.name, value))
    return values


def is_clean_single_line(value: str) -> bool:
    return bool(value) and value == value.strip() and len(value.splitlines()) == 1
