import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.indexing import write_component_notes
from decreta.project import everything_in, find_project


def entries_of(code: Path) -> dict[str, tuple[str, str, tuple[str, ...]]]:
    entries = everything_in(find_project(code)).entries
    return {entry.title: (entry.type, entry.body, entry.paths) for entry in entries}


def a_fake_claude(folder: Path, script: str) -> Path:
    folder.mkdir()
    claude = folder / "claude"
    claude.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    claude.chmod(claude.stat().st_mode | stat.S_IEXEC)
    return folder


def with_only_on_path(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    git_program = shutil.which("git")
    assert git_program
    os.symlink(git_program, folder / "git")
    monkeypatch.setenv("PATH", str(folder))


@pytest.mark.skipif(os.name == "nt", reason="the fake claude is a shell script")
def test_claude_reads_the_prompt_and_may_only_run_decreta_commands(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = tmp_path / "asked.txt"
    script = (
        f'pwd > "{asked}"; printf "%s\\n" "$@" >> "{asked}"; {shutil.which("cat")} >> "{asked}"'
    )
    with_only_on_path(monkeypatch, a_fake_claude(tmp_path / "bin", script))

    reply = write_component_notes(find_project(alice), "decreta")

    assert reply == "Component notes written by Claude Code"
    where, *rest = asked.read_text("utf-8").splitlines()
    assert Path(where).resolve() == alice.resolve()
    allowed = rest[rest.index("--allowedTools") + 1].split(",")
    assert allowed == [
        "Read",
        "Grep",
        "Glob",
        "Bash(decreta list:*)",
        "Bash(decreta record:*)",
        "Bash(decreta update:*)",
    ]
    assert "Edit" in rest[rest.index("--disallowedTools") + 1]
    assert "decreta record --tag architecture" in "\n".join(rest)


@pytest.mark.skipif(os.name == "nt", reason="the fake claude is a shell script")
def test_a_failing_claude_keeps_whatever_it_recorded_and_says_so(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decreta = f'"{sys.executable}" "{Path(__file__).parent.parent / "bin" / "decreta"}"'
    script = f"{decreta} record --tag architecture --title Cart --body Totals; exit 1"
    with_only_on_path(monkeypatch, a_fake_claude(tmp_path / "bin", script))

    reply = write_component_notes(find_project(alice), "decreta")

    assert reply == "Claude Code stopped with an error; any notes it recorded are kept"
    assert "Cart" in entries_of(alice)


@pytest.mark.skipif(os.name == "nt", reason="links need extra rights on Windows")
def test_without_claude_installed_indexing_says_so(
    alice: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "only-git").mkdir()
    with_only_on_path(monkeypatch, tmp_path / "only-git")
    monkeypatch.chdir(alice)

    assert main(["index"]) == 0

    assert "Claude Code is not installed" in capsys.readouterr().out
