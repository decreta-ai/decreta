"""Choosing which tools `decreta setup` gives hooks."""

from pathlib import Path

import pytest

from decreta.cli import main


def test_setup_can_leave_a_tool_out(alice: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(alice)

    assert main(["setup", "--tools", "codex", "cursor"]) == 0

    assert not (alice / ".claude").exists()
    assert (alice / ".codex" / "hooks.json").exists()
    assert (alice / ".cursor" / "hooks.json").exists()


def test_setup_refuses_tools_it_does_not_know(alice: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(alice)

    with pytest.raises(SystemExit):
        main(["setup", "--tools", "vim"])

    assert not (alice / ".codex").exists()
