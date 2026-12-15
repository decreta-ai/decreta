"""`decreta index`: Claude Code reads the codebase and records one architecture note per
component, linked with [[links]] so the decisions folder opens as a graph in Obsidian.
Decreta runs no model of its own; this uses the developer's own Claude Code.
"""

import shutil
import subprocess

from decreta.project import Project

CLAUDE_TIMEOUT = 30 * 60

COMPONENT_NOTES_PROMPT = """\
Read this codebase and record a map of it for the team's future coding agents.

1. Run `{command} list` to see what is already recorded. Where an entry tagged
   architecture already covers a component, change it with `{command} update ID` rather than
   recording it again.
2. For each other main component (5 to 15 of them, fewer for a small codebase), run
   `{command} record --tag architecture --title "<component>: <what it is for>"
   --body "<what it does, and which components it uses or is used by>" --path <its folder>`.
   Keep the id each one prints.
3. Then run `{command} update ID --body "..."` on each, naming related components as [[ID]].

Only record what the code shows; do not guess at reasons. Do not edit any files."""

DECRETA_COMMANDS_ONLY = "Bash({command} list:*),Bash({command} record:*),Bash({command} update:*)"


def write_component_notes(project: Project, command: str) -> str:
    claude = shutil.which("claude")
    if claude is None:
        return "Claude Code is not installed, so no component notes were written"
    try:
        finished = subprocess.run(
            claude_arguments(claude, command),
            input=COMPONENT_NOTES_PROMPT.format(command=command),
            text=True,
            cwd=project.code_root,
            timeout=CLAUDE_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as problem:
        return f"Claude Code could not finish the component notes: {problem}"
    if finished.returncode != 0:
        return "Claude Code stopped with an error; any notes it recorded are kept"
    return "Component notes written by Claude Code"


def claude_arguments(claude: str, command: str) -> list[str]:
    """Claude may read but only run Decreta's own commands, and may not edit or go online,
    so text planted in the code it reads has little to work with. These add to the user's
    own permission rules rather than replace them. The prompt goes on stdin, which survives
    Windows command shims intact."""
    return [
        claude,
        "-p",
        "--permission-mode",
        "default",
        "--allowedTools",
        f"Read,Grep,Glob,{DECRETA_COMMANDS_ONLY.format(command=command)}",
        "--disallowedTools",
        "Edit,Write,MultiEdit,NotebookEdit,WebFetch,WebSearch",
    ]
