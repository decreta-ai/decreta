"""`decreta setup --cloud` in a project that has decisions on the free version, with the server
faked. That the real one takes them is tested in the Cloud repo."""

import json
from pathlib import Path
from typing import Any

import pytest

from decreta import cloud
from decreta.bringing_in import MOST_AT_ONCE
from decreta.cli import main
from decreta.entry import Entry
from decreta.entry_file import entry_from_text
from decreta.entry_folder import entry_files_in, save_entry
from tests.helpers import an_entry

SERVER = "https://cloud.example"
ALICE = "alice@example.com"
ON_CLOUD = "alice@work.example"
BRING_IN = "/v1/projects/shop/entries/bring-in"


class Server:
    """Keeps what is brought in, and refuses the ids it is told to."""

    def __init__(self) -> None:
        self.me: dict[str, Any] = {
            "email": ON_CLOUD,
            "organisation": "Shop",
            "access": "editor",
            "is_admin": False,
            "is_read_only": False,
            "teams": [],
        }
        self.kept: dict[str, Entry] = {}
        self.requests = 0
        self.refuses: dict[str, str] = {}
        self.fails_after = 1000

    def __call__(
        self,
        address: str,
        token: str | None,
        method: str,
        path: str,
        body: Any = None,
        timeout: float = 3,
    ) -> Any:
        if path == "/v1/me":
            return self.me
        if path != BRING_IN:
            raise cloud.CloudUnreachableError("only the move is faked")
        self.requests += 1
        if self.requests > self.fails_after:
            raise cloud.CloudUnreachableError(f"{SERVER} could not be reached")
        sent = [entry_from_text(one["text"]) for one in body["entries"]]
        refused = {one.id: self.refuses[one.id] for one in sent if one.id in self.refuses}
        if refused:
            raise cloud.CloudRefusedError("Some were refused", {"refused": refused})
        there = {*self.kept, *(one.id for one in sent)}
        assert all(other in there for one in sent for other in one.related)
        self.kept |= {one.id: one for one in sent}
        return {"brought_in": len(sent)}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    faked = Server()
    cloud.save_token(SERVER, "device")
    monkeypatch.setattr(cloud, "request_with_token", faked)
    return faked


@pytest.fixture
def free(alice: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(alice)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    config = {"project": "shop", "decisions": ".decreta", "main_branch": "trunk"}
    (alice / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return alice


def decide(root: Path, name: str, **changes: Any) -> Entry:
    entry = an_entry(id=f"2026-11-21-{name}", title=name, **changes)
    save_entry(root / ".decreta", entry)
    return entry


def config_of(root: Path) -> dict[str, str]:
    return dict(json.loads((root / ".decreta" / "config.json").read_text("utf-8")))


def test_what_git_calls_you_becomes_your_cloud_email(server: Server, free: Path) -> None:
    entry = decide(free, "mine", contributors=("claude-session:abc",))

    assert main(["setup", "--cloud", SERVER]) == 0

    assert server.kept[entry.id].author == ON_CLOUD
    assert server.kept[entry.id].contributors == ("claude-session:abc",)
    assert config_of(free) == {"project": "shop", "main_branch": "trunk", "cloud": SERVER}


def test_a_project_without_decisions_only_changes_its_config(server: Server, free: Path) -> None:
    assert main(["setup", "--cloud", SERVER]) == 0
    assert (server.requests, config_of(free)["cloud"]) == (0, SERVER)


def test_a_move_cut_short_leaves_the_project_as_it_was_and_carries_on(
    server: Server, free: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = config_of(free)
    made = [decide(free, f"number-{n:03}") for n in range(MOST_AT_ONCE + 5)]
    server.fails_after = 1

    assert main(["setup", "--cloud", SERVER]) == 1
    assert "Run this again to carry on" in capsys.readouterr().err
    assert config_of(free) == before
    assert len(entry_files_in(free / ".decreta")) == len(made)

    server.fails_after = 1000
    assert main(["setup", "--cloud", SERVER]) == 0
    assert len(server.kept) == len(made)
    assert config_of(free)["cloud"] == SERVER


def test_what_cannot_move_stays_with_its_reason_and_no_link_names_it(
    server: Server, free: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bobs = decide(free, "bobs", author="bob@example.com")
    odd = decide(free, "odd")
    mine = decide(free, "mine", related=(bobs.id, odd.id))
    server.refuses = {odd.id: "Too long"}

    assert main(["setup", "--cloud", SERVER]) == 0

    said = capsys.readouterr().out
    assert "1 decision made with someone else; an admin can move" in said
    assert "'odd': Too long" in said
    assert list(server.kept) == [mine.id]
    assert server.kept[mine.id].related == ()
    left = {path.stem for path in entry_files_in(free / ".decreta")}
    assert left == {bobs.id, odd.id}


def test_an_unreadable_decision_is_named(
    server: Server, free: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    decide(free, "mine")
    (free / ".decreta" / "2026-11-21-broken.md").write_text("not a decision", encoding="utf-8")

    assert main(["setup", "--cloud", SERVER]) == 0
    assert "2026-11-21-broken.md" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("changed", "why"),
    [({"access": "viewer"}, "only read"), ({"is_read_only": True}, "billing subscribe")],
)
def test_nothing_moves_where_nothing_can_be_written(
    server: Server,
    free: Path,
    capsys: pytest.CaptureFixture[str],
    changed: dict[str, Any],
    why: str,
) -> None:
    decide(free, "mine")
    server.me |= changed

    assert main(["setup", "--cloud", SERVER]) == 1
    assert why in capsys.readouterr().err
    assert (server.requests, "cloud" in config_of(free)) == (0, False)


def test_saying_no_keeps_the_free_version(
    server: Server, free: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decide(free, "mine")
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda question: "n")

    assert main(["setup", "--cloud", SERVER]) == 0
    assert (server.requests, "cloud" in config_of(free)) == (0, False)


def test_a_teammate_is_told_of_what_they_never_shared_and_can_move_it(
    server: Server, free: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entry = decide(free, "mine")
    config = {"project": "shop", "cloud": SERVER}
    (free / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")

    assert main(["setup"]) == 0
    assert f"decreta setup --cloud {SERVER}" in capsys.readouterr().out
    assert server.kept == {}

    assert main(["setup", "--cloud", SERVER]) == 0
    assert list(server.kept) == [entry.id]


def test_a_shared_config_cannot_send_another_projects_decisions(
    server: Server, free: Path, tmp_path: Path
) -> None:
    save_entry(tmp_path / "elsewhere", an_entry())
    config = {"project": "shop", "cloud": SERVER, "decisions": "../elsewhere"}
    (free / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")

    assert main(["setup", "--cloud", SERVER]) == 0
    assert server.kept == {}


@pytest.mark.parametrize(
    "arguments", [["--project", "other", "--cloud", SERVER], ["--cloud", "https://b.example"]]
)
def test_a_project_keeps_its_name_and_its_server(
    server: Server, free: Path, arguments: list[str]
) -> None:
    config = {"project": "shop", "cloud": SERVER}
    (free / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    assert main(["setup", *arguments]) == 1
    assert config_of(free) == config
