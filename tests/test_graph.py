import json
from dataclasses import replace
from datetime import timedelta
from typing import Any

from decreta.entry import Entry, as_replacement_for, new_entry
from decreta.entry_folder import save_entry
from decreta.graph import UNFILED, graph_html
from decreta.project import Project
from decreta.visibility import Reader

ALICE = "alice@example.com"


def snapshot_in(html: str) -> dict[str, Any]:
    marker = '<script id="decreta-data" type="application/json">'
    start = html.index(marker) + len(marker)
    end = html.index("</script>", start)
    snapshot: dict[str, Any] = json.loads(html[start:end])
    return snapshot


def data_in(html: str) -> dict[str, Any]:
    data: dict[str, Any] = snapshot_in(html)["map"]
    return data


def saved(project: Project, *entries: Entry) -> list[Entry]:
    for entry in entries:
        save_entry(project.folder_for(entry), entry)
    return list(entries)


def a_decision(title: str, body: str = "...", **changes: object) -> Entry:
    return replace(new_entry("decision", title, body, "company", ALICE), **changes)  # type: ignore[arg-type]


def a_topic(title: str, *members: Entry) -> Entry:
    related = tuple(member.id for member in members)
    return new_entry("topic", title, f"All about {title}.", "company", ALICE, related=related)


def concepts_by_name(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {concept["name"]: concept for concept in data["concepts"]}


def titles_in(concept: dict[str, Any]) -> list[str]:
    return [decision["title"] for decision in concept["decisions"]]


def test_each_concept_lists_its_topics_decisions_and_the_rest_are_unfiled(
    project: Project,
) -> None:
    queue, ledger, tabs = saved(
        project, a_decision("Queue"), a_decision("Ledger"), a_decision("Tabs")
    )
    (payments,) = saved(project, a_topic("Payments", queue, ledger))

    data = data_in(graph_html(project, Reader(ALICE), [queue, ledger, tabs, payments]))

    concepts = concepts_by_name(data)
    assert set(concepts) == {"Payments", "Unfiled"}
    assert sorted(titles_in(concepts["Payments"])) == ["Ledger", "Queue"]
    assert concepts["Payments"]["summary"] == "All about Payments."
    assert titles_in(concepts["Unfiled"]) == ["Tabs"]
    assert concepts["Unfiled"]["id"] == UNFILED


def test_the_biggest_concept_comes_first_and_decisions_are_newest_first(project: Project) -> None:
    old = a_decision("Old")
    new = a_decision("New", updated_at=old.updated_at + timedelta(days=1))
    alone = a_decision("Alone")
    saved(project, old, new, alone)
    big, small = saved(project, a_topic("Big", old, new), a_topic("Small", alone))

    data = data_in(graph_html(project, Reader(ALICE), [old, new, alone, big, small]))

    assert [concept["name"] for concept in data["concepts"]] == ["Big", "Small"]
    assert titles_in(data["concepts"][0]) == ["New", "Old"]


def test_a_replaced_decision_is_listed_in_its_replacements_concept(project: Project) -> None:
    (old,) = saved(project, a_decision("Old way"))
    (new,) = saved(project, as_replacement_for(old, a_decision("New way")))
    (topic,) = saved(project, a_topic("Payments", new))

    data = data_in(graph_html(project, Reader(ALICE), [new, topic]))

    (concept,) = data["concepts"]
    assert sorted(titles_in(concept)) == ["New way", "Old way"]
    replaced = next(item for item in concept["decisions"] if item["title"] == "Old way")
    assert "replaced" in replaced["labels"]


def test_a_replaced_decision_the_reader_cannot_see_never_appears(project: Project) -> None:
    secret = new_entry("decision", "Secret", "...", "private", ALICE)
    (secret,) = saved(project, secret)
    (public,) = saved(project, as_replacement_for(secret, a_decision("Public")))

    html = graph_html(project, Reader("bob@example.com"), [public])

    assert "Secret" not in html
    assert titles_in(data_in(html)["concepts"][0]) == ["Public"]


def test_a_concept_with_no_decisions_the_reader_can_see_is_left_out(project: Project) -> None:
    hidden = new_entry("decision", "Hidden plan", "...", "private", "carol@example.com")
    saved(project, hidden)
    (topic,) = saved(project, a_topic("Carol's things", hidden))

    html = graph_html(project, Reader(ALICE), [topic])

    assert data_in(html)["concepts"] == []
    assert hidden.id not in html
    assert "Hidden plan" not in html


def test_links_to_an_entry_the_reader_cannot_see_draw_nothing(project: Project) -> None:
    hidden = new_entry("decision", "Hidden", "...", "private", "carol@example.com", paths=("a.py",))
    pointer = a_decision("Pointer", f"See [[{hidden.id}]].", related=(hidden.id,), paths=("a.py",))
    saved(project, hidden, pointer)
    topics = saved(project, a_topic("Mine", pointer), a_topic("Carol's", hidden))

    data = data_in(graph_html(project, Reader(ALICE), [pointer, topics[0]]))

    assert data["links"] == []
    assert [concept["name"] for concept in data["concepts"]] == ["Mine"]
    assert data["concepts"][0]["decisions"][0]["links"] == []


def test_a_decision_replaced_twice_over_joins_the_latest_ones_concept(project: Project) -> None:
    (first,) = saved(project, a_decision("First"))
    (second,) = saved(project, as_replacement_for(first, a_decision("Second")))
    (third,) = saved(project, as_replacement_for(second, a_decision("Third")))
    (topic,) = saved(project, a_topic("Payments", third))

    data = data_in(graph_html(project, Reader(ALICE), [third, topic]))

    assert sorted(titles_in(data["concepts"][0])) == ["First", "Second", "Third"]


def test_a_replacement_loop_still_ends_and_files_both_as_unfiled(project: Project) -> None:
    first, second = a_decision("First"), a_decision("Second")
    first, second = replace(first, replaces=second.id), replace(second, replaces=first.id)
    saved(project, first, second)

    data = data_in(graph_html(project, Reader(ALICE), [first, second]))

    assert [concept["id"] for concept in data["concepts"]] == [UNFILED]


def test_concepts_link_when_their_decisions_replace_mention_or_relate(project: Project) -> None:
    target = a_decision("Target")
    replacer = as_replacement_for(target, a_decision("Replacer"))
    mentioner = a_decision("Mentioner", f"See [[{target.id}]] and again [[{target.id}]].")
    relater = a_decision("Relater", related=(target.id,))
    saved(project, target, replacer, mentioner, relater)
    topics = saved(project, a_topic("A", replacer, mentioner, relater), a_topic("B", target))

    data = data_in(graph_html(project, Reader(ALICE), [replacer, mentioner, relater, *topics]))

    (link,) = data["links"]
    assert link["reasons"] == {"replaces": 1, "mentions": 1, "related": 1}
    assert link["weight"] == 3
    assert {link["from"], link["to"]} == {topics[0].id, topics[1].id}


def test_each_decision_carries_the_decisions_it_names(project: Project) -> None:
    old, other, base = saved(project, *(a_decision(title) for title in ("Old", "Other", "Base")))
    (new,) = saved(
        project,
        a_decision("New", f"Builds on [[{base.id}]].", replaces=old.id, related=(other.id,)),
    )

    data = data_in(graph_html(project, Reader(ALICE), [new, other, base]))

    links = {item["title"]: item["links"] for item in data["concepts"][0]["decisions"]}
    assert links["New"] == [
        {"id": old.id, "kind": "replaces"},
        {"id": base.id, "kind": "mentions"},
        {"id": other.id, "kind": "related"},
    ]
    assert links["Old"] == links["Other"] == links["Base"] == []


def test_a_shared_file_counts_once_however_many_decisions_touch_it(project: Project) -> None:
    first, second, third = saved(
        project,
        a_decision("First", paths=("README.md",)),
        a_decision("Second", paths=("README.md",)),
        a_decision("Third", paths=("README.md",)),
    )
    topics = saved(project, a_topic("A", first, second), a_topic("B", third))

    data = data_in(graph_html(project, Reader(ALICE), [first, second, third, *topics]))

    assert [link["reasons"] for link in data["links"]] == [{"files": 1}]


def test_links_inside_one_concept_or_to_unseen_entries_draw_nothing(project: Project) -> None:
    target = a_decision("Target")
    mentioner = a_decision("Mentioner", f"See [[{target.id}]] and [[no-such-entry]].")
    saved(project, target, mentioner)
    (topic,) = saved(project, a_topic("One", target, mentioner))

    assert data_in(graph_html(project, Reader(ALICE), [target, mentioner, topic]))["links"] == []


def test_a_locked_decision_shows_as_a_decree_with_its_tags_and_paths(project: Project) -> None:
    (entry,) = saved(
        project,
        a_decision("Locked one", "Body.", is_locked=True, tags=("ci",), paths=("a.py",)),
    )

    (item,) = data_in(graph_html(project, Reader(ALICE), [entry]))["concepts"][0]["decisions"]

    assert item["labels"] == ["decision", "decree"]
    assert item["body"] == "Body."
    assert item["tags"] == ["ci"]
    assert item["paths"] == ["a.py"]


def test_a_title_cannot_close_the_script_tag_and_inject_markup(project: Project) -> None:
    (entry,) = saved(project, a_decision("</script><script>alert(1)</script>"))

    html = graph_html(project, Reader(ALICE), [entry])

    assert "</script><script>alert(1)</script>" not in html
    assert titles_in(data_in(html)["concepts"][0]) == ["</script><script>alert(1)</script>"]


def test_an_empty_graph_still_renders_a_valid_page(project: Project) -> None:
    html = graph_html(project, Reader(ALICE), [])

    assert html.startswith("<!doctype html>")
    assert data_in(html) == {
        "concepts": [],
        "links": [],
        "in_flight": [],
        "people": [],
        "reviews_waiting_on_you": [],
    }
    assert snapshot_in(html)["project"] == project.name


def test_each_decision_carries_what_the_cloud_map_draws(project: Project) -> None:
    (entry,) = saved(
        project,
        a_decision("Queue", "Body.", contributors=("bob@example.com", "claude-session:abc123")),
    )

    data = data_in(graph_html(project, Reader(ALICE), [entry]))

    (item,) = data["concepts"][0]["decisions"]
    assert item["author"] == {
        "email": ALICE,
        "name": None,
        "github": None,
        "avatar": None,
        "role": None,
    }
    assert [person["email"] for person in item["contributors"]] == ["bob@example.com"]
    assert item["agent_sessions"] == ["abc123"]
    assert all(item[name] == [] for name in ("comments", "reviews", "work", "contradicts"))
    assert [(person["email"], person["decisions"]) for person in data["people"]] == [(ALICE, 1)]


def test_the_page_loads_nothing_from_the_network(project: Project) -> None:
    html = graph_html(project, Reader(ALICE), [])

    assert "default-src 'none'" in html
    assert "http://" not in html.split("<script", 1)[0]
    assert "<script src" not in html and "<link" not in html
