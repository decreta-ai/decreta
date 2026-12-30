from pathlib import Path

import pytest

from decreta.cli import main
from decreta.entry import Entry
from decreta.entry_folder import entry_with_id, read_folder
from decreta.project import Project, current_reader, entry_visible_to, find_project
from tests.conftest import commit_a_change, git


@pytest.fixture
def an_entry_id(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> str:
    monkeypatch.chdir(alice)
    main(["record", "--title", "Use Postgres", "--body", "Relational data."])
    return capsys.readouterr().out.strip()


def test_an_update_keeps_the_id_and_records_why(alice: Path, an_entry_id: str) -> None:
    assert (
        main(
            [
                "update",
                an_entry_id,
                "--body",
                "Relational data, and joins.",
                "--why",
                "Reports need joins",
            ]
        )
        == 0
    )

    entry = entry_with_id(alice.parent / "decisions", an_entry_id)
    assert entry is not None
    assert entry.body == "Relational data, and joins."
    assert entry.why_changed == "Reports need joins"
    assert entry.title == "Use Postgres"


def test_a_locked_entry_cannot_be_updated_or_replaced(
    an_entry_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["lock", an_entry_id])

    assert main(["update", an_entry_id, "--body", "Changed."]) == 1
    assert main(["record", "--title", "Use Mongo", "--body", "x", "--replaces", an_entry_id]) == 1
    assert "is a decree, locked; a person must unlock it first" in capsys.readouterr().err


def test_an_unlocked_entry_can_be_changed_again(an_entry_id: str) -> None:
    main(["lock", an_entry_id])
    main(["unlock", an_entry_id])

    assert main(["update", an_entry_id, "--body", "Changed."]) == 0


def test_an_unknown_id_is_reported(an_entry_id: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["update", "no-such-entry", "--body", "x"]) == 1
    assert "No entry 'no-such-entry'" in capsys.readouterr().err


def test_a_team_entry_needs_a_team_when_the_person_is_in_none(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)

    assert main(["record", "--title", "T", "--body", "B", "--visibility", "team"]) == 1
    assert "--team" in capsys.readouterr().err


def test_outside_a_project_the_command_explains_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)

    assert main(["list"]) == 1
    assert "No .decreta/config.json" in capsys.readouterr().err


def test_list_with_a_path_shows_only_entries_about_it(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    main(["record", "--title", "About checkout", "--body", "B", "--path", "checkout.py"])
    main(["record", "--title", "About billing", "--body", "B", "--path", "billing.py"])
    capsys.readouterr()

    assert main(["list", "--path", "checkout.py"]) == 0

    out = capsys.readouterr().out
    assert "About checkout" in out
    assert "About billing" not in out


def test_the_graph_command_writes_an_html_file_naming_its_entries(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys)
    out = tmp_path / "out.html"

    assert main(["graph", "--out", str(out)]) == 0

    html = out.read_text(encoding="utf-8")
    assert entry.title in html
    assert entry.id in html
    assert f"Wrote {out}" in capsys.readouterr().out


def test_record_takes_tags_and_update_adds_more(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys, "--tag", "Auth", "--tag", "auth")

    assert entry.tags == ("auth",)

    main(["update", entry.id, "--tag", "hooks"])
    updated = entry_with_id(alice.parent / "decisions", entry.id)
    assert updated is not None
    assert updated.tags == ("auth", "hooks")


def test_related_takes_only_ids_the_person_can_see_and_update_adds_more(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    first = recorded(alice, capsys)
    second = recorded(alice, capsys, "--related", first.id)
    third = recorded(alice, capsys)

    assert second.related == (first.id,)
    assert main(["record", "--title", "T", "--body", "B", "--related", "no-such-entry"]) == 1
    assert "No entry 'no-such-entry'" in capsys.readouterr().err

    main(["record", "--title", "Mine", "--body", "B", "--visibility", "private"])
    private_id = capsys.readouterr().out.splitlines()[0]
    assert main(["record", "--title", "T", "--body", "B", "--related", private_id]) == 1
    assert "so a company entry cannot name it" in capsys.readouterr().err
    assert main(["update", second.id, "--related", private_id]) == 1
    args = ["record", "--title", "T", "--body", "B", "--visibility", "private"]
    assert main([*args, "--related", first.id]) == 0

    main(["update", second.id, "--related", third.id])
    updated = entry_with_id(alice.parent / "decisions", second.id)
    assert updated is not None
    assert updated.related == (first.id, third.id)


def test_list_brief_is_just_the_id_and_title_no_body(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys, "--body", "A body that should not appear in brief output.")

    assert main(["list", "--brief"]) == 0

    out = capsys.readouterr().out.strip()
    assert out == f"{entry.id}: {entry.title}"


def recorded(alice: Path, capsys: pytest.CaptureFixture[str], *options: str) -> Entry:
    assert main(["record", "--title", "T", "--body", "B", *options]) == 0
    entry = entry_with_id(alice.parent / "decisions", capsys.readouterr().out.splitlines()[0])
    assert entry is not None
    return entry


def test_an_entry_remembers_its_repo_branch_and_where_the_branch_left_main(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    main_tip = git(alice, "rev-parse", "HEAD")
    git(alice, "switch", "-q", "-c", "feature/x")
    commit_a_change(alice, "x.py")

    entry = recorded(alice, capsys)

    assert entry.repo == "remote"
    assert entry.branch == "feature/x"
    assert entry.base_commit == main_tip


def stage_shown_for(entry: Entry, capsys: pytest.CaptureFixture[str]) -> str:
    assert main(["show", entry.id]) == 0
    return capsys.readouterr().out


def test_a_decision_on_main_is_current_until_code_after_it_waits_to_be_pushed(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys)
    assert "not pushed yet" not in stage_shown_for(entry, capsys)

    commit_a_change(alice, "code.py")
    assert "yours, not pushed yet" in stage_shown_for(entry, capsys)

    git(alice, "push", "-q", "origin", "main")
    assert "not pushed yet" not in stage_shown_for(entry, capsys)

    commit_a_change(alice, "later.py")
    assert "not pushed yet" not in stage_shown_for(entry, capsys)


def test_a_pushed_decision_on_main_stays_current_when_code_was_committed_before_it(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2001-01-01T00:00:00Z")
    commit_a_change(alice, "code.py")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    entry = recorded(alice, capsys)
    git(alice, "push", "-q", "origin", "main")

    commit_a_change(alice, "unrelated.py")

    assert "not pushed yet" not in stage_shown_for(entry, capsys)


def test_a_teammates_push_does_not_count_as_your_code_reaching_main(
    alice: Path, bob: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys)
    commit_a_change(alice, "mine.py")
    commit_a_change(bob, "theirs.py")
    git(bob, "push", "-q", "origin", "main")

    git(alice, "fetch", "-q", "origin")

    assert "yours, not pushed yet" in stage_shown_for(entry, capsys)


def test_update_adds_the_commit_the_code_went_in_as_a_source(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    entry = recorded(alice, capsys, "--source", "https://example.com/ticket/1")

    assert main(["update", entry.id, "--source", "commit:3fa9c21"]) == 0
    assert main(["update", entry.id, "--source", "commit:3fa9c21"]) == 0

    updated = entry_with_id(alice.parent / "decisions", entry.id)
    assert updated is not None
    assert updated.sources == ("https://example.com/ticket/1", "commit:3fa9c21")


def test_recording_on_a_detached_head_is_refused(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    git(alice, "switch", "-q", "--detach")

    assert main(["record", "--title", "T", "--body", "B"]) == 1
    assert "Check out a branch first" in capsys.readouterr().err


def test_paths_are_stored_relative_to_the_repo_whatever_folder_you_are_in(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (alice / "src").mkdir()
    monkeypatch.chdir(alice / "src")

    assert recorded(alice, capsys, "--path", "pay.py").paths == ("src/pay.py",)


def test_a_bad_id_gives_a_clean_error_rather_than_a_traceback(
    an_entry_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["show", "../escape"]) == 1
    assert capsys.readouterr().err.startswith("decreta: ")


def test_a_broken_entry_file_gives_a_clean_error(
    alice: Path, an_entry_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    (alice.parent / "decisions" / f"{an_entry_id}.md").write_text("broken", encoding="utf-8")

    assert main(["show", an_entry_id]) == 1
    assert capsys.readouterr().err.startswith("decreta: ")


def test_a_decision_records_the_claude_session_that_made_it(
    project: Project, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(project.code_root)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "abc-123")
    main(["record", "--title", "Use the queue", "--body", "Retries."])
    entry_id = capsys.readouterr().out.strip()

    entry = entry_visible_to(project, current_reader(project), entry_id)

    assert entry is not None
    assert entry.contributors == ("claude-session:abc-123",)


def topics_of(alice: Path) -> dict[str, list[str]]:
    topics = [one for one in entries_in(alice) if one.type == "topic"]
    return {topic.title: list(topic.related) for topic in topics if topic.related}


def entries_in(alice: Path) -> list[Entry]:
    return read_folder(find_project(alice).decisions_folder).entries


def test_a_decision_moves_between_topics_by_name_even_when_locked(
    alice: Path, an_entry_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["lock", an_entry_id]) == 0
    decision = next(one for one in entries_in(alice) if one.id == an_entry_id)

    assert main(["update", an_entry_id, "--topic", "Payments"]) == 0
    assert topics_of(alice) == {"Payments": [an_entry_id]}
    # On no branch, so it does not go when this branch is deleted.
    assert [one.branch for one in entries_in(alice) if one.type == "topic"] == [None]
    assert main(["update", an_entry_id, "--topic", "Queues"]) == 0
    assert topics_of(alice) == {"Queues": [an_entry_id]}
    assert main(["update", an_entry_id, "--topic", "payments"]) == 0
    assert topics_of(alice) == {"Payments": [an_entry_id]}
    assert len([one for one in entries_in(alice) if one.type == "topic"]) == 2
    assert main(["update", an_entry_id, "--no-topic"]) == 0
    assert topics_of(alice) == {}
    assert decision in entries_in(alice)


def test_a_private_decision_is_never_named_by_a_topic(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    main(["record", "--title", "Mine", "--body", "Why.", "--visibility", "private"])
    entry_id = capsys.readouterr().out.split()[0]

    assert main(["update", entry_id, "--topic", "Payments"]) == 1
    assert "A private decision cannot be in a topic" in capsys.readouterr().err
    assert entries_in(alice) == []
