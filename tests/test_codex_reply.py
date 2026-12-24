import os
import stat
from pathlib import Path

import pytest

from decreta.claude import reply_from_an_agent


def a_program(folder: Path, name: str, script: str) -> None:
    folder.mkdir(exist_ok=True)
    program = folder / name
    program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IEXEC)


@pytest.mark.skipif(os.name == "nt", reason="the fake programs are shell scripts")
def test_codex_answers_read_only_when_claude_code_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = tmp_path / "asked.txt"
    script = (
        f'printf "%s\\n" "$@" > "{asked}"; cat >> "{asked}"; '
        'while [ "$1" != "--output-last-message" ]; do shift; done; echo "Payments" > "$2"'
    )
    a_program(tmp_path / "bin", "codex", script)
    a_program(tmp_path / "bin", "cat", 'exec /bin/cat "$@"')
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    reply = reply_from_an_agent("Which topic?", 30)

    assert reply == "Payments\n"
    sent = asked.read_text("utf-8").splitlines()
    assert sent[sent.index("--sandbox") + 1] == "read-only"
    assert sent[-1] == "Which topic?"


def test_neither_agent_means_no_reply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert reply_from_an_agent("Which topic?", 30) is None
