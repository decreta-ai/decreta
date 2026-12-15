"""Who may see an entry. Hooks never call this directly; they go through `selection`."""

from dataclasses import dataclass

from decreta.entry import Entry


@dataclass(frozen=True)
class Reader:
    email: str
    teams: tuple[str, ...] = ()

    def is_author_of(self, entry: Entry) -> bool:
        return entry.author == self.email

    def is_in_team(self, team: str | None) -> bool:
        return team is not None and team in self.teams


def is_seen_by_every_reader_of(entry: Entry, other: Entry) -> bool:
    """Whether naming `other` from `entry` keeps its id from anyone who may not see it:
    a private entry has only its author as a reader, a team entry only that team."""
    if entry.visibility == "private" or other.visibility == "company":
        return True
    return entry.visibility == "team" and other.visibility == "team" and other.team == entry.team


def can_see(reader: Reader, entry: Entry) -> bool:
    if entry.visibility == "company":
        return True
    if entry.visibility == "team":
        return reader.is_in_team(entry.team) or reader.is_author_of(entry)
    return reader.is_author_of(entry)
