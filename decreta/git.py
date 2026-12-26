"""The few questions Decreta asks Git, each answered by one quick git command."""

import os
import subprocess
from datetime import datetime
from pathlib import Path

from decreta.entry_file import with_utc_written_out
from decreta.stage import CodeState

# The location variables from `git rev-parse --local-env-vars`. Git sets some of them for its
# own hooks, and left in place they would point every command at that hook's repo, whatever
# `-C` says. Config variables stay, since people set proxies and credentials that way.
REPO_VARIABLES = (
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_OBJECT_DIRECTORY",
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_IMPLICIT_WORK_TREE",
    "GIT_GRAFT_FILE",
    "GIT_INDEX_FILE",
    "GIT_PREFIX",
    "GIT_SHALLOW_FILE",
    "GIT_COMMON_DIR",
)


def run_git(root: Path, *arguments: str, timeout: int = 5) -> str | None:
    """None when Git is missing, the folder is not a repo, or the command fails, so a hook
    never breaks a session just because Git could not answer."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=environment_for_git(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def environment_for_git() -> dict[str, str]:
    """No repo variables from a calling hook, and never a password prompt mid-push."""
    environment = {name: value for name, value in os.environ.items() if name not in REPO_VARIABLES}
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return environment


def repo_root(folder: Path) -> str | None:
    return run_git(folder, "rev-parse", "--show-toplevel")


def repo_name(root: Path) -> str:
    """The remote's name, e.g. 'shop' for git@github.com:acme/shop.git, so every clone of a
    repo agrees on it. Falls back to the folder name when there is no remote."""
    url = run_git(root, "remote", "get-url", "origin")
    return Path(url.rstrip("/")).stem if url else root.name


def user_email(root: Path) -> str | None:
    return run_git(root, "config", "user.email") or None


def current_branch(root: Path) -> str | None:
    return run_git(root, "symbolic-ref", "--short", "HEAD")


def commits_that_touched(root: Path, path: str) -> list[str]:
    """Oldest first, so a decision's history reads start to end."""
    found = run_git(root, "log", "--follow", "--format=%H", "--reverse", "--", path)
    return found.splitlines() if found else []


def content_at_commit(root: Path, commit: str, path: str) -> str | None:
    return run_git(root, "show", f"{commit}:{path}")


def base_commit(root: Path, main_branch: str) -> str | None:
    """Where the current branch left main. Decisions are often made before the branch has
    a commit of its own, so this, not HEAD, is what an entry remembers."""
    return run_git(root, "merge-base", "HEAD", main_ref(root, main_branch))


def has_ref(root: Path, ref: str) -> bool:
    return run_git(root, "rev-parse", "--verify", "--quiet", ref) is not None


def is_ancestor(root: Path, commit: str, ref: str) -> bool:
    return run_git(root, "merge-base", "--is-ancestor", commit, ref) is not None


def main_ref(root: Path, main_branch: str) -> str:
    remote_main = f"refs/remotes/origin/{main_branch}"
    return remote_main if has_ref(root, remote_main) else f"refs/heads/{main_branch}"


def file_names_on_main(root: Path, folder: Path, main_branch: str) -> set[str]:
    """The names of the files in `folder` as main holds it, empty when main or the folder
    is missing there."""
    try:
        relative = folder.resolve().relative_to(root.resolve())
    except ValueError:
        return set()
    listed = run_git(
        root, "ls-tree", "-r", "--name-only", main_ref(root, main_branch), "--", str(relative)
    )
    return {Path(line).name for line in (listed or "").splitlines() if line}


def code_state(root: Path, branch: str, base: str | None, main_branch: str) -> CodeState:
    main = main_ref(root, main_branch)
    tips = [
        ref
        for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}")
        if has_ref(root, ref)
    ]
    if not tips:
        is_merged = base is not None and was_merged_by_name(root, branch, base, main)
        return CodeState(is_merged_into_main=is_merged, is_branch_deleted=True)
    return CodeState(
        is_branch_pushed=f"refs/remotes/origin/{branch}" in tips,
        is_merged_into_main=any(is_merged_tip(root, tip, base, main) for tip in tips),
    )


def is_merged_tip(root: Path, tip: str, base: str | None, main: str) -> bool:
    """A branch that has no commit of its own yet sits on main without being merged."""
    return (base is None or has_commits_after(root, base, tip)) and is_ancestor(root, tip, main)


def was_merged_by_name(root: Path, branch: str, base: str, main: str) -> bool:
    """Once a branch is deleted, its merge commit on main is the only trace left. GitHub
    writes "Merge pull request #12 from owner/branch"; Git writes "Merge branch 'branch'"
    or "Merge remote-tracking branch 'origin/branch'". The merged side must also have left
    main exactly at the entry's base, so another branch with the same name does not count.
    Squash merges, rebase merges and custom merge messages leave no such trace."""
    merges = run_git(root, "log", "--merges", "--format=%H %s", f"{base}..{main}") or ""
    for merge in merges.splitlines():
        commit, _, subject = merge.partition(" ")
        forked_at = run_git(root, "merge-base", f"{commit}^1", f"{commit}^2")
        if names_branch(subject, branch) and forked_at == base:
            return True
    return False


def names_branch(subject: str, branch: str) -> bool:
    return (
        subject.endswith((f"/{branch}", f" {branch}"))
        or f"'{branch}'" in subject
        or (f"/{branch}'" in subject)
    )


def code_on_main(root: Path, main_branch: str) -> tuple[bool, datetime | None]:
    """Whether this machine's main has commits GitHub's lacks, and when it last pushed main."""
    if not has_unpushed_commits(root, main_branch):
        return False, None
    return True, last_push_time(root, main_branch)


def has_unpushed_commits(root: Path, branch: str) -> bool:
    remote = f"refs/remotes/origin/{branch}"
    return has_ref(root, remote) and has_commits_after(root, remote, f"refs/heads/{branch}")


def last_push_time(root: Path, branch: str) -> datetime | None:
    """When this machine last pushed the branch, from Git's own log of the remote ref. A
    commit's date says when it was written, and a fetch says when a teammate pushed, so
    neither tells whether this machine's code has reached GitHub."""
    moves = run_git(
        root,
        "log",
        "-g",
        "--format=%gs%x09%gd",
        "--date=iso-strict",
        f"refs/remotes/origin/{branch}",
    )
    for move in (moves or "").splitlines():
        subject, _, selector = move.partition("\t")
        if subject.startswith("update by push") and "@{" in selector:
            pushed_at = selector.split("@{", 1)[1].rstrip("}")
            return datetime.fromisoformat(with_utc_written_out(pushed_at))
    return None


def has_commits_after(root: Path, base: str, ref: str) -> bool:
    return run_git(root, "rev-list", "--count", f"{base}..{ref}") not in (None, "0")
