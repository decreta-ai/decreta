import json
from dataclasses import replace

from decreta.entry import Entry
from decreta.entry_folder import save_entry
from decreta.project import Project
from decreta.similarity import text_of
from decreta.vectors import cache_file_for, vectors_of
from tests.helpers import FakeModel, an_entry

CENTS = an_entry(id="2026-11-21-keep-prices-in-cents-a7b8", title="Keep prices in cents")
LEDGER = an_entry(id="2026-11-21-ledger-in-postgres-c3d4", title="Ledger in Postgres")
MINE = an_entry(id="2026-11-21-my-own-note-e5f6", title="My own note", visibility="private")


def saved(project: Project, *entries: Entry) -> list[Entry]:
    for entry in entries:
        save_entry(project.folder_for(entry), entry)
    return list(entries)


def test_vectors_are_cached_beside_each_entry_s_folder(
    project: Project, fake_model: FakeModel
) -> None:
    entries = saved(project, CENTS, MINE)

    vectors = vectors_of(project, entries)

    assert vectors is not None and set(vectors) == {CENTS.id, MINE.id}
    shared = json.loads(cache_file_for(project.decisions_folder).read_text("utf-8"))
    private = json.loads(cache_file_for(project.private_folder).read_text("utf-8"))
    assert set(shared) == {CENTS.id}
    assert set(private) == {MINE.id}
    assert shared[CENTS.id]["vector"] == vectors[CENTS.id]


def test_only_new_or_reworded_entries_are_embedded_again(
    project: Project, fake_model: FakeModel
) -> None:
    vectors_of(project, saved(project, CENTS, LEDGER))
    reworded = replace(CENTS, title="Keep every price in cents")
    fake_model.texts_encoded.clear()

    vectors_of(project, [reworded, LEDGER])

    assert fake_model.texts_encoded == [text_of(reworded)]


def test_nothing_is_embedded_or_written_when_nothing_changed(
    project: Project, fake_model: FakeModel
) -> None:
    entries = saved(project, CENTS, LEDGER)
    vectors_of(project, entries)
    cache = cache_file_for(project.decisions_folder)
    cache.write_text(cache.read_text("utf-8") + " ", encoding="utf-8")
    fake_model.texts_encoded.clear()

    vectors_of(project, entries)

    assert fake_model.texts_encoded == []
    assert cache.read_text("utf-8").endswith(" ")


def test_entries_no_longer_there_are_dropped_from_the_cache(
    project: Project, fake_model: FakeModel
) -> None:
    vectors_of(project, saved(project, CENTS, LEDGER))

    vectors_of(project, [LEDGER])

    cache = json.loads(cache_file_for(project.decisions_folder).read_text("utf-8"))
    assert set(cache) == {LEDGER.id}


def test_an_unreadable_cache_is_rebuilt(project: Project, fake_model: FakeModel) -> None:
    entries = saved(project, CENTS)
    vectors_of(project, entries)
    cache_file_for(project.decisions_folder).write_text("not json", encoding="utf-8")

    vectors = vectors_of(project, entries)

    assert vectors is not None and set(vectors) == {CENTS.id}


def test_the_cache_stays_out_of_the_decisions_folder(
    project: Project, fake_model: FakeModel
) -> None:
    vectors_of(project, saved(project, CENTS))
    assert not list(project.decisions_folder.glob("*.json"))


def test_without_the_model_there_are_no_vectors_and_no_cache(project: Project) -> None:
    assert vectors_of(project, saved(project, CENTS)) is None
    assert not cache_file_for(project.decisions_folder).exists()
