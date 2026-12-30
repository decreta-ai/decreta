"""The client's half of talking to Decreta Cloud, against a fake server, so it is checked
without Postgres and before the real server speaks the same contract."""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from decreta import cloud
from decreta.cli import main
from decreta.entry_file import entry_as_text
from decreta.entry_folder import entry_files_in, save_entry
from decreta.project import Project, find_project
from tests.helpers import an_entry

SERVER = "https://cloud.example"


class FakeServer:
    """Answers each address with a set reply and remembers every call it was sent."""

    def __init__(self, replies: dict[str, Any]) -> None:
        self.replies = replies
        self.calls: list[tuple[str, str, Any]] = []

    def call(self, project: Project, method: str, path: str, body: Any = None) -> Any:
        self.calls.append((method, path, body))
        return self.replies[path.split("?")[0]]


@pytest.fixture
def cloud_project(alice: Path) -> Project:
    config = {"project": "shop", "cloud": SERVER}
    (alice / ".decreta" / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return find_project(alice)


def serve(monkeypatch: pytest.MonkeyPatch, replies: dict[str, Any]) -> FakeServer:
    server = FakeServer(replies)
    monkeypatch.setattr(cloud, "call", server.call)
    return server


def changes(entries: list[dict[str, str]], has_hidden_changes: bool = False) -> dict[str, Any]:
    return {
        "entries": entries,
        "cursor": 7,
        "contradictions": [],
        "has_hidden_changes": has_hidden_changes,
    }


def ids_held_in(project: Project) -> list[str]:
    return [path.stem for path in entry_files_in(project.decisions_folder)]


def checks_sent(server: FakeServer) -> int:
    return [path for _, path, _ in server.calls].count("entries/still-visible")


def test_an_entry_that_cannot_be_read_or_written_is_skipped_and_the_sync_moves_on(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = an_entry(id="good")
    too_long_id = entry_as_text(good).replace("id: good", f"id: {'a' * 300}")
    pulled = [
        {"id": "a" * 300, "text": too_long_id, "stage": "current"},
        {"id": "broken", "text": "not an entry at all", "stage": "current"},
        {"id": "missing-text", "stage": "current"},
        {"id": "good", "text": entry_as_text(good), "stage": "proposed"},
    ]
    serve(monkeypatch, {"entries": changes(pulled)})

    cloud.pull_changes(cloud_project)

    assert ids_held_in(cloud_project) == ["good"]
    assert cloud.reported_stages(cloud_project) == {"good": "proposed"}
    assert (cloud_project.decisions_folder / cloud.CURSOR_FILE).read_text() == "7"


def test_hidden_changes_ask_which_held_entries_are_gone_and_delete_only_those(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    for entry_id in ("kept", "narrowed", "not-sent-yet"):
        save_entry(cloud_project.decisions_folder, an_entry(id=entry_id))
    cloud.remember_unsent(cloud_project, "not-sent-yet")
    server = serve(
        monkeypatch,
        {
            "entries": changes([], has_hidden_changes=True),
            "entries/still-visible": {"gone": ["narrowed", "never-held"]},
        },
    )

    cloud.pull_changes(cloud_project)

    assert ("POST", "entries/still-visible", {"ids": ["kept", "narrowed"]}) in server.calls
    assert ids_held_in(cloud_project) == ["kept", "not-sent-yet"]


def test_without_hidden_changes_the_server_is_not_asked_about_held_entries(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    save_entry(cloud_project.decisions_folder, an_entry(id="kept"))
    server = serve(monkeypatch, {"entries": changes([])})

    cloud.pull_changes(cloud_project)

    assert [path for _, path, _ in server.calls] == ["entries?since=0"]


def test_many_held_entries_are_checked_in_batches_the_server_accepts(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = cloud_project.decisions_folder
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(12_000):
        (folder / f"entry-{number}.md").touch()
    server = serve(
        monkeypatch,
        {
            "entries": changes([], has_hidden_changes=True),
            "entries/still-visible": {"gone": ["entry-0", "entry-11999"]},
        },
    )

    cloud.pull_changes(cloud_project)

    batches = [body["ids"] for _, path, body in server.calls if path == "entries/still-visible"]
    assert [len(batch) for batch in batches] == [5000, 5000, 2000]
    assert len(ids_held_in(cloud_project)) == 11_998


def test_a_failing_check_of_held_entries_still_moves_the_cursor_on(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    save_entry(cloud_project.decisions_folder, an_entry(id="kept"))
    server = FakeServer({"entries": changes([], has_hidden_changes=True)})

    def refuse_the_check(project: Project, method: str, path: str, body: Any = None) -> Any:
        if path == "entries/still-visible":
            raise cloud.CloudRefusedError("Check at most 5000 ids at a time")
        return server.call(project, method, path, body)

    monkeypatch.setattr(cloud, "call", refuse_the_check)

    cloud.pull_changes(cloud_project)

    assert (cloud_project.decisions_folder / cloud.CURSOR_FILE).read_text() == "7"
    assert ids_held_in(cloud_project) == ["kept"]
    assert cloud.is_check_of_held_copies_due(cloud_project)


def test_catching_up_rechecks_held_entries_at_most_once_an_hour_and_refreshes_my_teams(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    for entry_id in ("kept", "left-team"):
        save_entry(cloud_project.decisions_folder, an_entry(id=entry_id, author="bob@example.com"))
    server = serve(
        monkeypatch,
        {"entries": changes([]), "entries/still-visible": {"gone": ["left-team"]}},
    )
    me = {"email": "alice@example.com", "teams": ["payments"]}
    monkeypatch.setattr(cloud, "request", lambda *_: me)

    assert cloud.catch_up(cloud_project) == "Decisions up to date"
    assert cloud.catch_up(cloud_project) == "Decisions up to date"

    assert checks_sent(server) == 1
    assert ids_held_in(cloud_project) == ["kept"]
    teams = cloud.read_json(cloud_project.decisions_folder / "teams.json")
    assert teams == {"payments": ["alice@example.com"]}

    an_hour_ago = time.time() - cloud.CHECK_HELD_AT_MOST_EVERY_SECONDS
    (cloud_project.decisions_folder / cloud.LAST_CHECK_FILE).write_text(str(an_hour_ago))
    cloud.catch_up(cloud_project)

    assert checks_sent(server) == 2


@pytest.fixture
def redirecting_server() -> Iterator[tuple[str, list[str]]]:
    """A server that redirects every request to a second one, which notes any token it gets."""
    tokens_seen: list[str] = []

    class Elsewhere(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            tokens_seen.append(self.headers.get("Authorization", ""))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

    with running(Elsewhere) as elsewhere:

        class Redirecting(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(302)
                self.send_header("Location", f"{elsewhere}/v1/me")
                self.end_headers()

        with running(Redirecting) as address:
            yield address, tokens_seen


@contextmanager
def running(handler: type[BaseHTTPRequestHandler]) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_a_redirect_is_refused_and_the_token_never_reaches_the_other_host(
    redirecting_server: tuple[str, list[str]],
) -> None:
    address, tokens_seen = redirecting_server

    with pytest.raises(cloud.CloudRefusedError, match="tried to redirect"):
        cloud.request_with_token(address, "secret-token", "GET", "/v1/me")
    assert tokens_seen == []


@pytest.mark.parametrize(
    "address",
    [
        "http://cloud.example",
        "ftp://cloud.example",
        "cloud.example",
        "http://localhost@evil.example",
    ],
)
def test_signing_in_over_plain_http_to_another_machine_is_refused(
    address: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cloud, "request_with_token", pytest.fail)

    assert main(["login", address, "--token", "t"]) == 1
    assert "must start with https://" in capsys.readouterr().err


@pytest.mark.parametrize(
    "address",
    ["https://cloud.example", "http://127.0.0.1:8000", "http://localhost", "http://[::1]:9"],
)
def test_signing_in_over_https_or_to_this_machine_is_allowed(
    address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cloud, "request_with_token", lambda *_: {"email": "a@x.com"})

    assert main(["login", address, "--token", "t"]) == 0
    assert cloud.token_for(address) == "t"


def test_a_token_typed_at_a_terminal_is_read_without_echoing_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda prompt: "typed-token\n")
    monkeypatch.setattr(cloud, "request_with_token", lambda *_: {"email": "a@x.com"})

    assert main(["login", SERVER, "--paste-token"]) == 0
    assert cloud.token_for(SERVER) == "typed-token"


def test_setting_up_with_a_plain_http_server_is_refused(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    (alice / ".decreta" / "config.json").unlink()

    assert main(["setup", "--project", "shop", "--cloud", "http://cloud.example"]) == 1
    assert "must start with https://" in capsys.readouterr().err
    assert not (alice / ".decreta" / "config.json").exists()


def test_setting_up_with_a_project_name_that_leaves_decretas_folders_is_refused(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(alice)
    (alice / ".decreta" / "config.json").unlink()

    assert main(["setup", "--project", "../escape", "--cloud", SERVER]) == 1
    assert "is not allowed" in capsys.readouterr().err


def test_a_refused_stage_does_not_stop_the_rest_of_the_sync(
    cloud_project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Such as when the project was deleted: the copies held here must still be checked."""
    save_entry(cloud_project.decisions_folder, an_entry(id="gone", branch=None))
    asked: list[str] = []

    def call(project: Project, method: str, path: str, body: Any = None) -> Any:
        asked.append(path)
        if path.endswith("/stage"):
            raise cloud.CloudRefusedError("No such entry")
        return changes([]) if path.startswith("entries?") else {"gone": ["gone"]}

    monkeypatch.setattr(cloud, "call", call)
    monkeypatch.setattr(cloud, "record_my_teams", lambda project: None)

    assert cloud.catch_up(cloud_project) == "Decisions up to date"
    assert "entries/gone/stage" in asked
    assert ids_held_in(cloud_project) == []
