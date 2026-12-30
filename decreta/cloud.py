"""Live sharing through a Decreta Cloud server, for a project whose config names one:

    {"project": "shop", "cloud": "https://app.decreta.ai"}

Each decision is pushed the moment it is recorded and teammates pull it within seconds, so
two people's agents working at the same time hear about each other's decisions before a
branch is ever pushed. The server only hands each person what they may see; private
entries never leave the machine.

Pulled entries are written into an ordinary decisions folder under `~/.decreta/cloud/`, so
everything else (hooks, search, the concept map) reads them exactly as it reads a decisions
repo. Network trouble never stops the work: an entry that could not be sent is sent on the
next sync, and a pull that fails leaves the last copy in place.
"""

import contextlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

from decreta import git
from decreta.entry import Entry
from decreta.entry_file import entry_as_text, entry_from_text
from decreta.entry_folder import entry_files_in, file_for, read_folder, write_file_safely
from decreta.project import Project, current_reader, decreta_home
from decreta.stage import Stage, stage_of, stage_on_main

TIMEOUT_SECONDS = 3
PULL_AT_MOST_EVERY_SECONDS = 10
# Held copies are rechecked this often even when nothing hidden changed, since being taken
# out of a team hides entries without changing them.
CHECK_HELD_AT_MOST_EVERY_SECONDS = 60 * 60
# The server checks at most this many ids at a time.
MOST_IDS_CHECKED_AT_ONCE = 5000
TOKENS_FILE = "cloud-tokens.json"
CURSOR_FILE = ".cursor"
STAGES_FILE = ".stages.json"
CONTRADICTIONS_FILE = ".contradictions.json"
UNSENT_FILE = ".unsent.json"
LAST_PULL_FILE = ".last-pull"
LAST_CHECK_FILE = ".last-check"


class CloudError(Exception):
    pass


class CloudUnreachableError(CloudError):
    """The server could not be reached; trying again later may work."""


class CloudRefusedError(CloudError):
    """The server answered and said no; sending the same thing again will not help."""

    def __init__(self, message: str, answer: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.answer = answer or {}


class CloudSignedOutError(CloudRefusedError):
    """The token is not valid, or not any more."""


class RedirectRefusal(urllib.request.HTTPRedirectHandler):
    """urllib would send the token on to wherever a redirect points, even another host."""

    def redirect_request(self, *_: Any) -> None:
        raise CloudRefusedError(
            "the server tried to redirect the request, and Decreta never follows a redirect; "
            "check the server's address"
        )


OPENER_REFUSING_REDIRECTS = urllib.request.build_opener(RedirectRefusal)


def push(project: Project, entry: Entry) -> str | None:
    """None once the server has it. If the server cannot be reached the entry is kept to
    send on the next sync; either way the problem is returned so the person knows."""
    try:
        send_entry(project, entry)
    except CloudUnreachableError as problem:
        remember_unsent(project, entry.id)
        return f"{problem}; it is sent on the next sync"
    except CloudError as problem:
        return str(problem)
    return None


def catch_up(project: Project) -> str:
    """Send what could not be sent before, report where my branches are, then pull. Stops at
    the first sign the server is unreachable, so a session never waits on it for long."""
    note_attempt(project.decisions_folder)
    try:
        record_my_teams(project)
        push_unsent(project)
        report_my_stages(project)
        pull_changes(project, is_check_due=is_check_of_held_copies_due(project))
    except CloudError as problem:
        return f"Could not sync with Decreta Cloud: {problem}"
    return "Decisions up to date"


def pull(project: Project) -> None:
    """Before an edit: at most every few seconds, and never raising, so an agent's edits
    stay fast whether or not the server answers."""
    folder = project.decisions_folder
    if seconds_since_written(folder / LAST_PULL_FILE) < PULL_AT_MOST_EVERY_SECONDS:
        return
    with contextlib.suppress(CloudError):
        pull_changes(project)


def pull_changes(project: Project, is_check_due: bool = False) -> None:
    folder = project.decisions_folder
    note_attempt(folder)
    since = int(read_text(folder / CURSOR_FILE) or "0")
    changes = call(project, "GET", f"entries?since={since}")
    stages = reported_stages(project)
    for change in changes["entries"]:
        entry_id = written_copy_of(folder, change)
        if entry_id is not None:
            stages[entry_id] = str(change.get("stage", "current"))
    write_json(folder / STAGES_FILE, stages)
    write_json(folder / CONTRADICTIONS_FILE, {"pairs": changes.get("contradictions", [])})
    (folder / CURSOR_FILE).write_text(str(changes["cursor"]), encoding="utf-8")
    if changes.get("has_hidden_changes") or is_check_due:
        check_held_copies(project)


def note_attempt(folder: Path) -> None:
    """Noted before asking, so a server that is down is not asked again on every edit."""
    note_time_in(folder / LAST_PULL_FILE)


def is_check_of_held_copies_due(project: Project) -> bool:
    last_check = project.decisions_folder / LAST_CHECK_FILE
    return seconds_since_written(last_check) >= CHECK_HELD_AT_MOST_EVERY_SECONDS


def check_held_copies(project: Project) -> None:
    """Runs after the cursor is saved, so a failure here never stops later syncs. The time
    of the last check is forgotten instead, so the next catch-up checks again."""
    last_check = project.decisions_folder / LAST_CHECK_FILE
    try:
        delete_copies_no_longer_shown(project)
    except CloudError:
        last_check.unlink(missing_ok=True)
        return
    note_time_in(last_check)


def written_copy_of(folder: Path, change: Any) -> str | None:
    """The written entry's id, or None for a change that cannot be read or written. That
    change is skipped and the cursor still moves past it, so one bad entry from the server
    can never stop every later sync."""
    try:
        entry = entry_from_text(change["text"])
        write_file_safely(file_for(folder, entry.id), change["text"])
    except (KeyError, TypeError, ValueError, OSError):
        return None
    return entry.id


def delete_copies_no_longer_shown(project: Project) -> None:
    """The server never names what someone may no longer see, since that would tell them
    it exists; it only answers which of the ids they already hold are gone. An entry not
    sent yet is left out, as the server has not heard of it."""
    folder = project.decisions_folder
    unsent = set(read_json(folder / UNSENT_FILE).get("ids", []))
    held = {path.stem: path for path in entry_files_in(folder) if path.stem not in unsent}
    held_ids = list(held)
    for start in range(0, len(held_ids), MOST_IDS_CHECKED_AT_ONCE):
        batch = held_ids[start : start + MOST_IDS_CHECKED_AT_ONCE]
        answer = call(project, "POST", "entries/still-visible", {"ids": batch})
        for entry_id in answer.get("gone", []):
            if str(entry_id) in held:
                held[str(entry_id)].unlink(missing_ok=True)


def record_my_teams(project: Project) -> None:
    """The server decides who is in which team; this keeps the local copy that filters what
    agents are told in step with it."""
    assert project.cloud_server is not None
    me = request(project.cloud_server, "GET", "/v1/me")
    my_teams = {team: [me["email"]] for team in me["teams"]}
    write_json(project.decisions_folder / "teams.json", my_teams)


def reported_stages(project: Project) -> dict[str, str]:
    """Each entry's stage as its author's machine last reported it."""
    stages = read_json(project.decisions_folder / STAGES_FILE)
    return {str(entry_id): str(stage) for entry_id, stage in stages.items()}


def reported_contradictions(project: Project) -> list[tuple[str, str]]:
    """Pairs of decisions the server's curation agent found contradicting each other."""
    pairs = read_json(project.decisions_folder / CONTRADICTIONS_FILE).get("pairs", [])
    return [(str(pair[0]), str(pair[1])) for pair in pairs]


def earlier_versions(project: Project, entry_id: str) -> list[str]:
    try:
        versions = call(project, "GET", f"entries/{entry_id}/versions")["versions"]
    except CloudError:
        return []
    return [str(text) for text in versions]


def push_unsent(project: Project) -> None:
    """An entry the server refused (a decree, a plan limit) is dropped from the queue rather
    than retried forever; the person was told when it was refused."""
    path = project.decisions_folder / UNSENT_FILE
    unsent = read_json(path).get("ids", [])
    entries = {entry.id: entry for entry in read_folder(project.decisions_folder).entries}
    for entry_id in list(unsent):
        entry = entries.get(entry_id)
        try:
            if entry is not None:
                send_entry(project, entry)
        except CloudRefusedError:
            pass
        unsent.remove(entry_id)
        write_json(path, {"ids": unsent})


def move_to_topic(project: Project, entry_id: str, chosen: dict[str, str]) -> None:
    """The server moves it, as only it has every topic as it is now: one sent from here could
    undo what a teammate has just filed."""
    push_unsent(project)
    call(project, "PUT", f"entries/{entry_id}/topic", chosen)
    # It is moved by now, so a pull that fails is left to the next one.
    with contextlib.suppress(CloudError):
        pull_changes(project)


def report_my_stages(project: Project) -> None:
    """Only my machine knows whether my branch was pushed, merged or deleted, so teammates
    rely on this report to know whether my decision still stands."""
    email = current_reader(project).email
    stages = reported_stages(project)
    stage_of_mine = my_stages_in(project)
    for entry in read_folder(project.decisions_folder).entries:
        if entry.author != email:
            continue
        stage = stage_of_mine(entry)
        if stages.get(entry.id) == stage:
            continue
        try:
            call(project, "PUT", f"entries/{entry.id}/stage", {"stage": stage})
        except CloudSignedOutError:
            raise
        except CloudRefusedError:
            # Such as one that is gone from the server, which the pull that follows finds out.
            continue
        stages[entry.id] = stage
        write_json(project.decisions_folder / STAGES_FILE, stages)


def my_stages_in(project: Project) -> Callable[[Entry], Stage]:
    @cache
    def code_on_main() -> tuple[bool, datetime | None]:
        return git.code_on_main(project.code_root, project.main_branch)

    def stage_of_mine(entry: Entry) -> Stage:
        if entry.branch is None:
            return "current"
        if entry.branch == project.main_branch:
            return stage_on_main(entry.decided_at, *code_on_main())
        root, main = project.code_root, project.main_branch
        return stage_of(entry.branch, git.code_state(root, entry.branch, entry.base_commit, main))

    return stage_of_mine


def send_entry(project: Project, entry: Entry) -> None:
    """Only the author's machine knows where the author's branch is; for anyone else's
    entry the server keeps the stage it has, whatever is sent."""
    is_mine = entry.author == current_reader(project).email
    stages = reported_stages(project)
    stage = my_stages_in(project)(entry) if is_mine else stages.get(entry.id, "current")
    call(project, "PUT", f"entries/{entry.id}", {"text": entry_as_text(entry), "stage": stage})
    if is_mine:
        stages[entry.id] = stage
        write_json(project.decisions_folder / STAGES_FILE, stages)


def remember_unsent(project: Project, entry_id: str) -> None:
    path = project.decisions_folder / UNSENT_FILE
    unsent = read_json(path).get("ids", [])
    if entry_id not in unsent:
        write_json(path, {"ids": [*unsent, entry_id]})


def call(
    project: Project,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> Any:
    assert project.cloud_server is not None
    project_path = urllib.parse.quote(project.name, safe="")
    address = f"/v1/projects/{project_path}/{path}"
    return request(project.cloud_server, method, address, body)


def request(
    server: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> Any:
    token = token_for(server)
    if token is None:
        raise CloudError(f"Not signed in to {server}; run decreta login {server}")
    return request_with_token(server, token, method, path, body)


def request_with_token(
    server: str,
    token: str | None,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    timeout: float = TIMEOUT_SECONDS,
) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    call = urllib.request.Request(server.rstrip("/") + path, data, headers, method=method)
    try:
        with OPENER_REFUSING_REDIRECTS.open(call, timeout=timeout) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as refusal:
        if refusal.code >= 500:
            raise CloudUnreachableError(f"{server} is having trouble") from refusal
        kind = CloudSignedOutError if refusal.code == 401 else CloudRefusedError
        answer = answer_in(refusal)
        message = str(answer.get("error") or f"the server answered {refusal.code}")
        raise kind(message, answer) from refusal
    except (urllib.error.URLError, TimeoutError, OSError) as problem:
        raise CloudUnreachableError(f"{server} could not be reached") from problem


def answer_in(refusal: urllib.error.HTTPError) -> dict[str, Any]:
    try:
        answer = json.loads(refusal.read())
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def token_for(server: str, file: str = TOKENS_FILE) -> str | None:
    token = read_json(decreta_home() / file).get(server.rstrip("/"))
    return str(token) if token else None


def save_token(server: str, token: str, file: str = TOKENS_FILE) -> None:
    path = decreta_home() / file
    tokens = read_json(path)
    tokens[server.rstrip("/")] = token
    write_json(path, tokens)
    path.chmod(0o600)


def note_time_in(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(time.time()), encoding="utf-8")


def seconds_since_written(path: Path) -> float:
    last = read_text(path)
    return time.time() - float(last) if last else float("inf")


def read_text(path: Path) -> str | None:
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def read_json(path: Path) -> dict[str, Any]:
    text = read_text(path)
    if not text:
        return {}
    try:
        loaded = json.loads(text)
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_file_safely(path, json.dumps(data, indent=2) + "\n")
