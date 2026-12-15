"""Sharing: the decisions repo travels with the code.

When code is pushed to origin, the entries about pushed code are committed and pushed to
the decisions repo. When code is pulled, the decisions repo is pulled too. Private entries
live outside every repo, so they never travel. An entry about a branch nobody has pushed
stays on its author's machine until that branch is pushed.
"""

from collections.abc import Iterable
from pathlib import Path

from decreta import cloud, git
from decreta.entry import Entry
from decreta.entry_folder import file_for, read_folder
from decreta.project import Project, current_reader

NETWORK_TIMEOUT = 60
# A code push waits for this, so it is kept short.
PUSH_TIMEOUT = 15


def share(project: Project, pushed_branches: Iterable[str] = ()) -> str:
    if project.cloud_server:
        return cloud.catch_up(project)
    folder = project.decisions_folder
    if not has_its_own_repo(project):
        return "The decisions are not in a repo of their own, so there is nothing to share"
    email = current_reader(project).email
    files = files_ready_to_share(project, set(pushed_branches))
    if files:
        git.run_git(folder, "add", "--", *files)
    if has_staged_changes(folder) and not committed(folder, email):
        return "Could not commit the decisions; check the decisions repo"
    if not git.has_ref(folder, "HEAD"):
        return "Nothing to share yet"
    if not git.run_git(folder, "remote"):
        return "Decisions committed; the decisions repo has no remote yet"
    if not has_commits_to_push(folder):
        return "Nothing new to share"
    problem = catch_up_with_remote(folder, email, PUSH_TIMEOUT)
    if problem:
        return problem
    if git.run_git(folder, "push", "-q", "origin", "HEAD", timeout=PUSH_TIMEOUT) is None:
        return "Could not push the decisions repo; your code push goes on"
    return "Decisions shared"


def sync(project: Project, timeout: int = NETWORK_TIMEOUT) -> str:
    if project.cloud_server:
        return cloud.catch_up(project)
    if not has_its_own_repo(project):
        return "The decisions are not in a repo of their own, so there is nothing to pull"
    if not git.run_git(project.decisions_folder, "remote"):
        return "The decisions repo has no remote to pull from"
    email = current_reader(project).email
    problem = catch_up_with_remote(project.decisions_folder, email, timeout)
    return problem or "Decisions up to date"


def has_its_own_repo(project: Project) -> bool:
    """The decisions folder must be the top of its own repo; a folder inside the code repo,
    or inside any other repo, is never committed or pushed by Decreta."""
    decisions_repo = git.repo_root(project.decisions_folder)
    return decisions_repo is not None and (
        Path(decisions_repo).resolve() == project.decisions_folder.resolve()
    )


def files_ready_to_share(project: Project, pushed_branches: set[str]) -> list[str]:
    """Changes to files already shared always go, so anyone's update travels. New entries
    wait for their code. Only changed files are named, which keeps the command short."""
    folder = project.decisions_folder
    deleted = files_listed(folder, "--deleted")
    changed = files_listed(folder, "--modified") - deleted
    new = files_listed(folder, "--others", "--exclude-standard")
    readable = [(file_for(folder, entry.id).name, entry) for entry in read_folder(folder).entries]
    ready = [
        name
        for name, entry in readable
        if name in changed or (name in new and is_code_pushed(project, entry, pushed_branches))
    ]
    teams = ["teams.json"] if "teams.json" in changed | new else []
    return [*sorted(deleted), *ready, *teams]


def files_listed(folder: Path, *kinds: str) -> set[str]:
    return set((git.run_git(folder, "ls-files", *kinds) or "").splitlines())


def is_code_pushed(project: Project, entry: Entry, pushed_branches: set[str]) -> bool:
    if entry.repo not in (None, project.repo):
        return False
    if entry.branch in (None, project.main_branch) or entry.branch in pushed_branches:
        return True
    return git.has_ref(project.code_root, f"refs/remotes/origin/{entry.branch}")


def has_staged_changes(folder: Path) -> bool:
    return bool(git.run_git(folder, "diff", "--cached", "--name-only"))


def committed(folder: Path, email: str) -> bool:
    message = ("-m", "Share decisions")
    return git.run_git(folder, *identity_of(email), "commit", "-q", *message) is not None


def identity_of(email: str) -> tuple[str, ...]:
    """Commits and rebases in the decisions repo carry the reader's name, even on a machine
    with no Git identity set up."""
    return ("-c", f"user.email={email}", "-c", f"user.name={email.split('@')[0]}")


def has_commits_to_push(folder: Path) -> bool:
    upstream = upstream_of(folder)
    if upstream is None or not git.has_ref(folder, upstream):
        return True
    return git.run_git(folder, "rev-list", "--count", f"{upstream}..HEAD") not in (None, "0")


def upstream_of(folder: Path) -> str | None:
    branch = git.current_branch(folder)
    return f"refs/remotes/origin/{branch}" if branch else None


def catch_up_with_remote(folder: Path, email: str, timeout: int) -> str | None:
    """Rebase onto the remote, so two people sharing one after the other both get in. On a
    conflict nothing is lost: the rebase is undone and the local commits wait."""
    if is_rebase_in_progress(folder):
        return f"A rebase is unfinished in {folder}; finish it or run `git rebase --abort`"
    upstream = upstream_of(folder)
    if upstream is None:
        return "The decisions repo is not on a branch; check it out again"
    if git.run_git(folder, "fetch", "-q", "origin", timeout=timeout) is None:
        return "Could not reach the decisions repo's remote"
    if not git.has_ref(folder, upstream):
        return None
    if not git.has_ref(folder, "HEAD"):
        return take_first_commits(folder, upstream)
    rebase = ("rebase", "-q", "--autostash", upstream)
    if git.run_git(folder, *identity_of(email), *rebase, timeout=timeout) is None:
        git.run_git(folder, "rebase", "--abort")
        return "Your decisions conflict with someone else's; resolve it in the decisions repo"
    return None


def is_rebase_in_progress(folder: Path) -> bool:
    for state in ("rebase-merge", "rebase-apply"):
        path = git.run_git(folder, "rev-parse", "--git-path", state)
        if path and (folder / path).exists():
            return True
    return False


def take_first_commits(folder: Path, upstream: str) -> str | None:
    """A clone of a remote that was empty has nothing to rebase yet."""
    if git.run_git(folder, "merge", "-q", "--ff-only", upstream) is None:
        return "Could not take in the decisions repo's first commits"
    return None


def branches_in_pre_push(remote: str, lines: Iterable[str]) -> set[str]:
    """Git gives a pre-push hook one line per ref: local ref, local commit, remote ref,
    remote commit. Only pushes to origin, the team's remote, share anything, and deleting
    a branch pushes no code."""
    if remote != "origin":
        return set()
    branches = set()
    for line in lines:
        local_ref, local_commit, remote_ref, _ = line.split()
        is_deleting = set(local_commit) == {"0"}
        if not is_deleting:
            branches.add(local_ref.removeprefix("refs/heads/"))
            branches.add(remote_ref.removeprefix("refs/heads/"))
    return branches
