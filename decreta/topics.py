"""`decreta topics`: files entries into topics, the features or areas they are about, so
the graph clusters around a written summary rather than a bare tag. A topic is an
ordinary entry of type `topic`; its `related` field lists its members.

One tool-less Claude call sees only titles: the existing topics, and the entries in no
topic yet, capped per run. So the cost grows with what is new, never with the whole
folder, and a run with nothing new costs nothing.

Only company-wide entries already merged are filed. A topic is shown to everyone, and its
`related` list names members by an id built from their title, so filing a private or team
entry, or one still on an unmerged branch, would show it to people who may not see it."""

from collections.abc import Collection
from dataclasses import dataclass, field, replace

from decreta import git
from decreta.claude import reply_from_an_agent
from decreta.context import entries_for, stages_in
from decreta.entry import (
    Entry,
    current_time,
    new_entry,
    raise_if_invalid,
    with_contributor,
    with_related_added,
)
from decreta.entry_folder import save_entry
from decreta.project import Project

MOST_ENTRIES_PER_RUN = 200
LONGEST_TITLE = 80
CLAUDE_TIMEOUT = 120

TOPICS_PROMPT = """\
File a software team's recorded decisions into topics: the features or areas of the \
product they are about, such as "Search" or "Access control". A topic usually holds \
several entries.

Existing topics, one per line as id: title:
{topics}

Entries in no topic yet, one per line as id: title:
{entries}

Put each entry into the one topic it is mainly about, preferring an existing topic. Leave \
out an entry no topic fits. Reply with these lines only, nothing else:
ADD <existing topic id> <entry id> <entry id> ...
NEW <short topic title> | <one sentence on what the topic covers> | <entry id> <entry id> ..."""


@dataclass
class NewTopic:
    title: str
    summary: str
    members: list[str]


@dataclass
class Filing:
    additions: dict[str, list[str]] = field(default_factory=dict)
    new_topics: list[NewTopic] = field(default_factory=list)

    @property
    def filed_count(self) -> int:
        added = sum(len(members) for members in self.additions.values())
        return added + sum(len(topic.members) for topic in self.new_topics)


def file_into_topics(project: Project, author: str, branch: str | None) -> str:
    stage_for = stages_in(project)
    visible = entries_for(project, stage_for)
    topics = [entry for entry in visible if is_shared_topic(entry)]
    waiting = [
        entry
        for entry in entries_in_no_topic(visible, topics)
        if entry.visibility == "company" and stage_for(entry) == "current"
    ]
    if not waiting:
        return "No company-wide, merged entries are waiting for a topic"
    batch = waiting[:MOST_ENTRIES_PER_RUN]
    reply = reply_from_an_agent(prompt_for(topics, batch), CLAUDE_TIMEOUT)
    if reply is None:
        return "Neither Claude Code nor Codex is available, so no entries were filed into topics"
    open_topics = [topic for topic in topics if not topic.is_locked]
    locked_titles = {topic.title.casefold() for topic in topics if topic.is_locked}
    filing = filing_from(reply, open_topics, {entry.id for entry in batch}, locked_titles)
    save_all(project, entries_to_save(project, filing, open_topics, author, branch))
    return summary_of_filing(filing, len(waiting) - len(batch))


def topics_changed_by_moving(
    decision_id: str, topics: list[Entry], to: Entry | None, person: str
) -> list[Entry]:
    """Those of `topics` that change so that `decision_id` is only in `to`, or in none. The one
    it joins comes first, so a move cut short never leaves it out of both."""
    joined = []
    if to is not None and decision_id not in to.related:
        joined = [with_contributor(with_related_added(to, (decision_id,)), person)]
    left = [
        with_contributor(
            replace(
                topic,
                related=tuple(other for other in topic.related if other != decision_id),
                updated_at=current_time(),
            ),
            person,
        )
        for topic in topics
        if decision_id in topic.related and (to is None or topic.id != to.id)
    ]
    return joined + left


def is_shared_topic(entry: Entry) -> bool:
    return entry.type == "topic" and entry.visibility == "company"


def entries_in_no_topic(entries: list[Entry], topics: list[Entry]) -> list[Entry]:
    members = {member for topic in topics for member in topic.related}
    return [entry for entry in entries if entry.type != "topic" and entry.id not in members]


def prompt_for(topics: list[Entry], entries: list[Entry]) -> str:
    return TOPICS_PROMPT.format(
        topics=titles_of(topics) or "(none yet)", entries=titles_of(entries)
    )


def titles_of(entries: list[Entry]) -> str:
    return "\n".join(f"{entry.id}: {entry.title}" for entry in entries)


def filing_from(
    reply: str,
    open_topics: list[Entry],
    entry_ids: set[str],
    locked_titles: Collection[str] = (),
) -> Filing:
    """Only ids Decreta actually sent are trusted, each entry is filed once, and a locked
    topic is never offered a member, so a confused or steered reply changes nothing
    it should not."""
    filing = Filing()
    taken: set[str] = set()
    topic_ids_by_title = {topic.title.casefold(): topic.id for topic in open_topics}
    for line in reply.splitlines():
        command, _, rest = line.strip().partition(" ")
        if command == "ADD":
            add_to_existing_topic(
                filing, rest.split(), set(topic_ids_by_title.values()), entry_ids, taken
            )
        elif command == "NEW":
            parts = rest.split("|")
            if parts[0].strip().casefold() not in locked_titles:
                add_new_topic(filing, parts, topic_ids_by_title, entry_ids, taken)
    return filing


def add_to_existing_topic(
    filing: Filing, words: list[str], topic_ids: set[str], entry_ids: set[str], taken: set[str]
) -> None:
    if not words or words[0] not in topic_ids:
        return
    members = unclaimed(words[1:], entry_ids, taken)
    if members:
        filing.additions.setdefault(words[0], []).extend(members)


def add_new_topic(
    filing: Filing,
    parts: list[str],
    topic_ids_by_title: dict[str, str],
    entry_ids: set[str],
    taken: set[str],
) -> None:
    """A new topic named like an existing one, or like another new one in the same
    reply, joins it instead of making a twin."""
    if len(parts) != 3:
        return
    title, summary, ids = (part.strip() for part in parts)
    if not title or not summary or len(title) > LONGEST_TITLE:
        return
    if title.casefold() in topic_ids_by_title:
        words = [topic_ids_by_title[title.casefold()], *ids.split()]
        add_to_existing_topic(filing, words, set(topic_ids_by_title.values()), entry_ids, taken)
        return
    members = unclaimed(ids.split(), entry_ids, taken)
    twin = next(
        (new for new in filing.new_topics if new.title.casefold() == title.casefold()), None
    )
    if twin:
        twin.members.extend(members)
    elif members:
        filing.new_topics.append(NewTopic(title, summary, members))


def unclaimed(ids: list[str], entry_ids: set[str], taken: set[str]) -> list[str]:
    fresh = [entry_id for entry_id in dict.fromkeys(ids) if entry_id in entry_ids - taken]
    taken.update(fresh)
    return fresh


def entries_to_save(
    project: Project, filing: Filing, open_topics: list[Entry], author: str, branch: str | None
) -> list[Entry]:
    by_id = {topic.id: topic for topic in open_topics}
    grown = [
        with_contributor(with_related_added(by_id[topic_id], tuple(members)), author)
        for topic_id, members in filing.additions.items()
    ]
    created = [
        replace(
            new_topic(project, new.title, author, branch),
            body=new.summary,
            related=tuple(new.members),
        )
        for new in filing.new_topics
    ]
    return grown + created


def new_topic(project: Project, title: str, author: str, branch: str | None) -> Entry:
    return new_entry(
        "topic",
        title,
        "",
        "company",
        author,
        repo=project.repo,
        branch=branch,
        base_commit=git.base_commit(project.code_root, project.main_branch),
    )


def save_all(project: Project, entries: list[Entry]) -> None:
    """Every entry is checked before any is written, so a bad reply cannot leave half a
    filing on disk."""
    for entry in entries:
        raise_if_invalid(entry)
    for entry in entries:
        save_entry(project.folder_for(entry), entry)


def summary_of_filing(filing: Filing, left_over: int) -> str:
    summary = (
        f"Entries filed into topics: {filing.filed_count}; new topics: {len(filing.new_topics)}"
    )
    if left_over:
        summary += f"; still waiting: {left_over}, so run it again"
    return summary
