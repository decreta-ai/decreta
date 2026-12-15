"""The Claude Code plugin runs the same hooks that `decreta setup` writes."""

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.setup import claude_code_hooks

REPO = Path(__file__).parent.parent
PLUGIN_COMMAND = 'sh "${CLAUDE_PLUGIN_ROOT}/bin/decreta-with-any-python"'


def json_in(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text("utf-8"))
    return loaded


def test_the_plugin_hooks_are_the_ones_setup_writes() -> None:
    plugin_hooks = json_in(REPO / "hooks" / "hooks.json")

    assert plugin_hooks == {"hooks": claude_code_hooks(PLUGIN_COMMAND)}


def test_the_plugin_and_the_package_have_the_same_version() -> None:
    pyproject = (REPO / "pyproject.toml").read_text("utf-8")
    package_version = re.search(r'^version = "(.+)"', pyproject, re.M)

    assert package_version
    assert json_in(REPO / ".claude-plugin" / "plugin.json")["version"] == package_version[1]


def test_a_plugin_hook_gives_a_session_its_decisions(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    plugin_hooks = json.loads((REPO / "hooks" / "hooks.json").read_text("utf-8"))
    session_start = plugin_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]

    reply = subprocess.run(
        ["sh", "-c", session_start],
        input=json.dumps({"cwd": str(alice)}),
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(REPO)},
        check=True,
    )

    assert "Use Postgres" in reply.stdout


def test_setup_can_leave_claude_code_to_the_plugin(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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
