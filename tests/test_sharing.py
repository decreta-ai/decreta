"""Alice and Bob each have their own machine: a clone of the code and a clone of the
decisions. Real pushes and pulls fire the hooks that setup installed."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.hooks import reply_to
from decreta.project import find_project
from decreta.sharing import branches_in_pre_push, share
from tests.conftest import git, new_clone

DECRETA = f'"{sys.executable}" "{Path(__file__).parent.parent / "bin" / "decreta"}"'


@pytest.fixture
def decisions_remote(tmp_path: Path) -> Path:
    bare = tmp_path / "decisions.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    return bare


def machine_of(
    person: str,
    remote: Path,
    decisions_remote: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    code = new_clone(remote, tmp_path / person / "code", f"{person}@example.com")
    monkeypatch.chdir(code)
    main(["setup", "--decisions-remote", str(decisions_remote), "--command", DECRETA])
    return code


def commit_only(code: Path, file_name: str) -> None:
    """Not `git add -A`, which would also commit each person's own setup files."""
    (code / file_name).write_text(file_name, encoding="utf-8")
    git(code, "add", file_name)
    git(code, "commit", "-qm", f"Change {file_name}")


def record(code: Path, monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.chdir(code)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins.", *arguments]) == 0


def titles_seen_from(code: Path) -> list[str]:
    folder = find_project(code).decisions_folder
    return sorted(
        path.read_text("utf-8").split("title: ")[1].split("\n")[0] for path in folder.glob("*.md")
    )


def test_a_decision_travels_with_the_code_push_and_arrives_with_the_pull(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    bob = machine_of("bob", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch)
    commit_only(alice, "db.py")

    git(alice, "push", "-q", "origin", "main")
    git(bob, "pull", "-q", "origin", "main")

    assert titles_seen_from(bob) == ["Use Postgres"]


def test_a_session_starts_with_decisions_pushed_since_the_last_pull(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    bob = machine_of("bob", remote, decisions_remote, tmp_path, monkeypatch)
    git(alice, "checkout", "-qb", "database")
    record(alice, monkeypatch)
    commit_only(alice, "db.py")
    git(alice, "push", "-q", "origin", "database")
    git(bob, "fetch", "-q")

    reply = reply_to("claude", "session-start", {"cwd": str(bob)})

    assert "Use Postgres" in json.dumps(reply)


def test_a_decision_about_unpushed_code_stays_on_its_authors_machine(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    bob = machine_of("bob", remote, decisions_remote, tmp_path, monkeypatch)
    git(alice, "checkout", "-qb", "secret-idea")
    record(alice, monkeypatch, "--title", "Rewrite it in Rust")
    git(alice, "checkout", "-qb", "other")
    record(alice, monkeypatch)
    commit_only(alice, "other.py")

    git(alice, "push", "-q", "origin", "other")
    monkeypatch.chdir(bob)
    main(["sync"])

    assert titles_seen_from(bob) == ["Use Postgres"]


def test_pushing_to_another_remote_or_deleting_a_branch_shares_nothing(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    fork = tmp_path / "fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(remote), str(fork)], check=True)
    git(alice, "remote", "add", "fork", str(fork))
    git(alice, "checkout", "-qb", "secret-idea")
    record(alice, monkeypatch)
    commit_only(alice, "idea.py")

    git(alice, "push", "-q", "fork", "secret-idea")
    git(alice, "push", "-q", "origin", "--delete", "nothing-here", check=False)

    assert git(decisions_remote, "log", "--all", "--oneline") == ""


def test_private_entries_never_leave_the_machine(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch, "--visibility", "private", "--title", "My hunch")
    record(alice, monkeypatch)
    commit_only(alice, "db.py")

    git(alice, "push", "-q", "origin", "main")

    shared = git(decisions_remote, "ls-tree", "--name-only", "main")
    assert "use-postgres" in shared
    assert "hunch" not in shared


def test_a_push_from_a_worktree_shares_into_the_decisions_repo_not_the_code(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    worktree = tmp_path / "alice" / "worktree"
    git(alice, "worktree", "add", "-q", str(worktree), "-b", "feature")
    (worktree / ".decreta" / "config.json").write_text(
        '{"project": "shop", "decisions": "../decisions"}', encoding="utf-8"
    )
    record(worktree, monkeypatch)
    commit_only(worktree, "feature.py")

    git(worktree, "push", "-q", "origin", "feature")

    assert "use-postgres" in git(decisions_remote, "ls-tree", "--name-only", "main")
    assert git(remote, "ls-tree", "--name-only", "feature").splitlines() == [
        ".decreta",
        "README.md",
        "feature.py",
    ]


def test_two_people_sharing_one_after_the_other_both_get_in(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    bob = machine_of("bob", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch)
    record(bob, monkeypatch, "--title", "Use Redis")

    assert share(find_project(alice)) == "Decisions shared"
    assert share(find_project(bob)) == "Decisions shared"
    monkeypatch.chdir(alice)
    main(["sync"])

    assert titles_seen_from(alice) == ["Use Postgres", "Use Redis"]


def test_an_update_to_a_shared_entry_travels_even_from_an_unpushed_branch(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    bob = machine_of("bob", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch)
    share(find_project(alice))
    monkeypatch.chdir(bob)
    main(["sync"])
    entry_id = next(find_project(bob).decisions_folder.glob("*.md")).stem
    git(bob, "checkout", "-qb", "rethink")

    main(["update", entry_id, "--title", "Use Postgres 17"])
    share(find_project(bob))
    monkeypatch.chdir(alice)
    main(["sync"])

    assert titles_seen_from(alice) == ["Use Postgres 17"]


def test_a_failing_decisions_remote_never_blocks_the_code_push(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch)
    commit_only(alice, "db.py")
    git(find_project(alice).decisions_folder, "remote", "set-url", "origin", str(tmp_path / "gone"))

    git(alice, "push", "-q", "origin", "main")

    assert git(remote, "log", "--oneline", "main").count("\n") == 1


def test_setup_leaves_an_existing_git_hook_alone_and_says_what_to_add(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    hook = alice / ".git" / "hooks" / "pre-push"
    hook.write_text("#!/bin/sh\nmake lint\n", encoding="utf-8")
    monkeypatch.chdir(alice)

    main(["setup", "--command", "decreta"])

    assert hook.read_text("utf-8") == "#!/bin/sh\nmake lint\n"
    assert (
        'add this line to it: decreta share --from-pre-push "$1" || true' in capsys.readouterr().out
    )


def test_decisions_inside_the_code_repo_need_no_sharing(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = alice / ".decreta" / "config.json"
    config.write_text('{"project": "shop", "decisions": ".decreta/decisions"}', encoding="utf-8")
    monkeypatch.chdir(alice)

    main(["setup"])

    assert not (alice / ".git" / "hooks" / "pre-push").exists()
    assert share(find_project(alice)).startswith("The decisions are not in a repo of their own")
    assert not (alice / ".decreta" / "decisions" / ".git").exists()


def test_decisions_inside_another_repo_are_never_committed_there(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(tmp_path, "init", "-q")
    monkeypatch.chdir(alice)

    main(["setup"])

    assert share(find_project(alice)).startswith("The decisions are not in a repo of their own")
    assert git(tmp_path, "status", "--porcelain", "--untracked-files=no") == ""
    assert not (tmp_path / "decisions" / ".git").exists()


def test_an_entry_file_that_no_longer_reads_is_never_shared(
    remote: Path, decisions_remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice = machine_of("alice", remote, decisions_remote, tmp_path, monkeypatch)
    record(alice, monkeypatch)
    share(find_project(alice))
    entry_file = next(find_project(alice).decisions_folder.glob("*.md"))
    entry_file.write_text("garbage", encoding="utf-8")

    assert share(find_project(alice)) == "Nothing new to share"


def test_the_pushed_branches_are_read_from_what_git_gives_the_pre_push_hook() -> None:
    lines = ["refs/heads/database 1a2b refs/heads/db 0000\n"]

    assert branches_in_pre_push("origin", lines) == {"database", "db"}
    assert branches_in_pre_push("fork", lines) == set()
    assert branches_in_pre_push("origin", [f"(delete) {'0' * 40} refs/heads/old 1a2b"]) == set()
