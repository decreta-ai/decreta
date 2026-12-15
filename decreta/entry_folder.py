"""A folder of entry files, one markdown file per entry, named after the entry's id."""

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from decreta.entry import Entry, InvalidEntryError, problems_with_the_id
from decreta.entry_file import EntryFileError, entry_as_text, entry_from_text

ENTRY_FILE_SUFFIX = ".md"
FILE_ENCODING = "utf-8"
READ_ENCODING = "utf-8-sig"  # Some Windows editors put a byte-order mark at the start.


@dataclass
class FolderContents:
    entries: list[Entry] = field(default_factory=list)
    unreadable_files: dict[Path, str] = field(default_factory=dict)


def save_entry(folder: Path, entry: Entry) -> Path:
    text = entry_as_text(entry)
    folder.mkdir(parents=True, exist_ok=True)
    path = file_for(folder, entry.id)
    write_file_safely(path, text)
    return path


def read_folder(folder: Path) -> FolderContents:
    contents = FolderContents()
    for path in entry_files_in(folder):
        try:
            contents.entries.append(entry_in_file(path))
        except EntryFileError as problem:
            contents.unreadable_files[path] = str(problem)
    return contents


def entry_with_id(folder: Path, entry_id: str) -> Entry | None:
    """Raises EntryFileError if the entry's file exists but does not hold a valid entry."""
    path = file_for(folder, entry_id)
    if not path.is_file():
        return None
    return entry_in_file(path)


def entry_in_file(path: Path) -> Entry:
    try:
        entry = entry_from_text(text_exactly_as_saved(path))
    except (InvalidEntryError, UnicodeDecodeError, OSError) as problem:
        raise EntryFileError(f"{path.name} does not hold a valid entry: {problem}") from problem
    if path.stem != entry.id:
        raise EntryFileError(f"{path.name} holds the entry {entry.id!r}; the names must match")
    return entry


def text_exactly_as_saved(path: Path) -> str:
    """Python's normal reading turns Windows line endings into plain ones, which would
    quietly change the body."""
    with path.open(encoding=READ_ENCODING, newline="") as file:
        return file.read()


def entry_files_in(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(folder.glob(f"*{ENTRY_FILE_SUFFIX}"))


def file_for(folder: Path, entry_id: str) -> Path:
    if problems_with_the_id(entry_id):
        raise InvalidEntryError(f"Not a valid entry id: {entry_id!r}")
    return folder / f"{entry_id}{ENTRY_FILE_SUFFIX}"


def write_file_safely(path: Path, text: str) -> None:
    """Write to a temporary file first, so a crash never leaves half an entry behind."""
    handle, temporary_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding=FILE_ENCODING, newline="") as temporary_file:
            temporary_file.write(text)
        os.replace(temporary_path, path)
    except BaseException:
        Path(temporary_path).unlink(missing_ok=True)
        raise
