"""`decreta graph`: a single HTML file drawing the reader's decisions as a map of concepts.
Each node is a topic, the feature or area its decisions are about, so the map stays a
few dozen nodes however many decisions there are; clicking one lists its decisions.
Two concepts are linked when their decisions are: one replaces, names (`[[id]]`) or
lists as `related` a decision in the other, or both touch the same file.

It is the same map Decreta Cloud shows, built from the same source (decreta/design/app),
with the data in the same shape; only what needs a server (comments, reviews, unlocking,
live updates) is left out. Static and self-contained: no server, no model call, and no
network request once it is open.
"""

import html
import json
import re
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import cast

from decreta import design
from decreta.context import shortened, stage_label, stages_in
from decreta.entry import Entry
from decreta.history import replaced_chain
from decreta.project import Project
from decreta.stage import Stage
from decreta.visibility import Reader

WIKILINK = re.compile(r"\[\[([A-Za-z0-9][A-Za-z0-9_-]*)\]\]")
# An entry id cannot contain ':', so this can never collide with a topic's id.
UNFILED = ":unfiled"

Concept = dict[str, object]
Link = dict[str, object]

Person = dict[str, str | None]

AGENT_SESSION = "claude-session:"
IN_FLIGHT: tuple[Stage, ...] = ("local", "in_progress", "proposed")

BUILT = resources.files("decreta.design").joinpath("map-build")
# Nothing is fetched: the script, styles, fonts and data are all in the page.
POLICY = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "font-src data:; img-src data:; base-uri 'none'; form-action 'none'"
)
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<title>Decreta: {title}</title>
<style>{fonts}
{styles}</style>
</head>
<body>
<div id="root"></div>
<script id="decreta-data" type="application/json">{data}</script>
<script type="module">{script}</script>
</body>
</html>
"""


def graph_html(project: Project, reader: Reader, visible: list[Entry]) -> str:
    snapshot = {
        "project": project.name,
        "written": f"{datetime.now():%d %B %Y at %H:%M}",
        "map": map_data(project, reader, visible),
    }
    return PAGE.format(
        policy=POLICY,
        title=html.escape(project.name),
        fonts=design.font_faces(None),
        styles=BUILT.joinpath("decreta-map.css").read_text("utf-8"),
        data=escaped_for_a_script_tag(json.dumps(snapshot)),
        script=escaped_for_a_script_tag(BUILT.joinpath("decreta-map.js").read_text("utf-8")),
    )


def map_data(project: Project, reader: Reader, visible: list[Entry]) -> dict[str, object]:
    """The map in the shape Decreta Cloud serves it, so one map draws both."""
    stage_for = stages_in(project)
    current_ids = {entry.id for entry in visible}
    entries = entries_to_draw(project, reader, visible)
    topics = [entry for entry in visible if entry.type == "topic"]
    decisions = [entry for entry in entries if entry.type != "topic"]
    concept_of = concepts_of(decisions, topics)
    concepts = concepts_for(topics, decisions, concept_of, stage_for, current_ids)
    by_id = {entry.id: entry for entry in decisions}
    for concept in concepts:
        for item in cast(list[dict[str, object]], concept["decisions"]):
            entry = by_id[str(item["id"])]
            item.update(who_and_where(entry, stage_for(entry), person_named))
    current = [entry for entry in decisions if entry.id in current_ids]
    return {
        "concepts": concepts,
        "links": links_between(decisions, concept_of),
        "in_flight": branches_in_flight(current, stage_for, person_named, concept_of),
        "people": people_with_counts(current, stage_for, person_named),
        "reviews_waiting_on_you": [],
    }


def person_named(email: str) -> Person:
    """On this machine a person is only their email; Cloud adds their name and picture."""
    return {"email": email, "name": None, "github": None, "avatar": None, "role": None}


def who_and_where(entry: Entry, stage: Stage, person: Callable[[str], Person]) -> dict[str, object]:
    """Who made a decision and where its branch is. Comments, reviews and overlaps start
    empty; Cloud fills them in."""
    return {
        "body": entry.body.strip(),
        "stage": stage,
        "branch": entry.branch,
        "is_decree": entry.is_locked,
        "author": person(entry.author),
        "contributors": [
            person(other) for other in entry.contributors if not other.startswith(AGENT_SESSION)
        ],
        "agent_sessions": [
            other.removeprefix(AGENT_SESSION)
            for other in entry.contributors
            if other.startswith(AGENT_SESSION)
        ],
        "comments": [],
        "reviews": [],
        "work": [],
        "contradicts": [],
    }


def branches_in_flight(
    decisions: list[Entry],
    stage_for: Callable[[Entry], Stage],
    person: Callable[[str], Person],
    concept_of: dict[str, str],
) -> list[dict[str, object]]:
    """Each branch with decisions not yet merged, most recently active first."""
    branches: dict[tuple[str, str], list[Entry]] = {}
    for entry in sorted(decisions, key=lambda entry: entry.updated_at, reverse=True):
        if stage_for(entry) in IN_FLIGHT and entry.branch:
            branches.setdefault((entry.author, entry.branch), []).append(entry)
    return [
        {
            "author": person(author),
            "branch": branch,
            "stage": stage_for(entries[0]),
            "decisions": [
                {"id": entry.id, "title": entry.title, "concept": concept_of[entry.id]}
                for entry in entries
            ],
        }
        for (author, branch), entries in branches.items()
    ]


def people_with_counts(
    decisions: list[Entry], stage_for: Callable[[Entry], Stage], person: Callable[[str], Person]
) -> list[dict[str, object]]:
    """Everyone who made a current decision, most decisions first."""
    made = Counter(entry.author for entry in decisions)
    return [
        {
            **person(email),
            "id": number,
            "decisions": count,
            "in_flight": sum(
                1 for entry in decisions if entry.author == email and stage_for(entry) in IN_FLIGHT
            ),
        }
        for number, (email, count) in enumerate(made.most_common(), start=1)
    ]


def escaped_for_a_script_tag(data: str) -> str:
    """A title or body can contain '</script>'; the HTML parser ends a script block on
    that literal text regardless of JSON/JS string quoting, so it must never reach the
    page unescaped. '<\\/' is still valid JSON and decodes back to '</' when parsed."""
    return data.replace("</", "<\\/")


def entries_to_draw(project: Project, reader: Reader, visible: list[Entry]) -> list[Entry]:
    """What the reader may currently see, plus whatever each one replaced, however far
    back, so a concept lists a decision's history, not just its latest version."""
    by_id = {entry.id: entry for entry in visible}
    for entry in visible:
        for ancestor in replaced_chain(project, reader, entry):
            by_id.setdefault(ancestor.id, ancestor)
    return list(by_id.values())


def concepts_of(decisions: list[Entry], topics: list[Entry]) -> dict[str, str]:
    """Each decision's concept: the first topic listing it; else, for a replaced decision,
    the concept of whatever replaced it; else Unfiled."""
    filed: dict[str, str] = {}
    for topic in topics:
        for member in topic.related:
            filed.setdefault(member, topic.id)
    replaced_by = {entry.replaces: entry.id for entry in decisions if entry.replaces}
    return {
        entry.id: filed.get(entry.id) or concept_of_replacement(entry.id, filed, replaced_by)
        for entry in decisions
    }


def concept_of_replacement(
    entry_id: str, filed: dict[str, str], replaced_by: dict[str, str]
) -> str:
    seen = {entry_id}
    while entry_id in replaced_by:
        entry_id = replaced_by[entry_id]
        if entry_id in filed:
            return filed[entry_id]
        if entry_id in seen:
            break
        seen.add(entry_id)
    return UNFILED


def concepts_for(
    topics: list[Entry],
    decisions: list[Entry],
    concept_of: dict[str, str],
    stage_for: Callable[[Entry], Stage],
    current_ids: set[str],
) -> list[Concept]:
    """Biggest concept first; a concept none of whose decisions the reader may see is
    left out rather than drawn empty."""
    newest_first = sorted(decisions, key=lambda entry: entry.updated_at, reverse=True)
    members: dict[str, list[dict[str, object]]] = {}
    for entry in newest_first:
        item = decision_item(entry, stage_for, entry.id in current_ids)
        # An id tells what its entry is about, so one the reader may not see is left out.
        item["links"] = [
            {"id": target, "kind": kind}
            for target, kind in links_from(entry)
            if target in concept_of
        ]
        members.setdefault(concept_of[entry.id], []).append(item)
    named = [(topic.id, topic.title, topic.body.strip()) for topic in topics]
    unfiled_summary = "Decisions that are not in a topic yet."
    named.append((UNFILED, "Unfiled", unfiled_summary))
    concepts: list[Concept] = [
        {"id": concept_id, "name": name, "summary": summary, "decisions": members[concept_id]}
        for concept_id, name, summary in named
        if concept_id in members
    ]
    return sorted(concepts, key=lambda concept: -len(members[str(concept["id"])]))


def decision_item(
    entry: Entry, stage_for: Callable[[Entry], Stage], is_current: bool
) -> dict[str, object]:
    return {
        "id": entry.id,
        "title": entry.title,
        "labels": [entry.type, *status_of(entry, stage_for, is_current)],
        "date": f"{entry.updated_at:%Y-%m-%d}",
        # Full times, so lists can be sorted by when a decision was made or last changed.
        "created": entry.decided_at.isoformat(),
        "updated": entry.updated_at.isoformat(),
        "body": shortened(entry.body.strip()),
        "tags": list(entry.tags),
        "paths": list(entry.paths),
        "sources": list(entry.sources),
    }


def status_of(entry: Entry, stage_for: Callable[[Entry], Stage], is_current: bool) -> list[str]:
    labels = []
    if not is_current:
        labels.append("replaced")
    else:
        labels += stage_label(entry, stage_for(entry))
    if entry.is_locked:
        labels.append("decree")
    return labels


def links_between(decisions: list[Entry], concept_of: dict[str, str]) -> list[Link]:
    reasons: dict[tuple[str, str], Counter[str]] = {}
    for first, second, kind in concept_pairs(decisions, concept_of):
        if first != second:
            pair = (min(first, second), max(first, second))
            reasons.setdefault(pair, Counter())[kind] += 1
    return [
        {"from": pair[0], "to": pair[1], "weight": sum(counts.values()), "reasons": dict(counts)}
        for pair, counts in sorted(reasons.items())
    ]


def concept_pairs(
    decisions: list[Entry], concept_of: dict[str, str]
) -> Iterator[tuple[str, str, str]]:
    """Every decision-level link, as the two concepts it joins. A file counts once per
    pair of concepts touching it, however many decisions share it, so a file every
    decision mentions cannot outweigh real links."""
    for entry in decisions:
        for target, kind in links_from(entry):
            if target in concept_of:
                yield concept_of[entry.id], concept_of[target], kind
    for concepts in concepts_by_path(decisions, concept_of).values():
        ordered = sorted(concepts)
        for index, first in enumerate(ordered):
            for second in ordered[index + 1 :]:
                yield first, second, "files"


def links_from(entry: Entry) -> list[tuple[str, str]]:
    links = [(entry.replaces, "replaces")] if entry.replaces else []
    links += [(target, "mentions") for target in dict.fromkeys(WIKILINK.findall(entry.body))]
    links += [(target, "related") for target in entry.related]
    return [(target, kind) for target, kind in links if target != entry.id]


def concepts_by_path(decisions: list[Entry], concept_of: dict[str, str]) -> dict[str, set[str]]:
    by_path: dict[str, set[str]] = {}
    for entry in decisions:
        for path in entry.paths:
            by_path.setdefault(path, set()).add(concept_of[entry.id])
    return by_path


def write_graph(project: Project, reader: Reader, visible: list[Entry], out: Path) -> None:
    out.write_text(graph_html(project, reader, visible), encoding="utf-8")
