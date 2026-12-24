import os
import stat
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.entry import Entry, new_entry
from decreta.entry_folder import entry_with_id
from decreta.project import Project, find_project
from decreta.topics import Filing, NewTopic, filing_from, prompt_for, save_all
from tests.conftest import git
from tests.helpers import an_entry

TOPIC = an_entry(id="topic-search", type="topic", title="Search")
ENTRY = an_entry(id="use-fts5", title="Use FTS5 for search")

needs_a_shell = pytest.mark.skipif(os.name == "nt", reason="the fake claude is a shell script")


def test_a_reply_adds_to_an_existing_topic_and_creates_a_new_one() -> None:
    reply = "ADD topic-search use-fts5\nNEW Hooks | How agents are told things | hook-a hook-b\n"

    filing = filing_from(reply, [TOPIC], {"use-fts5", "hook-a", "hook-b"})

    assert filing == Filing(
        additions={"topic-search": ["use-fts5"]},
        new_topics=[NewTopic("Hooks", "How agents are told things", ["hook-a", "hook-b"])],
    )
    assert filing.filed_count == 3


def test_ids_decreta_did_not_send_are_ignored() -> None:
    reply = "ADD invented-topic use-fts5\nADD topic-search invented-entry\nNEW T | S | nope\n"

    assert filing_from(reply, [TOPIC], {"use-fts5"}) == Filing()


def test_an_entry_is_filed_once_even_if_the_reply_names_it_twice() -> None:
    reply = "ADD topic-search use-fts5 use-fts5\nNEW Other | Summary | use-fts5\n"

    filing = filing_from(reply, [TOPIC], {"use-fts5"})

    assert filing.additions == {"topic-search": ["use-fts5"]}
    assert filing.new_topics == []


def test_a_new_topic_named_like_an_existing_or_another_new_one_joins_it() -> None:
    reply = "NEW search | S | use-fts5\nNEW Hooks | S | a\nNEW hooks | S | b\n"

    filing = filing_from(reply, [TOPIC], {"use-fts5", "a", "b"})

    assert filing.additions == {"topic-search": ["use-fts5"]}
    assert filing.new_topics == [NewTopic("Hooks", "S", ["a", "b"])]


def test_a_locked_topic_is_never_given_members() -> None:
    assert filing_from("ADD topic-search use-fts5", [], {"use-fts5"}) == Filing()


def test_a_new_topic_named_like_a_locked_one_is_dropped_not_duplicated() -> None:
    assert filing_from("NEW Search | S | use-fts5", [], {"use-fts5"}, {"search"}) == Filing()


def test_an_invalid_entry_in_a_filing_means_nothing_is_written(tmp_path: Path) -> None:
    project = Project("p", tmp_path, tmp_path / "decisions", tmp_path / "private", "repo")
    valid = an_entry(id="valid")
    invalid = an_entry(id="../escape")

    with pytest.raises(ValueError):
        save_all(project, [valid, invalid])

    assert not (tmp_path / "decisions").exists()


def test_a_new_topic_with_an_overlong_title_is_dropped() -> None:
    assert filing_from(f"NEW {'x' * 300} | S | use-fts5", [], {"use-fts5"}) == Filing()


def test_a_new_topic_needs_a_title_a_summary_and_members() -> None:
    reply = "NEW | Summary | use-fts5\nNEW Title |  | use-fts5\nNEW Title | Summary\nprose\n"

    assert filing_from(reply, [], {"use-fts5"}) == Filing()


def test_the_prompt_sends_titles_only() -> None:
    prompt = prompt_for([TOPIC], [ENTRY])

    assert "topic-search: Search" in prompt
    assert "use-fts5: Use FTS5 for search" in prompt
    assert ENTRY.body.strip() not in prompt


def a_fake_claude(tmp_path: Path, reply: str) -> Path:
    """Records the prompt it was given and prints a fixed reply."""
    folder = tmp_path / "bin"
    folder.mkdir()
    claude = folder / "claude"
    claude.write_text(
        f"#!/bin/sh\ncat > {tmp_path / 'prompt.txt'}\nprintf '%s\\n' '{reply}'\n",
        encoding="utf-8",
    )
    claude.chmod(claude.stat().st_mode | stat.S_IEXEC)
    return folder


def recorded(alice: Path, capsys: pytest.CaptureFixture[str], *options: str) -> Entry:
    assert main(["record", "--body", "B", *options]) == 0
    entry = entry_with_id(alice.parent / "decisions", capsys.readouterr().out.splitlines()[0])
    assert entry is not None
    return entry


def a_topic(alice: Path, title: str, related: tuple[str, ...] = ()) -> Entry:
    """Decreta makes topics itself, so a test writes one the way `decreta topics` does."""
    topic = new_entry("topic", title, "B", "company", "alice@example.com", related=related)
    save_all(find_project(alice), [topic])
    return topic


def topics_in(folder: Path) -> list[Entry]:
    entries = [entry_with_id(folder, path.stem) for path in folder.glob("*.md")]
    return [entry for entry in entries if entry is not None and entry.type == "topic"]


@needs_a_shell
def test_topics_files_company_entries_into_a_new_topic_and_never_sends_private_ones(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    shared = recorded(alice, capsys, "--title", "Use FTS5 for search")
    main(["record", "--title", "My secret plan", "--body", "B", "--visibility", "private"])
    capsys.readouterr()
    fake = a_fake_claude(tmp_path, f"NEW Search | How entries are found | {shared.id}")
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")

    assert main(["topics"]) == 0

    assert "Entries filed into topics: 1; new topics: 1" in capsys.readouterr().out
    prompt = (tmp_path / "prompt.txt").read_text(encoding="utf-8")
    assert "Use FTS5 for search" in prompt
    assert "My secret plan" not in prompt
    (topic,) = topics_in(alice.parent / "decisions")
    assert topic.title == "Search"
    assert topic.related == (shared.id,)
    assert topic.visibility == "company"


@needs_a_shell
def test_topics_adds_new_entries_to_an_existing_topic_and_skips_filed_ones(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    filed = recorded(alice, capsys, "--title", "Already filed")
    topic = a_topic(alice, "Search", related=(filed.id,))
    new = recorded(alice, capsys, "--title", "Rank by keyword first")
    fake = a_fake_claude(tmp_path, f"ADD {topic.id} {new.id}")
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")

    assert main(["topics"]) == 0

    prompt = (tmp_path / "prompt.txt").read_text(encoding="utf-8")
    assert "Already filed" not in prompt.split("Entries in no topic yet")[1]
    grown = entry_with_id(alice.parent / "decisions", topic.id)
    assert grown is not None
    assert grown.related == (filed.id, new.id)


def test_topics_without_claude_says_so(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    recorded(alice, capsys, "--title", "Use FTS5 for search")
    monkeypatch.setattr("decreta.topics.reply_from_an_agent", lambda prompt, timeout: None)

    assert main(["topics"]) == 0

    assert "Neither Claude Code nor Codex is available" in capsys.readouterr().out


def test_topics_with_nothing_new_makes_no_call(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    monkeypatch.setattr(
        "decreta.topics.reply_from_an_agent", lambda prompt, timeout: pytest.fail("called Claude")
    )

    assert main(["topics"]) == 0

    assert "No company-wide, merged entries are waiting" in capsys.readouterr().out


@needs_a_shell
def test_topics_never_sends_team_entries_or_ones_on_an_unmerged_branch(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    recorded(alice, capsys, "--title", "Merged and company-wide")
    (alice.parent / "decisions" / "teams.json").write_text('{"pay": ["alice@example.com"]}')
    main(["record", "--title", "Team only", "--body", "B", "--visibility", "team"])
    git(alice, "switch", "-q", "-c", "feature/x")
    main(["record", "--title", "Not merged yet", "--body", "B"])
    capsys.readouterr()
    fake = a_fake_claude(tmp_path, "nothing to file")
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")

    assert main(["topics"]) == 0

    prompt = (tmp_path / "prompt.txt").read_text(encoding="utf-8")
    assert "Merged and company-wide" in prompt
    assert "Team only" not in prompt
    assert "Not merged yet" not in prompt


@needs_a_shell
def test_a_locked_topic_is_left_unchanged(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    topic = a_topic(alice, "Search")
    main(["lock", topic.id])
    new = recorded(alice, capsys, "--title", "Rank by keyword first")
    fake = a_fake_claude(tmp_path, f"ADD {topic.id} {new.id}")
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")

    assert main(["topics"]) == 0

    unchanged = entry_with_id(alice.parent / "decisions", topic.id)
    assert unchanged is not None
    assert unchanged.related == ()
    assert "Entries filed into topics: 0" in capsys.readouterr().out


@needs_a_shell
def test_index_on_a_detached_head_still_maps_the_codebase_and_skips_topics(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    recorded(alice, capsys, "--title", "Waiting for a topic")
    git(alice, "switch", "-q", "--detach")
    fake = a_fake_claude(tmp_path, "")
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")

    assert main(["index"]) == 0

    out = capsys.readouterr().out
    assert "Component notes written" in out
    assert "Topics skipped: Check out a branch first" in out
