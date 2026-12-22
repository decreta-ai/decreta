"""Each tool's real hook JSON in, the tool's expected JSON out. See TESTING.md, level 3.

The input shapes follow each tool's hook documentation: Claude Code (code.claude.com/docs
/en/hooks), Codex (learn.chatgpt.com/docs/hooks) and Cursor (cursor.com/docs/hooks).
"""

import io
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from decreta.cli import main
from decreta.hooks import paths_in_patch, run_hook


def hook_output(
    tool: str,
    event: str,
    payload: object,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Any:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    run_hook(tool, event)
    printed = capsys.readouterr().out
    return json.loads(printed) if printed else None


@pytest.fixture
def decision_about_payments(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> str:
    monkeypatch.chdir(alice)
    main(
        [
            "record",
            "--title",
            "Use the queue",
            "--body",
            "Never call payments directly.",
            "--path",
            "src/payments/",
        ]
    )
    return capsys.readouterr().out.strip()


def test_claude_code_gets_the_decisions_at_session_start(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {
        "session_id": "s1",
        "cwd": str(alice),
        "hook_event_name": "SessionStart",
        "source": "startup",
        "transcript_path": "/tmp/t.jsonl",
    }

    reply = hook_output("claude", "session-start", payload, monkeypatch, capsys)

    assert list(reply) == ["hookSpecificOutput"]
    assert reply["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "Use the queue" in reply["hookSpecificOutput"]["additionalContext"]


def test_cursor_gets_the_decisions_at_session_start_from_its_workspace_root(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {
        "session_id": "s1",
        "conversation_id": "c1",
        "hook_event_name": "sessionStart",
        "workspace_roots": [str(alice)],
        "user_email": "alice@example.com",
        "is_background_agent": False,
    }

    reply = hook_output("cursor", "session-start", payload, monkeypatch, capsys)

    assert list(reply) == ["additional_context"]
    assert "Use the queue" in reply["additional_context"]


def test_an_edit_to_a_covered_file_shows_its_decisions_in_claude_code(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {
        "cwd": str(alice),
        "hook_event_name": "PreToolUse",
        "tool_name": "Edit",
        "tool_input": {
            "file_path": str(alice / "src/payments/charge.py"),
            "old_string": "a",
            "new_string": "b",
        },
    }

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    output = reply["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in output
    assert "src/payments/charge.py" in output["additionalContext"]


def test_a_shell_command_writing_a_covered_file_shows_its_decisions(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (alice / "src/payments").mkdir(parents=True, exist_ok=True)
    (alice / "src/payments/charge.py").write_text("charge\n", encoding="utf-8")
    payload = {
        "cwd": str(alice),
        "tool_name": "Bash",
        "tool_input": {"command": "cat > src/payments/charge.py <<'EOF'\nnew\nEOF"},
    }

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    assert "src/payments/charge.py" in reply["hookSpecificOutput"]["additionalContext"]


def test_a_shell_command_naming_no_repo_file_prints_nothing(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {"cwd": str(alice), "tool_name": "Bash", "tool_input": {"command": "ls -la /tmp"}}

    assert hook_output("claude", "before-tool", payload, monkeypatch, capsys) is None


def test_an_edit_to_an_uncovered_file_prints_nothing(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {
        "cwd": str(alice),
        "tool_name": "Write",
        "tool_input": {"file_path": str(alice / "README.md"), "content": "x"},
    }

    assert hook_output("claude", "before-tool", payload, monkeypatch, capsys) is None


def test_a_codex_patch_to_a_covered_file_shows_its_decisions(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    patch = "*** Begin Patch\n*** Update File: src/payments/charge.py\n@@\n-a\n+b\n*** End Patch"
    payload = {
        "session_id": "s1",
        "turn_id": "t1",
        "cwd": str(alice),
        "model": "gpt",
        "hook_event_name": "PreToolUse",
        "tool_name": "apply_patch",
        "tool_use_id": "u1",
        "tool_input": {"command": patch},
    }

    reply = hook_output("codex", "before-tool", payload, monkeypatch, capsys)

    assert "Use the queue" in reply["hookSpecificOutput"]["additionalContext"]


def test_cursor_shows_decisions_after_an_edit(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    payload = {
        "cwd": str(alice),
        "hook_event_name": "postToolUse",
        "tool_name": "Write",
        "tool_input": {"path": "src/payments/charge.py"},
        "tool_output": "{}",
        "duration": 12,
    }

    reply = hook_output("cursor", "after-tool", payload, monkeypatch, capsys)

    assert "Use the queue" in reply["additional_context"]


@pytest.mark.parametrize(
    ("tool", "payload_for"),
    [
        ("claude", lambda path: {"tool_name": "Write", "tool_input": {"file_path": path}}),
        ("claude", lambda path: {"tool_name": "Edit", "tool_input": {"file_path": path}}),
        (
            "codex",
            lambda path: {
                "tool_name": "apply_patch",
                "tool_input": {"command": f"*** Update File: {path}\n"},
            },
        ),
    ],
)
def test_agents_may_not_edit_decision_files_directly(
    tool: str,
    payload_for: Any,
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    decision_file = alice.parent / "decisions" / f"{decision_about_payments}.md"
    payload = {"cwd": str(alice), **payload_for(str(decision_file))}

    reply = hook_output(tool, "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "decreta update" in reply["hookSpecificOutput"]["permissionDecisionReason"]


def test_agents_may_not_edit_private_decision_files_either(
    alice: Path,
    private_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    private_file = private_home / "private" / "shop" / "note.md"
    payload = {
        "cwd": str(alice),
        "tool_name": "Write",
        "tool_input": {"file_path": str(private_file)},
    }

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("command", ["decreta unlock abc", 'python3 "bin/decreta" unlock abc'])
def test_agents_must_ask_a_person_before_unlocking(
    command: str, alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = {"cwd": str(alice), "tool_name": "Bash", "tool_input": {"command": command}}

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    # "ask", not "deny": a person watching the session can approve it in the moment: a
    # headless run with no one to ask still denies it, since there is no one to answer.
    assert reply["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert "person" in reply["hookSpecificOutput"]["permissionDecisionReason"]


def test_codex_still_gets_a_flat_refusal_until_its_ask_handling_is_verified(
    alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command = "decreta unlock abc"
    payload = {"cwd": str(alice), "tool_name": "Shell", "tool_input": {"command": command}}

    reply = hook_output("codex", "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    "command",
    [
        "decreta list",
        "decreta lock 2026-11-21-use-a-lock-ab12",
        'python3 "bin/decreta" lock abc',
        'decreta record --title "Pin the lock file" --body "Reproducible builds."',
        "decreta show 2026-11-21-use-a-lock-ab12",
        'git commit -m "decreta: unlock flow"',
        "cd ../decisions && git pull && git push",
        "git -C ../decisions status",
    ],
)
def test_ordinary_shell_commands_are_left_alone(
    command: str, alice: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = {"cwd": str(alice), "tool_name": "Bash", "tool_input": {"command": command}}

    assert hook_output("claude", "before-tool", payload, monkeypatch, capsys) is None


def test_shell_commands_that_touch_decision_files_are_refused(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    command = f"sed -i 's/is_locked: yes/is_locked: no/' ../decisions/{decision_about_payments}.md"
    payload = {"cwd": str(alice), "tool_name": "Bash", "tool_input": {"command": command}}

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_redirect_written_without_a_space_is_still_caught(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    command = f"echo x >../decisions/{decision_about_payments}.md"
    payload = {"cwd": str(alice), "tool_name": "Bash", "tool_input": {"command": command}}

    reply = hook_output("claude", "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_codex_patch_path_is_read_from_the_agents_folder_not_the_repo_root(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (alice / "src").mkdir()
    patch = f"*** Update File: ../../decisions/{decision_about_payments}.md\n"
    payload = {
        "cwd": str(alice / "src"),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    }

    reply = hook_output("codex", "before-tool", payload, monkeypatch, capsys)

    assert reply["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_outside_an_decreta_project_the_hook_prints_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = {"cwd": str(tmp_path), "hook_event_name": "SessionStart"}

    assert hook_output("claude", "session-start", payload, monkeypatch, capsys) is None


def test_a_broken_hook_input_never_breaks_the_session_and_is_logged(
    private_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))

    run_hook("claude", "session-start")

    assert capsys.readouterr().out == ""
    assert "JSONDecodeError" in (private_home / "hook-errors.log").read_text("utf-8")


def test_the_session_start_hook_is_quick(
    alice: Path,
    decision_about_payments: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    started = time.perf_counter()
    hook_output("claude", "session-start", {"cwd": str(alice)}, monkeypatch, capsys)

    assert time.perf_counter() - started < 1


def test_paths_are_read_from_every_kind_of_codex_patch_line() -> None:
    patch = (
        "*** Begin Patch\n*** Add File: new.py\n+x\n*** Update File: old.py\n"
        "*** Move to: moved.py\n*** Delete File: gone.py\n*** End Patch"
    )

    assert paths_in_patch(patch) == ["new.py", "old.py", "moved.py", "gone.py"]


DECRETA = Path(__file__).parent.parent / "bin" / "decreta"


@pytest.mark.parametrize("event", ["session-start", "before-tool"])
def test_hooks_never_import_the_embedding_model(
    alice: Path, decision_about_payments: str, event: str
) -> None:
    payload = {
        "cwd": str(alice),
        "hook_event_name": "SessionStart" if event == "session-start" else "PreToolUse",
        "tool_name": "Edit",
        "tool_input": {"file_path": str(alice / "src/payments/charge.py")},
    }
    hook = [sys.executable, "-X", "importtime", str(DECRETA), "hook", "claude", event]

    finished = subprocess.run(
        hook, input=json.dumps(payload), capture_output=True, text=True, cwd=alice, check=True
    )

    assert "Use the queue" in finished.stdout
    assert "fastembed" not in finished.stderr and "onnxruntime" not in finished.stderr
