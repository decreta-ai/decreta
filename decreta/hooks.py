"""The hooks Claude Code, Cursor and Codex call: `decreta hook <tool> <event>`.

Each reads the tool's JSON on stdin and prints the tool's JSON on stdout. A hook must never
break a session, so any failure prints nothing and is written to `~/.decreta/hook-errors.log`.

Safeguards, so agents change decisions only through the checked `decreta` command: agents
may not edit decision files directly. An agent may lock a decision when its person asks, but
unlocking, which reopens what a person pinned, needs a person's live approval in Claude Code
and is refused outright in Codex until that is verified safe there.
"""

import json
import re
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any

from decreta import cloud
from decreta.context import context_for_paths, context_for_session_start
from decreta.project import (
    NotAnDecretaProjectError,
    Project,
    decreta_home,
    find_project,
)
from decreta.sharing import sync

FILE_EDITING_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch")
PATH_KEYS = ("file_path", "notebook_path", "path", "target_file", "filePath")
PATCH_FILE_LINE = re.compile(
    r"^\*\*\* (?:Add|Update|Delete) File: (.+)$|^\*\*\* Move to: (.+)$", re.M
)
UNLOCKING_COMMAND = re.compile(r"decreta[\"']?\s+unlock\b")

EDITING_DECISIONS_REFUSED = (
    "Decision files are changed with `decreta update` or `decreta record`, not edited directly, "
    "so every change is checked."
)
UNLOCKING_ASK_REASON = (
    "Unlocking reopens a decision a person pinned, so it is normally done by a person. "
    "Allow this agent to unlock it this time?"
)
UNLOCKING_DENY_REASON = "Only a person can unlock a decision."

Reply = dict[str, Any]

# Short, so a slow network delays a session by seconds at most; hooks time out at 10.
SYNC_TIMEOUT = 4


def run_hook(tool: str, event: str) -> None:
    try:
        reply = reply_to(tool, event, json.load(sys.stdin))
    except NotAnDecretaProjectError:
        return
    except Exception:
        log_hook_error(tool, event)
        return
    if reply:
        print(json.dumps(reply))


def reply_to(tool: str, event: str, payload: dict[str, Any]) -> Reply | None:
    project = find_project(working_folder_of(payload))
    if event == "session-start":
        sync(project, timeout=SYNC_TIMEOUT)
        return session_start_reply(tool, context_for_session_start(project, decreta_command()))
    if event == "before-tool":
        return before_tool_reply(tool, project, payload)
    if event == "after-tool":
        return after_tool_reply(project, payload)
    raise ValueError(f"Unknown hook event: {event}")


def session_start_reply(tool: str, context: str) -> Reply:
    if tool == "cursor":
        return {"additional_context": context}
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}


def before_tool_reply(tool: str, project: Project, payload: dict[str, Any]) -> Reply | None:
    """Claude Code and Codex. Cursor cannot add context before a tool runs."""
    paths = paths_in(payload)
    command = shell_command_in(payload)
    if any(project.is_decision_file(path) for path in [*paths, *paths_named_in(command, payload)]):
        return refusal(EDITING_DECISIONS_REFUSED)
    if UNLOCKING_COMMAND.search(command):
        return unlocking_reply(tool)
    files = paths + files_named_in(command, payload, project)
    if project.cloud_server and files:
        cloud.pull(project)
    context = context_for_paths(project, files)
    if context is None:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}


def unlocking_reply(tool: str) -> Reply:
    """Claude Code's "ask" is confirmed (from Claude Code's own docs) to prompt a person, or
    fail closed with no one to ask. Codex's own handling of "ask" is not yet verified, so it
    keeps the older flat refusal until it is, rather than risk an unrecognised value quietly
    falling through to Codex's own default."""
    if tool == "claude":
        return ask_permission(UNLOCKING_ASK_REASON)
    return refusal(UNLOCKING_DENY_REASON)


def after_tool_reply(project: Project, payload: dict[str, Any]) -> Reply | None:
    """Cursor only: the earliest point at which it lets a hook add context to an edit."""
    if project.cloud_server:
        cloud.pull(project)
    context = context_for_paths(project, paths_in(payload))
    return {"additional_context": context} if context else None


def refusal(reason: str) -> Reply:
    return decision("deny", reason)


def ask_permission(reason: str) -> Reply:
    """Unlike a refusal, this falls through to the tool's own permission prompt, so a
    person watching the session can approve it in the moment. In a headless run with no
    one to ask, the tool denies it instead of silently allowing it."""
    return decision("ask", reason)


def decision(permission_decision: str, reason: str) -> Reply:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": permission_decision,
            "permissionDecisionReason": reason,
        }
    }


def paths_in(payload: dict[str, Any]) -> list[Path]:
    """Relative paths are taken from the folder the agent is working in, not the repo root."""
    if payload.get("tool_name") not in FILE_EDITING_TOOLS:
        return []
    tool_input = payload.get("tool_input") or {}
    if payload["tool_name"] == "apply_patch":
        named = paths_in_patch(str(tool_input.get("command", "")))
    else:
        named = [str(tool_input[key]) for key in PATH_KEYS if tool_input.get(key)]
    return [working_folder_of(payload) / path for path in named]


def paths_named_in(command: str, payload: dict[str, Any]) -> list[Path]:
    """Every word of a shell command that could be a path, so `sed -i ... decisions/x.md`
    is caught as well as an edit. Best effort: a shell can always build a path in ways no
    simple check can see, which is why the decisions repo's history is the backstop."""
    words = [word.strip("\"'<>|&;()") for word in command.split()]
    return [working_folder_of(payload) / word for word in words if word]


def files_named_in(command: str, payload: dict[str, Any], project: Project) -> list[Path]:
    """Agents often write code through the shell (`cat > checkout.py <<EOF`) rather than an
    edit tool, so a repo file named in a command is told about the same way as an edit."""
    root = project.code_root.resolve()
    named = []
    for path in paths_named_in(command, payload):
        resolved = path.resolve()
        if resolved.is_file() and resolved.is_relative_to(root) and resolved not in named:
            named.append(resolved)
    return named


def paths_in_patch(patch: str) -> list[str]:
    return [path.strip() for match in PATCH_FILE_LINE.findall(patch) for path in match if path]


def shell_command_in(payload: dict[str, Any]) -> str:
    if payload.get("tool_name") not in ("Bash", "Shell"):
        return ""
    return str((payload.get("tool_input") or {}).get("command", ""))


def working_folder_of(payload: dict[str, Any]) -> Path:
    roots = payload.get("workspace_roots") or ["."]
    return Path(payload.get("cwd") or roots[0])


def decreta_command() -> str:
    """How an agent should run Decreta on this machine, installed or not."""
    if shutil.which("decreta"):
        return "decreta"
    launcher = Path(__file__).resolve().parent.parent / "bin" / "decreta"
    return f'"{sys.executable}" "{launcher}"'


def log_hook_error(tool: str, event: str) -> None:
    try:
        decreta_home().mkdir(parents=True, exist_ok=True)
        with (decreta_home() / "hook-errors.log").open("a", encoding="utf-8") as log:
            log.write(f"--- {tool} {event}\n{traceback.format_exc()}\n")
    except OSError:
        pass
