"""One disposable Claude Code call with no tools at all: the prompt goes in on stdin and
the reply comes back as text. Decreta runs no model of its own; `topics` is where it asks
the developer's own Claude Code to judge something. Kept cheap on every axis
but the model; the model stays the account's default, the founder's choice, since the
quality of the judging matters more."""

import shutil
import subprocess
import tempfile

# No tool definitions, MCP servers, skills or settings files (so no hooks, including
# Decreta's own session-start hook), a working folder with no CLAUDE.md in it, and no
# saved transcript. Measured: a one-word reply cost about 38,000 input tokens without
# these, 3,000 with. --bare would trim more but reads no subscription sign-in, only an
# API key. Skipping settings files also skips a sign-in configured only there (an
# apiKeyHelper, or a Bedrock or Vertex env block); the call then fails and its caller
# carries on without Claude.
BARE_CALL = [
    "-p",
    "--permission-mode",
    "default",
    "--tools",
    "",
    "--strict-mcp-config",
    "--setting-sources",
    "",
    "--disable-slash-commands",
    "--no-session-persistence",
]


def reply_from_claude(prompt: str, timeout: int) -> str | None:
    """None when Claude Code is missing, fails or times out, so each caller decides what
    to do without it."""
    claude = shutil.which("claude")
    if claude is None:
        return None
    with tempfile.TemporaryDirectory() as empty_folder:
        try:
            finished = subprocess.run(
                [claude, *BARE_CALL],
                input=prompt,
                text=True,
                capture_output=True,
                timeout=timeout,
                cwd=empty_folder,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
    return finished.stdout if finished.returncode == 0 else None
