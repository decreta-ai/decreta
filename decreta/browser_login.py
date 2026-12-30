"""Signing in with one click: the browser asks the person to connect this device, then hands
this command a one-time code, which it trades for a token of its own.

The code comes back to this device alone, so a link sent by someone else can never connect
theirs, and it is worth nothing without the secret that never left this command.
"""

import hashlib
import queue
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from decreta import cloud

WAIT_SECONDS = 10 * 60
NOTHING_HERE = "Nothing is waiting for this. Run the command again."


def token_from_browser(server: str) -> str:
    return str(answer_from_browser(server, "Press Connect")["token"])


def answer_from_browser(server: str, press: str, **more: str) -> dict[str, Any]:
    """What the server gave once the person pressed yes: a token, and the organisation."""
    server = server.rstrip("/")
    state, secret = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    answers: queue.Queue[dict[str, Any] | cloud.CloudError] = queue.Queue()
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), listener_for(server, state, secret, answers)
    ) as here:
        threading.Thread(target=here.serve_forever, daemon=True).start()
        asked = {
            "port": here.server_port,
            "state": state,
            "challenge": hashlib.sha256(secret.encode("ascii")).hexdigest(),
            **more,
        }
        open_in_browser(f"{server}/connect?{urllib.parse.urlencode(asked)}", press)
        try:
            answer = answers.get(timeout=WAIT_SECONDS)
        except queue.Empty:
            raise cloud.CloudError("nobody answered in the browser; run it again") from None
        finally:
            here.shutdown()
    if isinstance(answer, cloud.CloudError):
        raise answer
    return answer


def open_in_browser(address: str, press: str) -> None:
    # Printed at once even through a pipe, as an agent running this shows it to the person.
    print(f"{press} in your browser. If it did not open, go to:\n{address}", flush=True)
    # In a thread, as a browser inside the terminal holds this up until it is closed.
    threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()


def listener_for(
    server: str, state: str, secret: str, answers: "queue.Queue[dict[str, Any] | cloud.CloudError]"
) -> type[BaseHTTPRequestHandler]:
    class Listener(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            address = urllib.parse.urlsplit(self.path)
            sent = dict(urllib.parse.parse_qsl(address.query))
            sent_state = sent.get("state", "").encode("utf-8", "replace")
            # Any page can send a browser here, so only the answer to our own question counts.
            if address.path != "/" or not secrets.compare_digest(sent_state, state.encode()):
                return self.say(404, NOTHING_HERE)
            answer = answer_to_code(server, sent.get("code", ""), secret)
            try:
                self.show(answer)
            finally:
                # Even if the browser has gone, as the token is already made.
                answers.put(answer)

        def show(self, answer: dict[str, Any] | cloud.CloudError) -> None:
            if isinstance(answer, cloud.CloudError):
                return self.say(400, f"Nothing was allowed: {answer}")
            self.send_response(303)
            self.send_header("Location", f"{server}/connected")
            self.end_headers()

        def say(self, status: int, message: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(message.encode("utf-8"))

        def log_message(self, format: str, *args: object) -> None:
            """The address holds the code, so it is never printed."""

    return Listener


def answer_to_code(server: str, code: str, secret: str) -> dict[str, Any] | cloud.CloudError:
    """What holds the token, or why there is none."""
    if not code:
        return cloud.CloudRefusedError("it was cancelled in the browser")
    body = {"code": code, "secret": secret}
    try:
        answer = cloud.request_with_token(server, None, "POST", "/v1/login", body)
        return {**answer, "token": str(answer["token"])}
    except cloud.CloudError as problem:
        return problem
    except (ValueError, KeyError, TypeError):
        # Such as a page of a network's own, in place of the server's answer.
        return cloud.CloudUnreachableError(f"{server} gave an answer Decreta cannot read")
