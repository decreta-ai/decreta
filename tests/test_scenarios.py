"""A day of work for Alice and Bob, with a real Git remote. See TESTING.md, level 2.

Both clones point at the same decisions folder, standing in for the shared decisions repo.
"""

import json
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.context import context_for_session_start
from decreta.project import find_project
from tests.conftest import commit_a_change, git


def as_person(folder: Path, monkeypatch: pytest.MonkeyPatch, *command: str) -> None:
    monkeypatch.chdir(folder)
    assert main(list(command)) == 0


def what_the_agent_is_told(folder: Path) -> str:
    return context_for_session_start(find_project(folder), command="decreta")


def record_on_a_branch(alice: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(alice, "switch", "-q", "-c", "feature/queue")
    commit_a_change(alice, "queue.py")
    as_person(alice, monkeypatch, "record", "--title", "Use the queue", "--body", "Not direct.")


def test_a_decision_stays_with_alice_until_she_pushes(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record_on_a_branch(alice, monkeypatch)

    assert "Use the queue** [decision, yours, not pushed yet]" in what_the_agent_is_told(alice)
    assert "Use the queue" not in what_the_agent_is_told(bob)


def test_a_decision_made_before_the_branchs_first_commit_is_not_treated_as_merged(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(alice, "switch", "-q", "-c", "feature/queue")
    as_person(alice, monkeypatch, "record", "--title", "Use the queue", "--body", "Not direct.")

    assert "Use the queue" not in what_the_agent_is_told(bob)

    git(alice, "push", "-q", "origin", "feature/queue")
    git(bob, "fetch", "-q")

    assert "proposed on feature/queue, not merged yet" in what_the_agent_is_told(bob)


def test_a_decision_made_before_the_first_commit_survives_a_merge_and_branch_delete(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(alice, "switch", "-q", "-c", "feature/queue")
    as_person(alice, monkeypatch, "record", "--title", "Use the queue", "--body", "Not direct.")
    commit_a_change(alice, "queue.py")
    git(alice, "switch", "-q", "main")
    git(alice, "merge", "-q", "--no-ff", "--no-edit", "feature/queue")
    git(alice, "branch", "-q", "-D", "feature/queue")
    git(alice, "push", "-q", "origin", "main")
    git(bob, "fetch", "-q")

    assert "**Use the queue** [decision] (id:" in what_the_agent_is_told(bob)


def test_a_pull_request_merged_on_github_and_deleted_still_counts_as_merged(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(alice, "switch", "-q", "-c", "feature/queue")
    as_person(alice, monkeypatch, "record", "--title", "Use the queue", "--body", "Not direct.")
    commit_a_change(alice, "queue.py")
    git(alice, "switch", "-q", "main")
    message = "Merge pull request #12 from alice/feature/queue"
    git(alice, "merge", "-q", "--no-ff", "-m", message, "feature/queue")
    git(alice, "branch", "-q", "-D", "feature/queue")
    git(alice, "push", "-q", "origin", "main")
    git(bob, "fetch", "-q")

    assert "**Use the queue** [decision] (id:" in what_the_agent_is_told(bob)


def test_after_the_push_bob_sees_it_as_proposed_and_after_the_merge_as_current(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record_on_a_branch(alice, monkeypatch)
    git(alice, "push", "-q", "origin", "feature/queue")
    git(bob, "fetch", "-q")

    assert "proposed on feature/queue, not merged yet" in what_the_agent_is_told(bob)

    git(alice, "switch", "-q", "main")
    git(alice, "merge", "-q", "feature/queue")
    git(alice, "push", "-q", "origin", "main")
    git(bob, "fetch", "-q")

    assert "**Use the queue** [decision] (id:" in what_the_agent_is_told(bob)


def test_a_branch_deleted_without_merging_hides_its_decisions(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record_on_a_branch(alice, monkeypatch)
    git(alice, "push", "-q", "origin", "feature/queue")
    git(alice, "switch", "-q", "main")
    git(alice, "branch", "-q", "-D", "feature/queue")
    git(alice, "push", "-q", "origin", "--delete", "feature/queue")
    git(bob, "fetch", "-q", "--prune")

    assert "Use the queue" not in what_the_agent_is_told(bob)
    assert "Use the queue" not in what_the_agent_is_told(alice)


def test_a_private_decision_never_reaches_the_shared_folder(
    alice: Path, bob: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_person(
        alice,
        monkeypatch,
        "record",
        "--title",
        "My note",
        "--body",
        "Just me.",
        "--visibility",
        "private",
    )

    assert list((tmp_path / "decisions").glob("*.md")) == []
    assert "My note" in what_the_agent_is_told(alice)
    assert "My note" not in what_the_agent_is_told(bob)


def test_a_team_decision_is_hidden_from_people_outside_the_team(
    alice: Path, bob: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "decisions").mkdir()
    teams = {"payments": ["alice@example.com"], "search": ["bob@example.com"]}
    (tmp_path / "decisions" / "teams.json").write_text(json.dumps(teams), encoding="utf-8")

    as_person(
        alice,
        monkeypatch,
        "record",
        "--title",
        "Payments only",
        "--body",
        "Ours.",
        "--visibility",
        "team",
    )

    assert "Payments only" in what_the_agent_is_told(alice)
    assert "Payments only" not in what_the_agent_is_told(bob)


def test_bob_replaces_alices_decision_and_only_the_new_one_is_shown(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    as_person(alice, monkeypatch, "record", "--title", "Use REST", "--body", "Simple.")
    old_id = capsys.readouterr().out.strip()

    as_person(
        bob, monkeypatch, "record", "--title", "Use gRPC", "--body", "Faster.", "--replaces", old_id
    )

    told = what_the_agent_is_told(alice)
    assert "Use gRPC" in told
    assert "Use REST" not in told


def test_two_people_recording_at_once_keep_both_decisions(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_person(alice, monkeypatch, "record", "--title", "Same title", "--body", "Alice's.")
    as_person(bob, monkeypatch, "record", "--title", "Same title", "--body", "Bob's.")

    told = what_the_agent_is_told(alice)
    assert "Alice's." in told
    assert "Bob's." in told


def test_every_entry_keeps_its_date_author_contributors_and_source(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    as_person(
        alice,
        monkeypatch,
        "record",
        "--title",
        "Cache prices",
        "--body",
        "For speed.",
        "--source",
        "https://github.com/acme/shop/pull/7",
    )
    entry_id = capsys.readouterr().out.strip()
    as_person(bob, monkeypatch, "update", entry_id, "--body", "For speed and cost.")

    as_person(alice, monkeypatch, "show", entry_id)
    saved = next((alice.parent / "decisions").glob("*.md")).read_text("utf-8")

    assert "author: alice@example.com" in saved
    assert "contributors:\n  - bob@example.com" in saved
    assert "sources:\n  - https://github.com/acme/shop/pull/7" in saved
    assert "decided_at: 20" in saved


def test_a_merge_of_the_remote_branch_counts_as_merged_after_the_branch_is_deleted(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record_on_a_branch(alice, monkeypatch)
    git(alice, "push", "-q", "origin", "feature/queue")
    git(alice, "switch", "-q", "main")
    git(alice, "merge", "-q", "--no-ff", "--no-edit", "origin/feature/queue")
    git(alice, "branch", "-q", "-D", "feature/queue")
    git(alice, "push", "-q", "origin", "main", ":feature/queue")
    git(bob, "fetch", "-q", "--prune")

    assert "**Use the queue** [decision] (id:" in what_the_agent_is_told(bob)


def test_another_branch_with_the_same_name_does_not_make_a_dropped_decision_current(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(alice, "switch", "-q", "-c", "fix")
    as_person(alice, monkeypatch, "record", "--title", "Dropped idea", "--body", "Never merged.")
    git(alice, "switch", "-q", "main")
    git(alice, "branch", "-q", "-D", "fix")
    commit_a_change(alice, "unrelated.py")
    git(alice, "switch", "-q", "-c", "other")
    commit_a_change(alice, "other.py")
    git(alice, "switch", "-q", "main")
    git(alice, "merge", "-q", "--no-ff", "-m", "Merge pull request #9 from bob/fix", "other")
    git(alice, "push", "-q", "origin", "main")
    git(bob, "fetch", "-q")

    assert "Dropped idea" not in what_the_agent_is_told(bob)
