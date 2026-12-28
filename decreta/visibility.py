"""Who may see an entry. Hooks never call this directly; they go through `selection`."""

from dataclasses import dataclass

from decreta.entry import Entry


@dataclass(frozen=True)
class Reader:
    email: str
    teams: tuple[str, ...] = ()

    def is_author_of(self, entry: Entry) -> bool:
        return entry.author == self.email

    def is_in_any_of(self, teams: tuple[str, ...]) -> bool:
        return any(team in self.teams for team in teams)


def is_seen_by_every_reader_of(entry: Entry, other: Entry) -> bool:
    """Whether naming `other` from `entry` keeps its id from anyone who may not see it:
    a private entry has only its author as a reader, a team entry only those teams."""
    if entry.visibility == "private" or other.visibility == "company":
        return True
    is_for_teams = entry.visibility == "team" and other.visibility == "team"
    return is_for_teams and set(entry.teams) <= set(other.teams)


def can_see(reader: Reader, entry: Entry) -> bool:
    if entry.visibility == "company":
        return True
    if entry.visibility == "team":
        return reader.is_in_any_of(entry.teams) or reader.is_author_of(entry)
    return reader.is_author_of(entry)
