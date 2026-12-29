"""`decreta login` through the browser, with the person's browser and the server faked."""

import hashlib
import socket
import struct
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

import pytest

from decreta import browser_login, cloud
from decreta.cli import main

SERVER = "https://cloud.example"


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None


def visit(address: str) -> tuple[int, str]:
    """The status, and where it leads or what it says."""
    try:
        with urllib.request.build_opener(NoRedirects).open(address, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as answer:
        return answer.code, answer.headers.get("Location") or answer.read().decode()


def browse_with(
    monkeypatch: pytest.MonkeyPatch, act: Callable[[str, dict[str, str]], None]
) -> None:
    """`act` is given the address this computer listens on, and what the server was asked."""

    def opened(address: str) -> bool:
        assert address.startswith(f"{SERVER}/connect?")
        asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(address).query))
        here = f"http://127.0.0.1:{asked['port']}"
        threading.Thread(target=act, args=(here, asked), daemon=True).start()
        return True

    monkeypatch.setattr("webbrowser.open", opened)


def test_pressing_connect_signs_this_computer_in(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    answers: list[tuple[int, str]] = []
    challenges: list[str] = []

    def person(here: str, asked: dict[str, str]) -> None:
        challenges.append(asked["challenge"])
        answers.append(visit(f"{here}/?state={asked['state']}&code=the-code"))

    def server(address: str, token: str | None, method: str, path: str, body: Any = None) -> Any:
        if path == "/v1/me":
            return {"email": "a@x.com"}
        assert (token, method, path, body["code"]) == (None, "POST", "/v1/login", "the-code")
        assert hashlib.sha256(body["secret"].encode()).hexdigest() == challenges[0]
        return {"token": "its-own-token"}

    browse_with(monkeypatch, person)
    monkeypatch.setattr(cloud, "request_with_token", server)

    assert main(["login", SERVER]) == 0
    assert cloud.token_for(SERVER) == "its-own-token"
    assert "its-own-token" not in capsys.readouterr().out
    assert answers == [(303, f"{SERVER}/connected")]


def test_an_answer_nobody_here_asked_for_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers: list[tuple[int, str]] = []

    def person(here: str, asked: dict[str, str]) -> None:
        answers.append(visit(f"{here}/?state=someone-elses&code=theirs"))
        answers.append(visit(f"{here}/favicon.ico?state={asked['state']}&code=theirs"))
        visit(f"{here}/?state={asked['state']}&code=ours")

    browse_with(monkeypatch, person)
    monkeypatch.setattr(
        cloud, "request_with_token", lambda *sent: {"token": f"for-{sent[4]['code']}"}
    )

    assert browser_login.token_from_browser(SERVER) == "for-ours"
    assert [status for status, _ in answers] == [404, 404]


def test_cancelling_in_the_browser_ends_the_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def person(here: str, asked: dict[str, str]) -> None:
        visit(f"{here}/?state={asked['state']}")

    browse_with(monkeypatch, person)
    monkeypatch.setattr(cloud, "request_with_token", pytest.fail)

    assert main(["login", SERVER]) == 1
    assert "cancelled in the browser" in capsys.readouterr().err
    assert cloud.token_for(SERVER) is None


def test_nobody_answering_ends_the_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(browser_login, "WAIT_SECONDS", 0.05)
    browse_with(monkeypatch, lambda here, asked: None)
    with pytest.raises(cloud.CloudError, match="nobody answered"):
        browser_login.token_from_browser(SERVER)


@pytest.mark.parametrize("reply", [ValueError("not JSON"), {}, []])
def test_an_answer_that_cannot_be_read_ends_the_command(
    monkeypatch: pytest.MonkeyPatch, reply: object
) -> None:
    def person(here: str, asked: dict[str, str]) -> None:
        visit(f"{here}/?state={asked['state']}&code=ours")

    def server(*_: object) -> object:
        if isinstance(reply, Exception):
            raise reply
        return reply

    browse_with(monkeypatch, person)
    monkeypatch.setattr(cloud, "request_with_token", server)
    with pytest.raises(cloud.CloudUnreachableError, match="cannot read"):
        browser_login.token_from_browser(SERVER)


def test_the_token_arrives_even_when_the_browser_has_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    def person(here: str, asked: dict[str, str]) -> None:
        port = int(asked["port"])
        with socket.create_connection(("127.0.0.1", port), timeout=5) as browser:
            # Closed with a reset, before the answer is written.
            browser.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            browser.sendall(f"GET /?state={asked['state']}&code=ours HTTP/1.0\r\n\r\n".encode())
            asked_for.wait(5)
        gone.set()

    def server(*_: object) -> object:
        asked_for.set()
        gone.wait(5)
        return {"token": "its-own-token"}

    asked_for, gone = threading.Event(), threading.Event()
    browse_with(monkeypatch, person)
    monkeypatch.setattr(cloud, "request_with_token", server)
    assert browser_login.token_from_browser(SERVER) == "its-own-token"
