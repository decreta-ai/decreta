"""The project a code repo belongs to, read from `.decreta/config.json` at the repo root:

    {"project": "shop", "decisions": "../shop-decisions"}

`decisions` is the folder (usually its own Git repo) holding team and company entries. It
may also hold `teams.json`, mapping each team to its members' emails. A project shared
through Decreta Cloud names its server instead, `{"project": "shop", "cloud": "https://..."}`,
and its team and company entries are kept under `~/.decreta/cloud/<project>`. Private entries live
outside every repo, under `~/.decreta/private/<project>`, so Git can never share them.
"""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from decreta import git
from decreta.entry import Entry
from decreta.entry_folder import FolderContents, entry_with_id, read_folder
from decreta.visibility import Reader, can_see

CONFIG_FILE = Path(".decreta") / "config.json"
LONGEST_PROJECT_NAME = 100


class NotAnDecretaProjectError(Exception):
    pass


class InvalidProjectNameError(ValueError):
    pass


@dataclass(frozen=True)
class Project:
    name: str
    code_root: Path
    decisions_folder: Path
    private_folder: Path
    repo: str
    main_branch: str = "main"
    cloud_server: str | None = None

    def folder_for(self, entry: Entry) -> Path:
        return self.private_folder if entry.visibility == "private" else self.decisions_folder

    def is_decision_file(self, path: Path) -> bool:
        """Inside a decisions folder, not the folder itself, so Git work there is allowed."""
        resolved = path.resolve()
        return any(
            resolved != folder.resolve() and resolved.is_relative_to(folder.resolve())
            for folder in self.folders
        )

    @property
    def folders(self) -> tuple[Path, Path]:
        return self.decisions_folder, self.private_folder


def find_project(start: Path) -> Project:
    for folder in (start.resolve(), *start.resolve().parents):
        config_path = folder / CONFIG_FILE
        if config_path.is_file():
            return project_from_config(folder, json.loads(config_path.read_text("utf-8")))
    raise NotAnDecretaProjectError(f"No {CONFIG_FILE.as_posix()} in {start} or any folder above it")


def project_from_config(code_root: Path, config: dict[str, str]) -> Project:
    name = config["project"]
    raise_if_bad_project_name(name)
    cloud_server = config.get("cloud")
    if cloud_server:
        decisions_folder = folder_in_decreta_home("cloud", name)
    else:
        decisions_folder = (code_root / config["decisions"]).resolve()
    return Project(
        name=name,
        code_root=code_root,
        decisions_folder=decisions_folder,
        cloud_server=cloud_server,
        private_folder=folder_in_decreta_home("private", name),
        repo=git.repo_name(code_root),
        main_branch=config.get("main_branch", "main"),
    )


def raise_if_bad_project_name(name: str) -> None:
    """The name comes from a checked-in file anyone can change and becomes part of a path,
    so a name like '../x' must never move private entries somewhere Git would share."""
    is_plain_name = (
        isinstance(name, str)
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) is not None
        and ".." not in name
    )
    if not is_plain_name or len(name) > LONGEST_PROJECT_NAME:
        raise InvalidProjectNameError(
            f"The project name {name!r} is not allowed: use 1 to {LONGEST_PROJECT_NAME} "
            "letters, digits, '.', '_' or '-', starting with a letter or digit, without '..'"
        )


def folder_in_decreta_home(kind: str, name: str) -> Path:
    home = decreta_home().resolve()
    folder = (home / kind / name).resolve()
    if not folder.is_relative_to(home / kind):
        raise InvalidProjectNameError(f"The project name {name!r} leads outside {home / kind}")
    return folder


def decreta_home() -> Path:
    return Path(os.environ.get("DECRETA_HOME", Path.home() / ".decreta"))


def everything_in(project: Project) -> FolderContents:
    contents = FolderContents()
    for folder in project.folders:
        folder_contents = read_folder(folder)
        contents.entries += folder_contents.entries
        contents.unreadable_files |= folder_contents.unreadable_files
    return contents


def current_reader(project: Project) -> Reader:
    email = os.environ.get("DECRETA_USER") or git.user_email(project.code_root) or "unknown"
    return Reader(email, teams=teams_of(email, project))


def teams_of(email: str, project: Project) -> tuple[str, ...]:
    teams_file = project.decisions_folder / "teams.json"
    if not teams_file.is_file():
        return ()
    members_by_team: dict[str, list[str]] = json.loads(teams_file.read_text("utf-8"))
    return tuple(team for team, members in members_by_team.items() if email in members)


def entry_visible_to(project: Project, reader: Reader, entry_id: str) -> Entry | None:
    for folder in project.folders:
        entry = entry_with_id(folder, entry_id)
        if entry and can_see(reader, entry):
            return entry
    return None
