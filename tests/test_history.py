from dataclasses import replace
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.entry import as_replacement_for, new_entry
from decreta.entry_file import entry_as_text
from decreta.entry_folder import save_entry
from decreta.history import replaced_chain, text_for, versions_of
from decreta.project import Project, find_project
from decreta.visibility import Reader
from tests.conftest import git


def git_init(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "seed@example.com")
    git(folder, "config", "user.name", "seed")


def commit_the_decisions(folder: Path) -> None:
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "Share decisions")


def test_versions_of_an_entry_are_its_shared_edits_oldest_first(
    alice: Path, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    git_init(project.decisions_folder)
    monkeypatch.chdir(alice)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    (entry,) = find_project(alice).decisions_folder.glob("*.md")
    entry_id = entry.stem
    commit_the_decisions(project.decisions_folder)

    assert main(["update", entry_id, "--title", "Use Postgres for the ledger"]) == 0
    commit_the_decisions(project.decisions_folder)

    versions = versions_of(project.decisions_folder, entry_id)

    assert [version.title for version in versions] == [
        "Use Postgres",
        "Use Postgres for the ledger",
    ]


def test_versions_of_skips_a_historical_commit_that_fails_validation(project: Project) -> None:
    """A hand-edited or pre-rule file can be well-formed but invalid (here, a team entry
    with no team) -- entry_from_text raises InvalidEntryError for that, a sibling of
    EntryFileError, not a subclass, so both must be caught or this crashes history."""
    alice = "alice@example.com"
    entry = new_entry("decision", "Old rule", "No team on this one.", "company", alice)
    broken_text = entry_as_text(entry).replace("visibility: company", "visibility: team", 1)
    git_init(project.decisions_folder)
    (project.decisions_folder / f"{entry.id}.md").write_text(broken_text, encoding="utf-8")
    commit_the_decisions(project.decisions_folder)

    assert versions_of(project.decisions_folder, entry.id) == []


def test_versions_of_a_private_entry_is_empty(
    alice: Path, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    main(["record", "--title", "A personal note", "--body", "...", "--visibility", "private"])
    (entry,) = project.private_folder.glob("*.md")

    assert versions_of(project.private_folder, entry.stem) == []


def test_replaced_chain_stops_at_the_first_entry_the_reader_cannot_see(project: Project) -> None:
    alice = "alice@example.com"
    secret = new_entry("decision", "Secret", "Only alice sees this", "private", alice)
    save_entry(project.private_folder, secret)
    new_public = new_entry("decision", "Public", "Everyone sees this", "company", alice)
    public = as_replacement_for(secret, new_public)
    save_entry(project.decisions_folder, public)

    assert replaced_chain(project, Reader("alice@example.com"), public) == [secret]
    assert replaced_chain(project, Reader("bob@example.com"), public) == []


def test_replaced_chain_cannot_loop_forever(project: Project) -> None:
    a = new_entry("decision", "A", "...", "company", "alice@example.com")
    b = new_entry("decision", "B", "...", "company", "alice@example.com")
    a = replace(a, replaces=b.id)
    b = replace(b, replaces=a.id)
    save_entry(project.decisions_folder, a)
    save_entry(project.decisions_folder, b)

    assert replaced_chain(project, Reader("alice@example.com"), a) == [b]


def test_history_text_includes_versions_and_what_it_replaced(project: Project) -> None:
    old = new_entry("decision", "Old", "Old reasoning", "company", "alice@example.com")
    save_entry(project.decisions_folder, old)
    new = as_replacement_for(
        old, new_entry("decision", "New", "New reasoning", "company", "alice@example.com")
    )
    save_entry(project.decisions_folder, new)

    text = text_for(project, Reader("alice@example.com"), new)

    assert "New reasoning" in text
    assert "What this replaced" in text
    assert "Old" in text


def test_the_history_command_prints_without_error(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    main(["record", "--title", "Use Postgres", "--body", "Joins."])
    (entry,) = find_project(alice).decisions_folder.glob("*.md")

    assert main(["history", entry.stem]) == 0
