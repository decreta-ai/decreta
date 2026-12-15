"""`decreta history`: how a decision changed, and what it replaced. Nothing injects this
automatically; an agent fetches it only when it chooses to, with `decreta history ID`.
"""

import contextlib
from pathlib import Path

from decreta import cloud, git
from decreta.entry import Entry, InvalidEntryError
from decreta.entry_file import EntryFileError, entry_from_text
from decreta.entry_folder import file_for
from decreta.project import Project, entry_visible_to
from decreta.visibility import Reader


def text_for(project: Project, reader: Reader, entry: Entry) -> str:
    lines = [f"**{entry.title}** (id: {entry.id})", entry.body.strip()]
    earlier_versions = (
        versions_from_the_cloud(project, entry)
        if project.cloud_server and entry.visibility != "private"
        else versions_of(project.folder_for(entry), entry.id)
    )
    if earlier_versions:
        lines += ["", "Earlier versions, oldest first:"]
        lines += [version_line(version) for version in earlier_versions]
    replaced = replaced_chain(project, reader, entry)
    if replaced:
        lines += ["", "What this replaced, most recent first:"]
        lines += [version_line(earlier) for earlier in replaced]
    return "\n".join(lines)


def version_line(entry: Entry) -> str:
    reason = f" ({entry.why_changed})" if entry.why_changed else ""
    return f"- {entry.updated_at:%Y-%m-%d}: {entry.title}{reason}\n  {entry.body.strip()}"


def versions_from_the_cloud(project: Project, entry: Entry) -> list[Entry]:
    versions = []
    for text in cloud.earlier_versions(project, entry.id):
        with contextlib.suppress(EntryFileError, InvalidEntryError):
            versions.append(entry_from_text(text))
    return versions


def versions_of(folder: Path, entry_id: str) -> list[Entry]:
    """Every version Git has recorded of this entry's file, oldest first. Empty for a
    private entry (never in a Git repo of its own) or one not shared yet."""
    root = git.repo_root(folder)
    if root is None:
        return []
    relative = file_for(folder, entry_id).relative_to(Path(root).resolve()).as_posix()
    versions = []
    for commit in git.commits_that_touched(Path(root), relative):
        text = git.content_at_commit(Path(root), commit, relative)
        if text is not None:
            with contextlib.suppress(EntryFileError, InvalidEntryError):
                versions.append(entry_from_text(text))
    return versions


def replaced_chain(project: Project, reader: Reader, entry: Entry) -> list[Entry]:
    """What this entry replaced, and what that replaced, stopping at the first the reader
    may not see, so history never shows more than the reader could already see. Also stops
    if a chain loops back on itself, so a bad edit cannot hang this forever."""
    chain: list[Entry] = []
    seen_ids = {entry.id}
    replaces = entry.replaces
    while replaces and replaces not in seen_ids:
        earlier = entry_visible_to(project, reader, replaces)
        if earlier is None:
            break
        chain.append(earlier)
        seen_ids.add(earlier.id)
        replaces = earlier.replaces
    return chain
