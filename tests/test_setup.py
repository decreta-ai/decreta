import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from decreta import cli
from decreta.bringing_in import share_the_config
from decreta.cli import main
from decreta.context import context_for_session_start
from decreta.project import everything_in, find_project
from tests.conftest import git, new_clone


def settings(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text("utf-8"))
    return loaded


def test_setup_connects_the_repo_and_installs_hooks_for_every_tool(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    (alice / ".decreta" / "config.json").unlink()

    assert main(["setup", "--project", "shop"]) == 0

    assert find_project(alice).decisions_folder == (alice / ".decreta").resolve()
    claude = json.dumps(settings(alice / ".claude" / "settings.json"))
    assert "hook claude session-start" in claude
    assert "hook claude before-tool" in claude
    assert "hook codex before-tool" in json.dumps(settings(alice / ".codex" / "hooks.json"))
    cursor = settings(alice / ".cursor" / "hooks.json")
    assert cursor["version"] == 1
    assert "hook cursor after-tool" in json.dumps(cursor)


def test_setup_ends_by_asking_for_a_star_without_starring(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    monkeypatch.setattr(cli, "offer_search_by_meaning", lambda: None)

    assert main(["setup", "--project", "shop"]) == 0

    last_line = capsys.readouterr().out.strip().splitlines()[-1]
    assert last_line == "Decreta is ready. If it's useful, star it: github.com/decreta-ai/decreta"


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


def set_up_fresh(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(folder)
    (folder / ".decreta" / "config.json").unlink()
    git(folder, "rm", "-q", "--cached", ".decreta/config.json")
    git(folder, "commit", "-q", "-m", "Start without Decreta")
    assert main(["setup", "--project", "shop"]) == 0


def test_decisions_are_kept_in_decreta_on_this_machine_only_by_default(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    set_up_fresh(alice, monkeypatch)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0

    assert "on this machine only" in capsys.readouterr().out
    assert len(list((alice / ".decreta").glob("use-postgres-*.md"))) == 1
    assert (alice / ".gitignore").read_text("utf-8").splitlines() == ["/.decreta/"]
    assert ".decreta" not in git(alice, "status", "--porcelain", "--untracked-files=all")
    assert not (alice / ".git" / "hooks" / "pre-push").exists()


def test_team_shares_the_decisions_through_the_repo(
    alice: Path, remote: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_up_fresh(alice, monkeypatch)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0

    assert main(["team"]) == 0
    git(alice, "add", ".")
    git(alice, "commit", "-q", "-m", "Share decisions")
    git(alice, "push", "-q", "origin", "main")

    assert "/.decreta/" not in (alice / ".gitignore").read_text("utf-8")
    bob = new_clone(remote, tmp_path / "bob", "bob@example.com")
    monkeypatch.chdir(bob)
    assert main(["setup"]) == 0
    assert "/.decreta/" not in (bob / ".gitignore").read_text("utf-8")
    assert [entry.title for entry in everything_in(find_project(bob)).entries] == ["Use Postgres"]


def test_team_shares_the_decisions_of_a_project_back_from_cloud(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_up_fresh(alice, monkeypatch)
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    share_the_config(alice)

    assert main(["team"]) == 0

    assert ".decreta/use-postgres-" in git(alice, "status", "--porcelain", "--untracked-files=all")


def test_a_cloud_project_cannot_be_shared_through_the_repo(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    config = {"project": "shop", "cloud": "https://cloud.example"}
    (alice / ".decreta" / "config.json").write_text(json.dumps(config), "utf-8")

    assert main(["team"]) == 1


def test_an_agent_running_setup_is_told_how_to_add_search_by_meaning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)

    cli.offer_search_by_meaning()

    assert 'pip install "decreta[embeddings]"' in capsys.readouterr().out


@pytest.mark.parametrize(("answer", "installs"), [("", True), ("y", True), ("n", False)])
def test_a_person_running_setup_is_asked_before_the_model_is_installed(
    answer: str, installs: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[list[str]] = []
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda question: answer)

    def run(command: list[str], check: bool) -> subprocess.CompletedProcess[str]:
        ran.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)

    cli.offer_search_by_meaning()

    assert ran == (
        [[sys.executable, "-m", "pip", "install", "decreta[embeddings]"]] if installs else []
    )


def test_a_folder_that_is_not_a_repo_keeps_decisions_here_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace = tmp_path / "work"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("DECRETA_USER", "a@example.com")

    assert main(["setup", "--project", "work"]) == 0
    assert main(["record", "--title", "Use Postgres", "--body", "Joins."]) == 0
    assert main(["team"]) == 1

    output = capsys.readouterr()
    assert "not a Git repo" in output.out
    assert "inside each repo" in output.err
    assert not (workspace / ".decreta" / ".git").exists()
    assert len(list((workspace / ".decreta").glob("use-postgres-*.md"))) == 1
    session = context_for_session_start(find_project(workspace), "decreta")
    assert "set up inside each repo" in session
