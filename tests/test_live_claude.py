"""Level 4 (TESTING.md): real headless Claude Code sessions with Decreta's hooks.

Marked `live`: it drives the actual `claude` CLI and makes real model calls, so it needs a
signed-in Claude Code and costs money. CI's `python -m pytest -q` skips it by default
(`addopts = "-m 'not live'"` in pyproject.toml). Run it by hand with:

    python3 -m pytest -m live tests/test_live_claude.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from decreta.cli import main
from decreta.project import find_project
from decreta.setup import claude_code_hooks

pytestmark = pytest.mark.live

# The hooks `decreta setup` writes, given to each run as settings so nothing is installed.
DECRETA_HOOKS = json.dumps({"hooks": claude_code_hooks(f'"{sys.executable}" -m decreta')})
CLAUDE_TIMEOUT = 180


@pytest.fixture(scope="session", autouse=True)
def _claude_is_signed_in() -> None:
    """A folder with no Decreta project, so the probe costs nothing beyond one reply and
    does not depend on this repo's own decisions."""
    if not shutil.which("claude"):
        pytest.skip("claude is not installed")
    with tempfile.TemporaryDirectory() as empty_folder:
        try:
            probe = run_claude(Path(empty_folder), "Reply with exactly: ok")
        except subprocess.TimeoutExpired:
            pytest.skip("claude did not respond in time")
    if probe.returncode != 0 or "ok" not in result_text(probe).lower():
        pytest.skip(f"claude is not signed in, or failed: {probe.stderr or probe.stdout}")


def run_claude(cwd: Path, prompt: str, allowed_tools: str = "") -> subprocess.CompletedProcess[str]:
    """A real headless session, with Decreta's hooks for this run only."""
    return subprocess.run(
        [
            "claude",
            "-p",
            prompt,
            "--settings",
            DECRETA_HOOKS,
            "--allowedTools",
            allowed_tools,
            "--output-format",
            "json",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=CLAUDE_TIMEOUT,
    )


def result_text(run: subprocess.CompletedProcess[str]) -> str:
    return str(json.loads(run.stdout)["result"])


def test_a_real_session_is_told_a_decision_at_start(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)
    assert (
        main(
            [
                "record",
                "--title",
                "Use Postgres for the ledger",
                "--body",
                "Joins matter more than horizontal scale here.",
            ]
        )
        == 0
    )

    run = run_claude(
        alice,
        "Without using any tool, name any decision you were already told about the ledger, "
        "or say NONE if you were not told one.",
    )

    assert run.returncode == 0, run.stderr
    assert "postgres" in result_text(run).lower()


def test_a_real_session_records_a_decision_it_is_asked_to_make(
    alice: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(alice)

    # Full Bash, not a command pattern: the decreta command's own path differs by machine
    # (python3, python, py -3), and a pattern around it did not actually confine the model
    # when tried by hand. Only run with a signed-in `claude` you trust, in this disposable
    # clone of a throwaway bare "remote" (see conftest.py's alice/remote fixtures).
    run = run_claude(
        alice,
        "Decide, and record using the decreta command exactly as you were told at session "
        "start, that this project uses tabs rather than spaces for indentation. Give a "
        "one-sentence reason as the body. Then stop; do not do anything else.",
        allowed_tools="Bash",
    )

    assert run.returncode == 0, run.stderr
    recorded = list(find_project(alice).decisions_folder.glob("*.md"))
    assert recorded, result_text(run)
    assert "tabs" in recorded[0].read_text("utf-8").lower()
