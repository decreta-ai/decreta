"""Moving a project from the free version to Decreta Cloud, with `decreta setup --cloud`.

The decisions go to the server with who made them, when, their links and locks. Only then does
the project's config name the server, so a move that fails leaves the project as it was, and
running it again carries on. Someone else's decisions take an admin's yes in the browser,
since the server has only this device's word for who made them. The files of what was sent are
kept under `~/.decreta/moved/<project>`; private decisions stay where they are.
"""

import json
import re
import shutil
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from decreta import admin, cloud
from decreta.context import stages_in
from decreta.entry import Entry
from decreta.entry_file import entry_as_text
from decreta.entry_folder import entry_files_in, file_for, read_folder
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
# Once the project is on Cloud its config is shared, and anything left beside it still is not.
IGNORED_BUT_THE_CONFIG = ["/.decreta/*", "!/.decreta/config.json"]


@dataclass
class Move:
    """What goes to the server, by id, and why the rest stays."""

    going: dict[str, Entry]
    why_staying: list[str] = field(default_factory=list)

    def leave(self, ids: Iterable[str], why: str) -> None:
        for entry_id in ids:
            del self.going[entry_id]
            self.why_staying.append(why)


def bring_in(code_root: Path, server: str, is_asked_for: bool) -> bool:
    """Moves what the free version still holds here, and then puts the project on Cloud.
    False when the person says no. Without `--cloud`, an agent is only told of what is left,
    as it was never shared and nobody has said it may be."""
    if not (code_root / CONFIG_FILE).is_file():
        return True
    free = on_the_free_version(find_project(code_root))
    contents = read_folder(free.decisions_folder)
    found = [one for one in contents.entries if is_shared(one)]
    for path, problem in contents.unreadable_files.items():
        print(f"Not moved, as it cannot be read: {path.name}: {problem}")
    if found and not is_asked_for and not sys.stdin.isatty():
        print(
            f"{counted(len(found))} in {free.decisions_folder} are not on Decreta Cloud. "
            f"To move them there: decreta setup --cloud {server}"
        )
        return True
    if found:
        me = cloud.request(server, "GET", "/v1/me")
        raise_if_not_ready(server, me)
        move = move_of(free, found, me)
        if move.going:
            if not is_agreed(free, me, move):
                return False
            prepare_teams(server, me, move)
            send(free, server, me, move)
            put_away(free, move.going)
        report(free, me, move)
    point_at(code_root, server)
    return True


def on_the_free_version(project: Project) -> Project:
    """The project as it was before Cloud, or, once it is on Cloud, what a teammate's device
    still holds from then."""
    if project.cloud_server is None:
        return project
    config = json.loads((project.code_root / CONFIG_FILE).read_text("utf-8"))
    folder = (project.code_root / config.get("decisions", DEFAULT_FOLDER)).resolve()
    if not folder.is_relative_to(project.code_root.resolve()):
        # The config is shared, so it must never have this device send another project's.
        folder = project.code_root / DEFAULT_FOLDER
    return replace(project, cloud_server=None, decisions_folder=folder)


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


def move_of(free: Project, found: list[Entry], me: dict[str, Any]) -> Move:
    reader = current_reader(free)
    move = Move({one.id: one for one in found})
    move.leave([one.id for one in found if not can_see(reader, one)], "for teams you are not in")
    move.going = {
        entry_id: as_signed_in(one, reader.email, me["email"])
        for entry_id, one in move.going.items()
    }
    if not me["is_admin"]:
        others = [one.id for one in move.going.values() if not is_own(one, me["email"])]
        move.leave(others, "made with someone else; an admin can move them by running this too")
        elsewhere = [one.id for one in move.going.values() if teams_missing(one, me)]
        move.leave(elsewhere, "for teams you are not in on Cloud; ask an admin to add you")
    return move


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


def teams_missing(entry: Entry, me: dict[str, Any]) -> list[str]:
    return [team for team in entry.teams if team not in me["teams"]]


def counted(number: int) -> str:
    return "1 decision" if number == 1 else f"{number} decisions"


def is_agreed(free: Project, me: dict[str, Any], move: Move) -> bool:
    print(
        f"{counted(len(move.going))} will move to {me['organisation']} on Decreta Cloud, as the "
        f"project {free.name}. Private decisions stay on this device."
    )
    if not sys.stdin.isatty():
        return True
    return input("Move them? [Y/n] ").strip().lower() in ("", "y", "yes")


def prepare_teams(server: str, me: dict[str, Any], move: Move) -> None:
    """Only an admin gets here with teams missing. They join them, as someone who already
    reads those decisions, so that they still can."""
    wanted = {team for one in move.going.values() for team in teams_missing(one, me)}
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
            named = [one.id for one in move.going.values() if team in one.teams]
            move.leave(named, f"for the team {team}: {problem}")
    if wanted:
        teams = [*me["teams"], *sorted(wanted)]
        admin.change(server, "PATCH", admin.address_of(server, me["email"]), {"teams": teams})


def send(free: Project, server: str, me: dict[str, Any], move: Move) -> None:
    """Oldest first, so most links are to what is already there. The rest are added once
    everything is."""
    stage_of = stages_in(free)
    found = {one.id: one for one in read_folder(free.decisions_folder).entries}
    is_all_own = all(is_own(one, me["email"]) for one in move.going.values())
    address = f"/v1/projects/{free.name}/entries/bring-in{'' if is_all_own else '-for-others'}"
    sent: dict[str, Entry] = {}

    def post(entries: list[Entry]) -> None:
        body = {
            "entries": [
                {"text": entry_as_text(one), "stage": stage_of(found[one.id])} for one in entries
            ]
        }
        if is_all_own:
            token = cloud.token_for(server)
            cloud.request_with_token(server, token, "POST", address, body, TIMEOUT_SECONDS)
        else:
            admin.change(server, "POST", address, body, TIMEOUT_SECONDS)

    while waiting := [one for one in in_order(move) if one.id not in sent]:
        batch = first_batch_of(waiting)
        there = {*sent, *(one.id for one in batch)}
        linked = [with_links_within(one, there, move) for one in batch]
        try:
            post(linked)
        except cloud.CloudRefusedError as problem:
            refused = problem.answer.get("refused")
            if not refused:
                raise
            for entry_id, why in refused.items():
                move.leave([entry_id], f"refused, {move.going[entry_id].title!r}: {why}")
            continue
        sent |= {one.id: one for one in linked}
        if len(waiting) > len(batch):
            print(f"Moved {len(sent)} of {len(move.going)}", flush=True)

    complete = [with_links_within(one, set(sent), move) for one in in_order(move)]
    unfinished = [one for one in complete if one != sent[one.id]]
    while unfinished:
        batch = first_batch_of(unfinished)
        post(batch)
        unfinished = unfinished[len(batch) :]


def in_order(move: Move) -> list[Entry]:
    return sorted(move.going.values(), key=lambda one: (one.decided_at, one.id))


def first_batch_of(entries: list[Entry]) -> list[Entry]:
    batch: list[Entry] = []
    size = 0
    for entry in entries[:MOST_AT_ONCE]:
        size += len(json.dumps(entry_as_text(entry)))
        if batch and size > MOST_BYTES_AT_ONCE:
            break
        batch.append(entry)
    return batch


def with_links_within(entry: Entry, ids: set[str], move: Move) -> Entry:
    """A link to what stays behind, or to what some of its readers may not see, is left out,
    as the server refuses it: an id gives away its title."""

    def is_kept(other_id: str | None) -> bool:
        other = move.going.get(other_id or "")
        return (
            other is not None
            and other_id in ids
            and other_id != entry.id
            and is_seen_by_every_reader_of(entry, other)
        )

    return replace(
        entry,
        related=tuple(other for other in entry.related if is_kept(other)),
        replaces=entry.replaces if is_kept(entry.replaces) else None,
    )


def put_away(free: Project, ids: Iterable[str]) -> None:
    """A separate decisions repo is left as it is: it has its own history, and others use it."""
    folder = free.decisions_folder
    if not folder.is_relative_to(free.code_root.resolve()):
        return
    kept = folder_in_decreta_home("moved", free.name)
    kept.mkdir(parents=True, exist_ok=True)
    for entry_id in ids:
        shutil.move(file_for(folder, entry_id), file_for(kept, entry_id))
    if not entry_files_in(folder) and (folder / "teams.json").is_file():
        shutil.move(folder / "teams.json", kept / "teams.json")
    if folder != (free.code_root / DEFAULT_FOLDER).resolve() and not any(folder.iterdir()):
        folder.rmdir()


def report(free: Project, me: dict[str, Any], move: Move) -> None:
    if move.going:
        print(f"Moved {counted(len(move.going))} to {me['organisation']}")
        if free.decisions_folder.is_relative_to(free.code_root.resolve()):
            print(f"Their files are kept in {folder_in_decreta_home('moved', free.name)}")
    for why, number in Counter(move.why_staying).items():
        print(f"Not moved: {counted(number)} {why}")


def point_at(code_root: Path, server: str) -> None:
    path = code_root / CONFIG_FILE
    config = json.loads(path.read_text("utf-8"))
    if config.get("cloud"):
        return
    folder = config.pop("decisions", DEFAULT_FOLDER)
    config["cloud"] = server.rstrip("/")
    is_inside = (code_root / folder).resolve().is_relative_to(code_root.resolve())
    if is_inside and Path(folder) != Path(DEFAULT_FOLDER):
        # Where a teammate's device may still hold decisions of its own.
        config["decisions"] = folder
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
