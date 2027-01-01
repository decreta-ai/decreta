"""`decreta setup`: connect a code repo to a project and install the hooks for each tool.

Existing settings in each tool's file are kept; only Decreta's own hooks are added, once.
"""

import json
from pathlib import Path
from typing import Any

from decreta import git
from decreta.project import CONFIG_FILE, Project
from decreta.sharing import NETWORK_TIMEOUT, has_its_own_repo

Settings = dict[str, Any]


TOOLS = ("claude", "codex", "cursor")


def set_up(
    code_root: Path,
    project: str,
    decisions: str,
    command: str,
    tools: list[str],
    cloud_server: str | None = None,
) -> list[Path]:
    write_config_if_missing(code_root, project, decisions, cloud_server)
    added = []
    if "claude" in tools:
        added.append(add_hooks(code_root / ".claude" / "settings.json", claude_code_hooks(command)))
    if "codex" in tools:
        added.append(add_hooks(code_root / ".codex" / "hooks.json", codex_hooks(command)))
    if "cursor" in tools:
        cursor_settings = code_root / ".cursor" / "hooks.json"
        added.append(add_hooks(cursor_settings, cursor_hooks(command), version=1))
    return added


def write_config_if_missing(
    code_root: Path, project: str, decisions: str, cloud_server: str | None
) -> None:
    config_path = code_root / CONFIG_FILE
    if config_path.exists():
        return
    config_path.parent.mkdir(parents=True, exist_ok=True)
    where = {"cloud": cloud_server.rstrip("/")} if cloud_server else {"decisions": decisions}
    config = json.dumps({"project": project, **where}, indent=2)
    config_path.write_text(config + "\n", encoding="utf-8")


def claude_code_hooks(command: str) -> Settings:
    return {
        "SessionStart": [command_group(f"{command} hook claude session-start")],
        "PreToolUse": [
            command_group(
                f"{command} hook claude before-tool",
                matcher="Edit|Write|MultiEdit|NotebookEdit|Bash",
            )
        ],
    }


def codex_hooks(command: str) -> Settings:
    return {
        "SessionStart": [command_group(f"{command} hook codex session-start")],
        "PreToolUse": [
            command_group(f"{command} hook codex before-tool", matcher="^(apply_patch|Bash)$")
        ],
    }


def cursor_hooks(command: str) -> Settings:
    return {
        "sessionStart": [{"command": f"{command} hook cursor session-start"}],
        "postToolUse": [{"command": f"{command} hook cursor after-tool"}],
    }


def command_group(command: str, matcher: str | None = None) -> Settings:
    group: Settings = {"hooks": [{"type": "command", "command": command, "timeout": 10}]}
    return {"matcher": matcher, **group} if matcher else group


def add_hooks(path: Path, hooks: Settings, version: int | None = None) -> Path:
    settings: Settings = json.loads(path.read_text("utf-8")) if path.exists() else {}
    if version is not None:
        settings.setdefault("version", version)
    existing = settings.setdefault("hooks", {})
    for event, groups in hooks.items():
        event_groups = existing.setdefault(event, [])
        event_groups.extend(group for group in groups if group not in event_groups)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return path


IGNORED_DECISIONS = "/.decreta/"
# Once the project is on Cloud its config is shared, and anything left beside it still is not.
IGNORED_BUT_THE_CONFIG = ["/.decreta/*", "!/.decreta/config.json"]
OUTSIDE_A_REPO = (
    "This folder is not a Git repo, so decisions are kept on this machine only and never "
    "committed. This setup cannot switch to a team directly: to share later, run "
    "`decreta setup` inside each repo, then ask your agent to move each decision into "
    "the right repo."
)
KEPT_HERE_ONLY = (
    "Decisions are kept in .decreta on this machine only, so they are lost with it. "
    "Run `decreta team` to share them through this repo."
)


def prepare_decisions_folder(project: Project, remote: str | None) -> str:
    """New projects keep decisions in .decreta, ignored by Git until `decreta team` shares
    them through the code repo. A separate decisions repo (`--decisions-remote`) is kept
    working for projects set up that way before."""
    folder = project.decisions_folder
    if remote is None and not is_a_repo(project.code_root):
        folder.mkdir(parents=True, exist_ok=True)
        return OUTSIDE_A_REPO
    if remote is None and is_inside_code_repo(project):
        folder.mkdir(parents=True, exist_ok=True)
        if is_shared_through_code_repo(project):
            return "Decisions in .decreta are shared through this repo"
        ignore_decisions(project.code_root)
        return KEPT_HERE_ONLY
    return prepare_decisions_repo(project, remote)


def prepare_decisions_repo(project: Project, remote: str | None) -> str:
    folder = project.decisions_folder
    if has_its_own_repo(project):
        return f"Decisions repo found at {folder}"
    enclosing = enclosing_repo(folder)
    if enclosing:
        return f"The decisions are inside the repo at {enclosing}; Decreta will not commit there"
    if remote and not folder.exists():
        cloned = git.run_git(
            folder.parent, "clone", "-q", remote, str(folder), timeout=NETWORK_TIMEOUT
        )
        if cloned is None:
            raise ValueError(f"Could not clone {remote}")
        return f"Decisions repo cloned into {folder}"
    folder.mkdir(parents=True, exist_ok=True)
    git.run_git(folder, "init", "-q", "-b", project.main_branch)
    if remote:
        git.run_git(folder, "remote", "add", "origin", remote)
    return f"Decisions repo created at {folder}"


def share_through_code_repo(project: Project) -> str:
    if project.cloud_server:
        raise ValueError("A cloud project's decisions are shared live through its server")
    if not is_a_repo(project.code_root):
        raise ValueError(OUTSIDE_A_REPO)
    if not is_inside_code_repo(project):
        raise ValueError(f"The decisions are in {project.decisions_folder}, outside this repo")
    gitignore = project.code_root / ".gitignore"
    if gitignore.exists():
        lines = gitignore.read_text("utf-8").splitlines()
        # The second kind is left by a project that was on Cloud and has come back.
        ignoring = (IGNORED_DECISIONS, *IGNORED_BUT_THE_CONFIG)
        kept = [line for line in lines if line not in ignoring]
        gitignore.write_text("".join(f"{line}\n" for line in kept), "utf-8")
    return (
        "Decisions in .decreta are now shared through this repo. Commit .decreta and push; "
        "teammates get the decisions when they pull, and each runs `decreta setup` once."
    )


def is_a_repo(folder: Path) -> bool:
    return git.repo_root(folder) is not None


def is_inside_code_repo(project: Project) -> bool:
    folder = project.decisions_folder.resolve()
    return git.repo_root(project.code_root) is not None and folder.is_relative_to(
        project.code_root.resolve()
    )


def is_shared_through_code_repo(project: Project) -> bool:
    """Shared once the config is committed: a teammate who cloned the repo has it tracked."""
    tracked = git.run_git(project.code_root, "ls-files", ".decreta")
    return bool(tracked)


def ignore_decisions(code_root: Path) -> None:
    gitignore = code_root / ".gitignore"
    lines = gitignore.read_text("utf-8").splitlines() if gitignore.exists() else []
    if IGNORED_DECISIONS not in lines:
        gitignore.write_text("".join(f"{line}\n" for line in [*lines, IGNORED_DECISIONS]), "utf-8")


def enclosing_repo(folder: Path) -> str | None:
    existing = next(path for path in (folder, *folder.parents) if path.exists())
    return git.repo_root(existing)


def add_git_hooks(project: Project, command: str) -> list[str]:
    """Hooks someone already has are left alone; setup says what to add to them instead.
    A cloud project keeps them too: pushing and merging change where a decision stands,
    which teammates learn from the stage this machine reports."""
    if not project.cloud_server and not has_its_own_repo(project):
        return []
    hooks_folder = project.code_root / (
        git.run_git(project.code_root, "rev-parse", "--git-path", "hooks") or ".git/hooks"
    )
    notes = []
    for hook, line in [
        ("pre-push", f'{command} share --from-pre-push "$1"'),
        ("post-merge", f"{command} sync"),
    ]:
        notes.append(add_git_hook(hooks_folder / hook, f"{line} || true"))
    return notes


def add_git_hook(path: Path, line: str) -> str:
    if path.exists() and line in path.read_text("utf-8", errors="replace"):
        return f"{path.name} hook already set up"
    if path.exists():
        return f"{path.name} hook exists; add this line to it: {line}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{line}\n", encoding="utf-8", newline="\n")
    path.chmod(0o755)
    return f"{path.name} hook added"
