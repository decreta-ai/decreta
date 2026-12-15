from pathlib import Path

import pytest

from decreta.entry import InvalidEntryError
from decreta.entry_file import EntryFileError, entry_as_text
from decreta.entry_folder import entry_with_id, read_folder, save_entry
from tests.helpers import an_entry


def test_saved_entries_can_be_read_back(tmp_path: Path) -> None:
    first = an_entry(id="first")
    second = an_entry(id="second", title="Another decision")

    save_entry(tmp_path, first)
    save_entry(tmp_path, second)

    assert read_folder(tmp_path).entries == [first, second]


def test_saving_again_replaces_the_earlier_version(tmp_path: Path) -> None:
    save_entry(tmp_path, an_entry(title="First wording"))
    save_entry(tmp_path, an_entry(title="Better wording"))

    assert [entry.title for entry in read_folder(tmp_path).entries] == ["Better wording"]


def test_a_missing_folder_is_simply_empty(tmp_path: Path) -> None:
    contents = read_folder(tmp_path / "does-not-exist")

    assert contents.entries == []
    assert contents.unreadable_files == {}


def test_a_broken_file_is_reported_without_hiding_the_good_ones(tmp_path: Path) -> None:
    save_entry(tmp_path, an_entry(id="good"))
    (tmp_path / "broken.md").write_text("not an entry", encoding="utf-8")

    contents = read_folder(tmp_path)

    assert [entry.id for entry in contents.entries] == ["good"]
    assert list(contents.unreadable_files) == [tmp_path / "broken.md"]


def test_a_file_whose_name_does_not_match_its_id_is_reported(tmp_path: Path) -> None:
    (tmp_path / "other.md").write_text(entry_as_text(an_entry(id="real")), encoding="utf-8")

    contents = read_folder(tmp_path)

    assert contents.entries == []
    assert "names must match" in contents.unreadable_files[tmp_path / "other.md"]


def test_a_file_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    entry = an_entry(id="from-windows")
    (tmp_path / "from-windows.md").write_bytes(entry_as_text(entry).encode("utf-8-sig"))

    assert read_folder(tmp_path).entries == [entry]


def test_an_entry_can_be_found_by_its_id(tmp_path: Path) -> None:
    save_entry(tmp_path, an_entry(id="wanted"))

    assert entry_with_id(tmp_path, "wanted") == an_entry(id="wanted")
    assert entry_with_id(tmp_path, "missing") is None


def test_finding_an_entry_whose_file_is_broken_raises_a_clear_error(tmp_path: Path) -> None:
    (tmp_path / "broken.md").write_text("not an entry", encoding="utf-8")

    with pytest.raises(EntryFileError):
        entry_with_id(tmp_path, "broken")


def test_an_invalid_entry_is_never_saved(tmp_path: Path) -> None:
    with pytest.raises(InvalidEntryError):
        save_entry(tmp_path, an_entry(visibility="team", team=None))

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("unsafe_id", ["../escape", "sub/dir", ".hidden", ""])
def test_ids_that_could_escape_the_folder_are_refused(tmp_path: Path, unsafe_id: str) -> None:
    with pytest.raises(InvalidEntryError):
        entry_with_id(tmp_path, unsafe_id)


def test_saving_leaves_no_temporary_files_behind(tmp_path: Path) -> None:
    save_entry(tmp_path, an_entry())

    assert [path.suffix for path in tmp_path.iterdir()] == [".md"]


def test_saving_keeps_line_endings_as_they_are(tmp_path: Path) -> None:
    entry = an_entry(body="Line one\r\nLine two\n")

    save_entry(tmp_path, entry)

    assert read_folder(tmp_path).entries == [entry]


def test_a_file_that_is_not_text_is_reported_as_a_file_error(tmp_path: Path) -> None:
    (tmp_path / "binary.md").write_bytes(b"\xff\xfe\x00not text")

    with pytest.raises(EntryFileError):
        entry_with_id(tmp_path, "binary")
    assert list(read_folder(tmp_path).unreadable_files) == [tmp_path / "binary.md"]


def test_an_invalid_entry_in_a_file_is_reported_as_a_file_error(tmp_path: Path) -> None:
    text = entry_as_text(an_entry(id="bad")).replace("visibility: company", "visibility: team")
    (tmp_path / "bad.md").write_text(text, encoding="utf-8")

    with pytest.raises(EntryFileError):
        entry_with_id(tmp_path, "bad")
