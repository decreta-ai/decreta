import json
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.project import find_project


def settings(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text("utf-8"))
    return loaded


def test_setup_connects_the_repo_and_installs_hooks_for_every_tool(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    (alice / ".decreta" / "config.json").unlink()

    assert main(["setup", "--project", "shop"]) == 0

    assert find_project(alice).decisions_folder == (alice.parent / "shop-decisions").resolve()
    claude = json.dumps(settings(alice / ".claude" / "settings.json"))
    assert "hook claude session-start" in claude
    assert "hook claude before-tool" in claude
    assert "hook codex before-tool" in json.dumps(settings(alice / ".codex" / "hooks.json"))
    cursor = settings(alice / ".cursor" / "hooks.json")
    assert cursor["version"] == 1
    assert "hook cursor after-tool" in json.dumps(cursor)


def test_setup_keeps_existing_settings_and_adds_its_hooks_only_once(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    claude_settings = alice / ".claude" / "settings.json"
    claude_settings.parent.mkdir()
    claude_settings.write_text(json.dumps({"model": "opus", "hooks": {"Stop": []}}))

    main(["setup"])
    main(["setup"])

    saved = settings(claude_settings)
    assert saved["model"] == "opus"
    hooks = saved["hooks"]
    assert isinstance(hooks, dict)
    assert len(hooks["SessionStart"]) == 1
    assert "Stop" in hooks


def test_setup_never_overwrites_an_existing_project_config(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)

    main(["setup", "--project", "other"])

    assert find_project(alice).name == "shop"
