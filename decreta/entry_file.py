"""Entries on disk: a markdown file with a short header of details above the body.

    ---
    id: 2026-11-21-use-the-queue-for-payments-a1b2
    type: decision
    title: Use the queue for payments
    contributors:
      - bob@example.com
      - session:abc123
    ...
    ---
    The body, in markdown, exactly as written.

The header is deliberately simpler than YAML, so it can be read without a library:
one `name: value` per line, and lists written one `  - item` per line under their name.
"""

import json
from dataclasses import fields
from datetime import datetime
from typing import cast

from decreta.entry import ENTRY_TYPES, VISIBILITIES, Entry, EntryType, Visibility, raise_if_invalid

HEADER_LINE = "---"
LIST_ITEM_PREFIX = "  - "
LIST_FIELDS = ("contributors", "sources", "paths", "tags", "related")

Header = dict[str, str | list[str]]


class EntryFileError(ValueError):
    pass


def entry_as_text(entry: Entry) -> str:
    raise_if_invalid(entry)
    header_lines = [line for name in header_field_names() for line in lines_for(entry, name)]
    return "\n".join([HEADER_LINE, *header_lines, HEADER_LINE]) + "\n" + entry.body


def entry_from_text(text: str) -> Entry:
    header_lines, body = split_header_from_body(text)
    entry = entry_from_header(read_header(header_lines), body)
    raise_if_invalid(entry)
    return entry


def header_field_names() -> list[str]:
    return [field.name for field in fields(Entry) if field.name != "body"]


def lines_for(entry: Entry, name: str) -> list[str]:
    value = getattr(entry, name)
    if name == "teams":
        return lines_for_teams(entry.teams)
    if name in LIST_FIELDS:
        return [f"{name}:", *(f"{LIST_ITEM_PREFIX}{item}" for item in value)]
    if value is None:
        return [f"{name}:"]
    if isinstance(value, datetime):
        return [f"{name}: {value.isoformat()}"]
    if isinstance(value, bool):
        return [f"{name}: {'yes' if value else 'no'}"]
    return [f"{name}: {value}"]


def lines_for_teams(teams: tuple[str, ...]) -> list[str]:
    """`team` holds the first, as it did when an entry could only have one. The rest of a longer
    list is on a line of its own, which an older Decreta passes over: to it, the entry is for
    that first team alone, never for more people."""
    lines = [f"team: {teams[0]}" if teams else "team:"]
    if len(teams) > 1:
        lines.append(f"other_teams: {json.dumps(teams[1:], ensure_ascii=False)}")
    return lines


def split_header_from_body(text: str) -> tuple[list[str], str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != HEADER_LINE:
        raise EntryFileError("An entry file must start with a '---' header line")
    closing_line = index_of_closing_header_line(lines)
    header_lines = [line.rstrip("\r\n") for line in lines[1:closing_line]]
    body = "".join(lines[closing_line + 1 :])
    return header_lines, body


def index_of_closing_header_line(lines: list[str]) -> int:
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == HEADER_LINE:
            return index
    raise EntryFileError("The header is never closed with a '---' line")


def read_header(lines: list[str]) -> Header:
    header: Header = {}
    current_list: list[str] | None = None
    for line in lines:
        if line.startswith(LIST_ITEM_PREFIX):
            add_list_item(current_list, line)
            continue
        name, value = split_header_line(line)
        refuse_a_repeated_name(header, name)
        current_list = [] if name in LIST_FIELDS else None
        header[name] = current_list if current_list is not None else value
    return header


def add_list_item(current_list: list[str] | None, line: str) -> None:
    if current_list is None:
        raise EntryFileError(f"A list item appears outside a list: {line!r}")
    current_list.append(line.removeprefix(LIST_ITEM_PREFIX))


def split_header_line(line: str) -> tuple[str, str]:
    name, separator, value = line.partition(":")
    if not separator:
        raise EntryFileError(f"Header line has no ':' in it: {line!r}")
    return name.strip(), value.strip()


def refuse_a_repeated_name(header: Header, name: str) -> None:
    if name in header:
        raise EntryFileError(f"The header gives {name!r} more than once")


# Entries written when Decreta had more kinds than decisions and topics are read as
# decisions; architecture notes keep a tag saying so, when the server's 50-tag limit
# leaves room for it.
OLDER_KINDS = {"rationale": (), "fact": (), "architecture": ("architecture",)}
MOST_TAGS = 50


def entry_from_header(header: Header, body: str) -> Entry:
    written_type = required_text(header, "type")
    tags = list_from(header, "tags")
    old_kind_tags = OLDER_KINDS.get(written_type, ())
    return Entry(
        id=required_text(header, "id"),
        type="decision" if written_type in OLDER_KINDS else entry_type_from(written_type),
        title=required_text(header, "title"),
        body=body,
        visibility=visibility_from(required_text(header, "visibility")),
        author=required_text(header, "author"),
        decided_at=date_from(required_text(header, "decided_at"), "decided_at"),
        updated_at=date_from(required_text(header, "updated_at"), "updated_at"),
        teams=teams_from(header),
        contributors=list_from(header, "contributors"),
        sources=list_from(header, "sources"),
        paths=list_from(header, "paths"),
        tags=tags + tags_missing_from(tags, old_kind_tags),
        related=list_from(header, "related"),
        repo=optional_text(header, "repo"),
        branch=optional_text(header, "branch"),
        base_commit=optional_text(header, "base_commit"),
        replaces=optional_text(header, "replaces"),
        why_changed=optional_text(header, "why_changed"),
        is_locked=yes_or_no(header, "is_locked"),
    )


def required_text(header: Header, name: str) -> str:
    value = optional_text(header, name)
    if value is None:
        raise EntryFileError(f"The header is missing {name!r}")
    return value


def optional_text(header: Header, name: str) -> str | None:
    value = header.get(name)
    if isinstance(value, list):
        raise EntryFileError(f"{name!r} should be a single value, not a list")
    return value or None


def yes_or_no(header: Header, name: str) -> bool:
    value = optional_text(header, name)
    if value not in (None, "yes", "no"):
        raise EntryFileError(f"{name!r} must be 'yes' or 'no', not {value!r}")
    return value == "yes"


def list_from(header: Header, name: str) -> tuple[str, ...]:
    value = header.get(name, [])
    if isinstance(value, str):
        raise EntryFileError(f"{name!r} should be a list")
    return tuple(value)


def teams_from(header: Header) -> tuple[str, ...]:
    first, others = optional_text(header, "team"), optional_text(header, "other_teams")
    if not others:
        return (first,) if first else ()
    try:
        names = json.loads(others)
    except (ValueError, RecursionError):
        names = None
    if not first or not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise EntryFileError(f"other_teams should follow team, as a JSON list: {others!r}")
    return tuple(dict.fromkeys([first, *names]))


def tags_missing_from(tags: tuple[str, ...], wanted: tuple[str, ...]) -> tuple[str, ...]:
    if len(tags) >= MOST_TAGS:
        return ()
    present = {tag.lower() for tag in tags}
    return tuple(tag for tag in wanted if tag not in present)


def entry_type_from(text: str) -> EntryType:
    if text not in ENTRY_TYPES:
        raise EntryFileError(f"Unknown entry type: {text!r}")
    return cast(EntryType, text)


def visibility_from(text: str) -> Visibility:
    if text not in VISIBILITIES:
        raise EntryFileError(f"Unknown visibility: {text!r}")
    return cast(Visibility, text)


def date_from(text: str, name: str) -> datetime:
    try:
        moment = datetime.fromisoformat(with_utc_written_out(text))
    except ValueError:
        raise EntryFileError(f"{name} is not a date: {text!r}") from None
    if moment.tzinfo is None:
        raise EntryFileError(f"{name} has no timezone: {text!r}")
    return moment


def with_utc_written_out(text: str) -> str:
    """Python 3.10 cannot read a trailing 'Z', which hand-edited files often use."""
    if text.endswith("Z"):
        return text.removesuffix("Z") + "+00:00"
    return text
