"""What `decreta record` and `decreta update` print after saving: the existing decisions
closest in meaning to the one just saved, so the agent spots a duplicate or a clash with a
teammate while it can still act on it, not after both are followed."""

from decreta import similarity
from decreta.context import entries_for, stages_in, summary_of
from decreta.entry import Entry
from decreta.project import Project
from decreta.search import shortlisted
from decreta.similarity import Vector
from decreta.vectors import vectors_of

MOST_SHOWN = 3

HEADING = "Closest decisions you may see; check yours against them:"

GUIDANCE = """\
Same decision? Update that one (`decreta update ID`) rather than keep two. Conflicts with \
a change the person asked for? Record yours with `--replaces ID`. Conflicts with a \
teammate's decision the person did not mention? Follow it, or stop and ask the person \
which wins; never quietly overrule a colleague. A decree (locked) is only ever followed."""


def decisions_near(project: Project, entry: Entry) -> str | None:
    stage_for = stages_in(project)
    others = [
        other
        for other in entries_for(project, stage_for)
        if other.id not in (entry.id, entry.replaces)
    ]
    nearest = nearest_to(entry, others, vectors_of(project, [entry, *others]))
    if not nearest:
        return None
    lines = [
        summary_of(other, stage_for(other), likeness_labels(likeness))
        for other, likeness in nearest
    ]
    return "\n".join([HEADING, *lines, GUIDANCE])


def nearest_to(
    entry: Entry, others: list[Entry], vectors: dict[str, Vector] | None
) -> list[tuple[Entry, float | None]]:
    """Without the embedding model, the closest by shared words, with no likeness to show."""
    if vectors is None:
        matches = shortlisted(others, similarity.text_of(entry))[:MOST_SHOWN]
        return [(other, None) for other in matches]
    by_id = {other.id: other for other in others}
    candidates = {other.id: vectors[other.id] for other in others}
    ranked = similarity.closest(vectors[entry.id], candidates, MOST_SHOWN)
    return [(by_id[other_id], likeness) for other_id, likeness in ranked]


def likeness_labels(likeness: float | None) -> tuple[str, ...]:
    if likeness is None:
        return ()
    if likeness > similarity.OVERLAP_THRESHOLD:
        return (f"likeness {likeness:.2f}", "may overlap")
    return (f"likeness {likeness:.2f}",)
