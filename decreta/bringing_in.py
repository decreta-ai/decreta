"""Moving a project from the free version to Decreta Cloud, with `decreta setup --cloud`.

The decisions go to the server with who made them, when, their links and locks. Only then does
the project's config name the server, so a move that fails leaves the project as it was, and
running it again carries on. Someone else's decisions take an admin's yes in the browser,
since the server has only this device's word for who made them. The files of what was sent are
kept under `~/.decreta/moved/<project>`; private decisions stay where they are.
"""

import json
import re
import shlex
import shutil
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from decreta import admin, cloud
from decreta.context import stages_in
from decreta.entry import Entry, InvalidEntryError
from decreta.entry_file import EntryFileError, entry_as_text, entry_from_text
from decreta.entry_folder import entry_files_in, entry_in_file, file_for, read_folder
from decreta.project import (
    CONFIG_FILE,
    Project,
    current_reader,
    find_project,
    folder_in_decreta_home,
)
from decreta.setup import IGNORED_DECISIONS
from decreta.visibility import can_see, is_seen_by_every_reader_of

# One request holds at most this much, so the server answers it within a few seconds.
MOST_AT_ONCE = 25
MOST_BYTES_AT_ONCE = 500_000
TIMEOUT_SECONDS = 60
DEFAULT_FOLDER = ".decreta"
WORDED_DIFFERENTLY = (
    "already on Cloud with other wording; compare the two, then `decreta update` it"
)
# Once the project is on Cloud its config is shared, and anything left beside it still is not.
IGNORED_BUT_THE_CONFIG = ["/.decreta/*", "!/.decreta/config.json"]


@dataclass
class Move:
    """What belongs on the server, by id. `there` is what it already holds of the project that
    this person may see, kept up to date as more is sent."""

    going: dict[str, Entry]
    there: dict[str, Entry]
    why_staying: list[str] = field(default_factory=list)

    def leave(self, ids: Iterable[str], why: str) -> None:
        for entry_id in ids:
            del self.going[entry_id]
            self.why_staying.append(why)

    def new(self) -> list[Entry]:
        """Oldest first, so most links are to what is already there."""
        waiting = [one for one in self.going.values() if one.id not in self.there]
        return sorted(waiting, key=lambda one: (one.decided_at, one.id))


def bring_in(code_root: Path, server: str, is_asked_for: bool, named_folder: str | None) -> bool:
    """Moves what the free version still holds here, and then puts the project on Cloud.
    False when the person says no. A project already on Cloud can be set up without this, so
    there a problem is only said. Without `--cloud`, an agent is only told of what is left, as
    it was never shared and nobody has said it may be."""
    if not (code_root / CONFIG_FILE).is_file():
        return True
    project = find_project(code_root)
    free = on_the_free_version(project, named_folder)
    is_folder_named = is_asked_for and named_folder is not None
    if project.cloud_server is not None:
        try:
            move_over(free, server, is_asked_for, is_folder_named)
        except cloud.CloudError as problem:
            print(f"Decisions in {free.decisions_folder} were not moved to Cloud: {problem}")
        return True
    if not free.decisions_folder.is_dir():
        raise cloud.CloudError(f"There is no folder {free.decisions_folder} to move decisions from")
    if not move_over(free, server, is_asked_for, is_folder_named):
        return False
    point_at(code_root, server)
    return True


def on_the_free_version(project: Project, named_folder: str | None) -> Project:
    """The project as it was before Cloud, or, once it is on Cloud, what a teammate's device
    still holds from then."""
    config = json.loads((project.code_root / CONFIG_FILE).read_text("utf-8"))
    folder = named_folder or config.get("decisions", DEFAULT_FOLDER)
    folder = (project.code_root / folder).resolve()
    return replace(project, cloud_server=None, decisions_folder=folder)


def move_over(free: Project, server: str, is_asked_for: bool, is_folder_named: bool) -> bool:
    contents = read_folder(free.decisions_folder)
    found = {one.id: one for one in contents.entries if is_shared(one)}
    for path, problem in contents.unreadable_files.items():
        print(f"Not moved, as it cannot be read: {path.name}: {problem}")
    if not found:
        return True
    me = cloud.request(server, "GET", "/v1/me")
    raise_if_not_ready(server, me)
    move = move_of(free, found, me, already_there(free, server))
    if new := move.new():
        if not is_asked_for and not sys.stdin.isatty():
            print(
                f"{counted(len(new))} in {free.decisions_folder} not on Decreta Cloud yet. "
                f"To move them there: decreta setup --cloud {server}"
            )
            report(free, me, move, 0)
            return True
        if not is_agreed(free, me, len(new), is_folder_named):
            return False
        prepare_teams(server, me, move)
    sent_count = 0
    if new or is_asked_for:
        sent_count = send(free, server, me, move, found)
        put_away(free, move, found)
    report(free, me, move, sent_count)
    return True


def already_there(free: Project, server: str) -> dict[str, Entry]:
    """Without what this version of Decreta cannot read, which the server then says it has."""
    path = f"/v1/projects/{free.name}/entries?since=0"
    token = cloud.token_for(server)
    answer = cloud.request_with_token(server, token, "GET", path, None, TIMEOUT_SECONDS)
    there = {}
    for one in answer["entries"]:
        try:
            entry = entry_from_text(one["text"])
        except (EntryFileError, InvalidEntryError):
            continue
        there[entry.id] = entry
    return there


def is_shared(entry: Entry) -> bool:
    return entry.visibility != "private"


def raise_if_not_ready(server: str, me: dict[str, Any]) -> None:
    if me["access"] == "viewer":
        raise cloud.CloudError(f"You can only read in {me['organisation']}; ask an admin")
    if me["is_read_only"]:
        raise cloud.CloudError(
            f"{me['organisation']} has no subscription yet. An admin opens the page to pay on "
            f"with: decreta billing subscribe yearly --server {server}"
        )


def move_of(
    free: Project, found: dict[str, Entry], me: dict[str, Any], there: dict[str, Entry]
) -> Move:
    reader = current_reader(free)
    going = {one.id: as_signed_in(one, reader.email, me["email"]) for one in found.values()}
    move = Move(going, there)
    for one in list(going.values()):
        if (free.decisions_folder / f"{one.id}.md").is_symlink():
            # It could point at another project's, in a repo made to have this device send it.
            move.leave([one.id], "kept as a link to another file")
        elif one.id in there and not is_same_but_for_links(one, there[one.id]):
            move.leave([one.id], f"{one.title!r}: {WORDED_DIFFERENTLY}")
    hidden = [one.id for one in move.new() if not can_see(reader, found[one.id])]
    move.leave(hidden, "for teams you are not in")
    if not me["is_admin"]:
        others = [one.id for one in move.new() if not is_own(one, me["email"])]
        move.leave(others, "made with someone else; an admin can move them by running this too")
        elsewhere = [one.id for one in move.new() if teams_missing(one, me)]
        move.leave(elsewhere, "for teams you are not in on Cloud; ask an admin to add you")
    for one in move.new():
        if size_of(one) > MOST_BYTES_AT_ONCE:
            move.leave([one.id], f"{one.title!r}: too long for Cloud")
    return move


def is_same_but_for_links(entry: Entry, other: Entry) -> bool:
    return replace(entry, related=other.related, replaces=other.replaces) == other


def as_signed_in(entry: Entry, here: str, on_cloud: str) -> Entry:
    """What Git's email here made is theirs on Cloud, where they may use another."""
    names = [on_cloud if name == here else name for name in entry.contributors]
    author = on_cloud if entry.author == here else entry.author
    kept = tuple(dict.fromkeys(name for name in names if name != author))
    return replace(entry, author=author, contributors=kept)


def is_own(entry: Entry, email: str) -> bool:
    return entry.author == email and all(
        name == email or re.fullmatch(r"claude-session:[A-Za-z0-9_-]{1,100}", name)
        for name in entry.contributors
    )


def is_own_or_admin(entry: Entry, me: dict[str, Any]) -> bool:
    return bool(me["is_admin"]) or is_own(entry, me["email"])


def teams_missing(entry: Entry, me: dict[str, Any]) -> list[str]:
    return [team for team in entry.teams if team not in me["teams"]]


def counted(number: int) -> str:
    return "1 decision" if number == 1 else f"{number} decisions"


def is_agreed(free: Project, me: dict[str, Any], number: int, is_folder_named: bool) -> bool:
    print(
        f"{counted(number)} in {free.decisions_folder} will move to {me['organisation']} on "
        f"Decreta Cloud, as the project {free.name}. Private decisions stay on this device."
    )
    if not sys.stdin.isatty():
        if not is_inside(free) and not is_folder_named:
            # The config is shared, so it alone must never have a device send another project's.
            raise cloud.CloudError(
                "That folder is outside this project. If its decisions belong to this project, "
                f"name it too: --decisions {shlex.quote(str(free.decisions_folder))}"
            )
        return True
    return input("Move them? [Y/n] ").strip().lower() in ("", "y", "yes")


def is_inside(free: Project) -> bool:
    return free.decisions_folder.is_relative_to(free.code_root.resolve())


def prepare_teams(server: str, me: dict[str, Any], move: Move) -> None:
    """Only an admin gets here with teams missing. They join them, as someone who already
    reads those decisions, so that they still can."""
    wanted = {team for one in move.new() for team in teams_missing(one, me)}
    if not wanted:
        return
    existing = cloud.request(server, "GET", admin.MEMBERS)["teams"]
    for team in sorted(wanted - set(existing)):
        try:
            admin.change(server, "POST", admin.TEAMS, {"name": team})
        except cloud.CloudSignedOutError:
            raise
        except cloud.CloudRefusedError as problem:
            wanted.discard(team)
            named = [one.id for one in move.new() if team in one.teams]
            move.leave(named, f"for the team {team}: {problem}")
    if wanted:
        teams = [*me["teams"], *sorted(wanted)]
        admin.change(server, "PATCH", admin.address_of(server, me["email"]), {"teams": teams})


def send(
    free: Project, server: str, me: dict[str, Any], move: Move, found: dict[str, Entry]
) -> int:
    """How many are newly there. Links to what is sent later are added once everything is."""
    stage_of = stages_in(free)
    address = f"/v1/projects/{free.name}/entries/bring-in"
    sent_count = 0

    def post(entries: list[Entry]) -> list[str]:
        """The ids the server already holds something else under."""
        sent = [{"text": entry_as_text(one), "stage": stage_of(found[one.id])} for one in entries]
        body = {"entries": sent}
        if all(is_own(one, me["email"]) for one in entries):
            token = cloud.token_for(server)
            answer = cloud.request_with_token(server, token, "POST", address, body, TIMEOUT_SECONDS)
        else:
            others = f"{address}-for-others"
            answer = admin.change(server, "POST", others, body, TIMEOUT_SECONDS)
        return list(answer["differs"])

    while waiting := move.new():
        batch = first_batch_of(waiting)
        ids = {one.id for one in batch}
        linked = [with_links_within(one, ids, move) for one in batch]
        refused: dict[str, str] = {}
        try:
            differs = post(linked)
        except cloud.CloudRefusedError as problem:
            refused = problem.answer.get("refused", {})
            differs = problem.answer.get("differs", [])
            if not refused:
                raise
        for entry_id in differs:
            move.leave([entry_id], f"{move.going[entry_id].title!r}: {WORDED_DIFFERENTLY}")
        if refused:
            # What was refused may only have been so for a link to what was just left.
            for entry_id, why in refused.items() if not differs else ():
                move.leave([entry_id], f"{move.going[entry_id].title!r}: {why}")
            continue
        move.there |= {one.id: one for one in linked if one.id not in differs}
        sent_count += len(batch) - len(differs)
        if len(waiting) > len(batch):
            print(f"Moved {sent_count}, {len(waiting) - len(batch)} to go", flush=True)

    add_links(me, move, post)
    return sent_count


def add_links(me: dict[str, Any], move: Move, post: Callable[[list[Entry]], list[str]]) -> None:
    """The server only ever adds to the links it has. One it does not take is left out, and
    said by `report`, as the decision itself is there."""
    changed = []
    for one in move.going.values():
        has = move.there[one.id]
        wanted = with_links_within(one, set(), move)
        if links_of(wanted) <= links_of(has) or not is_own_or_admin(one, me):
            continue
        related = tuple(dict.fromkeys([*has.related, *wanted.related]))
        changed.append(replace(has, related=related, replaces=has.replaces or wanted.replaces))
    while changed:
        batch = first_batch_of(changed)
        left_out: set[str] = set()
        try:
            left_out.update(post(batch))
        except cloud.CloudRefusedError as problem:
            left_out.update(problem.answer.get("refused", {}), problem.answer.get("differs", []))
            if not left_out:
                raise
            changed = [one for one in changed if one.id not in left_out]
            continue
        move.there |= {one.id: one for one in batch if one.id not in left_out}
        changed = changed[len(batch) :]


def links_of(entry: Entry) -> set[str]:
    return {*entry.related, *([entry.replaces] if entry.replaces else [])}


def size_of(entry: Entry) -> int:
    return len(json.dumps(entry_as_text(entry)))


def first_batch_of(entries: list[Entry]) -> list[Entry]:
    batch: list[Entry] = []
    size = 0
    for entry in entries[:MOST_AT_ONCE]:
        size += size_of(entry)
        if batch and size > MOST_BYTES_AT_ONCE:
            break
        batch.append(entry)
    return batch


def with_links_within(entry: Entry, batch: set[str], move: Move) -> Entry:
    """With only the links to what is on the server or goes in the same batch, and that all its
    readers may see, as the server refuses any other: an id gives away its title."""

    def is_kept(other_id: str | None) -> bool:
        other = move.there.get(other_id or "")
        if other is None and other_id in batch:
            other = move.going.get(other_id or "")
        return (
            other is not None and other_id != entry.id and is_seen_by_every_reader_of(entry, other)
        )

    return replace(
        entry,
        related=tuple(other for other in entry.related if is_kept(other)),
        replaces=entry.replaces if is_kept(entry.replaces) else None,
    )


def put_away(free: Project, move: Move, found: dict[str, Entry]) -> None:
    """A separate decisions repo is left as it is: it has its own history, and others use it."""
    folder = free.decisions_folder
    if not is_inside(free):
        return
    kept = folder_in_decreta_home("moved", free.name)
    try:
        kept.mkdir(parents=True, exist_ok=True)
        for entry_id, entry in list(move.going.items()):
            path = file_for(folder, entry_id)
            if not path.exists() or is_waiting_for_a_link(free, entry, move):
                continue
            if entry_in_file(path) != found[entry_id]:
                move.leave([entry_id], f"{entry.title!r}: changed here during the move")
                continue
            shutil.move(path, file_for(kept, entry_id))
        if not entry_files_in(folder) and (folder / "teams.json").is_file():
            shutil.move(folder / "teams.json", kept / "teams.json")
        if folder != (free.code_root / DEFAULT_FOLDER).resolve() and not any(folder.iterdir()):
            folder.rmdir()
    except (OSError, EntryFileError) as problem:
        print(f"All of it is on Cloud, but some files could not be put in {kept}: {problem}")


def is_waiting_for_a_link(free: Project, entry: Entry, move: Move) -> bool:
    """Its file stays, so that running this again, once what it links to is on Cloud, adds the
    link. A teammate's device may be the one that brings it. A private one never comes."""
    missing = links_of(entry) - links_of(move.there[entry.id])
    private = {path.stem for path in entry_files_in(free.private_folder)}
    return any(other not in move.there and other not in private for other in missing)


def report(free: Project, me: dict[str, Any], move: Move, sent_count: int) -> None:
    if sent_count:
        print(f"Moved {counted(sent_count)} to {me['organisation']}")
        if is_inside(free):
            print(f"Their files are kept in {folder_in_decreta_home('moved', free.name)}")
    for why, number in Counter(move.why_staying).items():
        print(f"Not moved: {counted(number)} {why}")
    short = [
        one
        for one in move.going.values()
        if one.id in move.there
        and is_own_or_admin(one, me)
        and not links_of(one) <= links_of(move.there[one.id])
    ]
    if short:
        print(
            f"Without some of their links, to decisions not on Cloud or that not all their "
            f"readers may see: {', '.join(one.title for one in short)}"
        )
        if any(is_waiting_for_a_link(free, one, move) for one in short):
            print("Run this again once those decisions are on Cloud, to add the links")


def point_at(code_root: Path, server: str) -> None:
    path = code_root / CONFIG_FILE
    config = json.loads(path.read_text("utf-8"))
    if config.get("cloud"):
        return
    # Kept when it is another folder, where teammates' devices may still hold decisions.
    if Path(config.get("decisions", DEFAULT_FOLDER)) == Path(DEFAULT_FOLDER):
        config.pop("decisions", None)
    config["cloud"] = server.rstrip("/")
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    share_the_config(code_root)
    print("Commit .decreta and .gitignore, so your team's devices follow this project to Cloud")


def share_the_config(code_root: Path) -> None:
    gitignore = code_root / ".gitignore"
    lines = gitignore.read_text("utf-8").splitlines() if gitignore.exists() else []
    if IGNORED_DECISIONS in lines:
        at = lines.index(IGNORED_DECISIONS)
        lines[at : at + 1] = IGNORED_BUT_THE_CONFIG
        gitignore.write_text("".join(f"{line}\n" for line in lines), "utf-8")
