"""The commands that run an organisation on Decreta Cloud, with the server and browser faked."""

from typing import Any

import pytest

from decreta import admin, browser_login, cloud
from decreta.admin import PERMITS_FILE
from decreta.cli import main

SERVER = "https://cloud.example"
MEMBERS = "/v1/organisation/members"
BOB = {"id": 7, "email": "bob@x.com", "access": "editor", "teams": ["web"], "can_unlock": False}


class Server:
    """Remembers each change, and the token it came with."""

    def __init__(self) -> None:
        self.changes: list[tuple[str | None, str, str, Any]] = []
        self.good_permit = "permit-1"
        self.is_admin = True

    def __call__(
        self,
        address: str,
        token: str | None,
        method: str,
        path: str,
        body: Any = None,
        timeout: float = 3,
    ) -> Any:
        if method == "GET":
            assert token in ("device", "device in another")
            return {
                "/v1/me": {"organisation": "shop", "is_admin": self.is_admin},
                MEMBERS: {"members": [BOB], "teams": ["web", "ops"]},
                "/v1/organisation": {
                    "name": "shop",
                    "seats_used": 1,
                    "rules": {"unlock_decrees_by": "any_member", "agents_may_unlock": False},
                },
            }[path]
        if token != self.good_permit:
            raise cloud.CloudSignedOutError("An admin must allow this in the browser first")
        self.changes.append((token, method, path, body))
        return {**BOB, **(body or {})}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    faked = Server()
    cloud.save_token(SERVER, "device")
    monkeypatch.setattr(cloud, "request_with_token", faked)
    return faked


@pytest.fixture
def allowed(monkeypatch: pytest.MonkeyPatch, server: Server) -> list[str]:
    """Each time the person was asked to allow it, which they do."""
    asked: list[str] = []

    def answer(address: str, press: str, **more: str) -> dict[str, Any]:
        assert more == {"admin": "1"}
        asked.append(press)
        return {"token": server.good_permit, "organisation": "shop"}

    monkeypatch.setattr(browser_login, "answer_from_browser", answer)
    return asked


def run(*arguments: str) -> int:
    return main([*arguments, "--server", SERVER])


def test_adding_a_member_asks_once_an_hour(server: Server, allowed: list[str]) -> None:
    assert run("members", "add", "carol@x.com", "--role", "viewer", "--team", "web") == 0
    assert run("teams", "add", "ops") == 0

    assert allowed == ["Press Allow"]
    assert server.changes == [
        (
            "permit-1",
            "POST",
            MEMBERS,
            {"email": "carol@x.com", "access": "viewer", "teams": ["web"]},
        ),
        ("permit-1", "POST", "/v1/organisation/teams", {"name": "ops"}),
    ]
    # Kept apart, so syncing never sends it.
    assert cloud.token_for(SERVER) == "device"


def test_a_permission_that_ended_is_asked_for_again(server: Server, allowed: list[str]) -> None:
    cloud.save_token(admin.kept_as(SERVER), "ended", PERMITS_FILE)
    assert run("members", "remove", "BOB@x.com") == 0
    assert allowed == ["Press Allow"]
    assert server.changes == [("permit-1", "DELETE", f"{MEMBERS}/7", None)]


def test_signing_in_to_another_organisation_leaves_the_permission_behind(
    server: Server, allowed: list[str]
) -> None:
    assert run("teams", "add", "ops") == 0
    cloud.save_token(SERVER, "device in another")
    server.good_permit = "permit-2"
    assert run("teams", "add", "web") == 0
    assert allowed == ["Press Allow"] * 2
    assert [token for token, *_ in server.changes] == ["permit-1", "permit-2"]

    cloud.save_token(SERVER, "device in a third")
    assert cloud.token_for(admin.kept_as(SERVER), PERMITS_FILE) is None


def test_a_sign_in_while_the_browser_waits_does_not_get_the_permission(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    def sign_in_meanwhile(*_: object, **__: object) -> dict[str, str]:
        cloud.save_token(SERVER, "device in another")
        return {"token": server.good_permit, "organisation": "shop"}

    monkeypatch.setattr(browser_login, "answer_from_browser", sign_in_meanwhile)
    assert run("teams", "add", "ops") == 0
    assert cloud.token_for(admin.kept_as(SERVER), PERMITS_FILE) is None


def test_a_server_without_these_commands_says_so(
    server: Server, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(browser_login, "answer_from_browser", lambda *_, **__: {"token": "x"})
    assert run("teams", "add", "ops") == 1
    assert "too old for this command" in capsys.readouterr().err


def test_only_what_is_asked_for_changes(server: Server, allowed: list[str]) -> None:
    assert run("members", "change", "bob@x.com", "--no-teams") == 0
    assert run("members", "change", "bob@x.com", "--can-unlock", "no") == 0
    assert [body for *_, body in server.changes] == [
        {"teams": []},
        {"can_unlock": False},
    ]


def test_a_team_name_is_kept_within_its_address(server: Server, allowed: list[str]) -> None:
    assert run("teams", "remove", "web/../ops") == 0
    assert server.changes[0][2] == "/v1/organisation/teams/web%2F..%2Fops"


def test_reading_asks_nobody(
    server: Server, allowed: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("members") == run("teams") == run("organisation") == 0
    out = capsys.readouterr().out
    assert "bob@x.com: editor, in web" in out and "ops" in out
    assert "agents-may-unlock: no" in out
    assert not allowed and not server.changes


def test_a_browser_in_another_organisation_changes_nothing(
    server: Server, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    given = {"token": server.good_permit, "organisation": "elsewhere"}
    monkeypatch.setattr(browser_login, "answer_from_browser", lambda *_, **__: given)
    assert run("teams", "add", "ops") == 1
    assert "the browser is in elsewhere" in capsys.readouterr().err
    assert not server.changes and cloud.token_for(admin.kept_as(SERVER), PERMITS_FILE) is None


def test_someone_who_is_no_admin_is_told_at_once(
    server: Server, allowed: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    server.is_admin = False
    assert run("teams", "add", "ops") == 1
    assert "Only an admin of shop" in capsys.readouterr().err
    assert not allowed


def test_a_mistake_changes_nothing(
    server: Server, allowed: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("members", "remove", "nobody@x.com") == 1
    assert run("members", "change", "bob@x.com") == 1
    assert "Nobody in your organisation has the email" in capsys.readouterr().err
    assert not allowed and not server.changes
