"""The `decreta` command, used by agents and people alike."""

import argparse
import getpass
import importlib.util
import os
import subprocess
import sys
import urllib.parse
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from decreta import admin, cloud, git, graph, history, indexing, search, sharing, topics
from decreta.context import (
    context_for_session_start,
    entries_for,
    is_about,
    path_in_repo,
    stages_in,
    summary_of,
)
from decreta.entry import (
    VISIBILITIES,
    Entry,
    as_changed,
    as_replacement_for,
    new_entry,
    with_contributor,
    with_related_added,
    with_sources_added,
    with_tags_added,
)
from decreta.entry_folder import save_entry
from decreta.hooks import decreta_command, run_hook
from decreta.nearby import decisions_near
from decreta.project import (
    NotAnDecretaProjectError,
    Project,
    current_reader,
    entry_visible_to,
    find_project,
    raise_if_bad_project_name,
)
from decreta.setup import (
    TOOLS,
    add_git_hooks,
    prepare_decisions_folder,
    set_up,
    share_through_code_repo,
)
from decreta.vectors import vectors_of
from decreta.visibility import is_seen_by_every_reader_of

CLOUD_SERVER = "https://app.decreta.ai"
LOCAL_TEST_HOSTS = ("127.0.0.1", "localhost", "::1")


class CommandError(Exception):
    pass


def main(arguments: Sequence[str] | None = None) -> int:
    options = parser().parse_args(arguments)
    try:
        options.run(options)
        return 0
    except (CommandError, ValueError) as problem:
        print(f"decreta: {problem}", file=sys.stderr)
        return 1


def parser() -> argparse.ArgumentParser:
    commands = argparse.ArgumentParser(prog="decreta", description=__doc__)
    subcommands = commands.add_subparsers(required=True)

    record = subcommands.add_parser("record", help="record a new decision")
    record.add_argument("--title", required=True)
    record.add_argument("--body", required=True, help="what was decided and why")
    record.add_argument("--visibility", choices=VISIBILITIES, default="company")
    record.add_argument(
        "--team", action="append", default=[], help="who sees a team entry; repeat it for several"
    )
    record.add_argument("--path", action="append", default=[], help="a file or folder it is about")
    record.add_argument("--source", action="append", default=[], help="a PR, ticket or link")
    record.add_argument(
        "--tag", action="append", default=[], help="a topic this is about, for the graph"
    )
    record.add_argument(
        "--related", action="append", default=[], help="the id of an entry this one relates to"
    )
    record.add_argument("--replaces", help="the id of an entry this one takes over from")
    record.set_defaults(run=run_record)

    update = subcommands.add_parser("update", help="change an existing decision")
    update.add_argument("id")
    update.add_argument("--title")
    update.add_argument("--body")
    update.add_argument("--why", help="one line on why it changed, only if it matters")
    update.add_argument(
        "--tag", action="append", default=[], help="add a topic tag, kept alongside existing ones"
    )
    update.add_argument(
        "--related", action="append", default=[], help="add the id of an entry this relates to"
    )
    update.add_argument(
        "--source",
        action="append",
        default=[],
        help="add a PR, ticket or link, or commit:SHA once its code is committed",
    )
    topic = update.add_mutually_exclusive_group()
    topic.add_argument(
        "--topic", help="move it to this topic, by name or id; a new name makes a new topic"
    )
    topic.add_argument("--no-topic", action="store_true", help="take it out of its topic")
    update.set_defaults(run=run_update)

    show = subcommands.add_parser("show", help="print one entry")
    show.add_argument("id")
    show.set_defaults(run=run_show)

    history_command = subcommands.add_parser(
        "history", help="how an entry changed, and what it replaced"
    )
    history_command.add_argument("id")
    history_command.set_defaults(run=run_history)

    lock_help = {
        "lock": "lock an entry, making it a decree no agent can change; agents lock when asked",
        "unlock": "unlock a decree so it can change again; only people may do this",
    }
    for name, is_locked in [("lock", True), ("unlock", False)]:
        command = subcommands.add_parser(name, help=lock_help[name])
        command.add_argument("id")
        command.set_defaults(run=run_set_lock, is_locked=is_locked)

    list_command = subcommands.add_parser("list", help="the entries you may see")
    list_command.add_argument("--path", help="only entries about this file or folder")
    list_command.add_argument(
        "--brief",
        action="store_true",
        help="just id and title, one per line; no body, stage or lock status",
    )
    list_command.set_defaults(run=run_list)
    subcommands.add_parser("context", help="what an agent is told").set_defaults(run=run_context)

    search_command = subcommands.add_parser(
        "search", help="the decisions closest in meaning to a question, plus exact keyword matches"
    )
    search_command.add_argument("query")
    search_command.set_defaults(run=run_search)

    graph_command = subcommands.add_parser(
        "graph", help="write one HTML file: a map of the concepts your decisions are about"
    )
    graph_command.add_argument("--out", default="decreta-graph.html", help="where to write it")
    graph_command.set_defaults(run=run_graph)

    subcommands.add_parser(
        "topics", help="have Claude Code file entries into topics, the features they are about"
    ).set_defaults(run=run_topics)

    setup = subcommands.add_parser("setup", help="connect this repo and install the hooks")
    setup.add_argument("--project", help="the project's name (default: this folder's name)")
    setup.add_argument("--decisions", help="the decisions folder (default: .decreta)")
    setup.add_argument("--decisions-remote", help=argparse.SUPPRESS)
    setup.add_argument(
        "--cloud",
        help="share live through this Decreta Cloud server, moving the decisions made so far",
    )
    setup.add_argument("--command", default=decreta_command(), help="how hooks run Decreta")
    setup.add_argument(
        "--tools",
        nargs="*",
        choices=TOOLS,
        default=list(TOOLS),
        help="which tools get hooks (all three by default)",
    )
    setup.set_defaults(run=run_setup)

    login = subcommands.add_parser("login", help="sign in to a Decreta Cloud server")
    login.add_argument(
        "server", nargs="?", default=CLOUD_SERVER, help=f"its address (default: {CLOUD_SERVER})"
    )
    login.add_argument(
        "--paste-token",
        action="store_true",
        help="ask for a personal token instead of opening a browser, for a device without one",
    )
    login.add_argument("--token", help="the personal token itself, for scripts")
    login.set_defaults(run=run_login)

    admin.add_commands(subcommands, on_cloud_server)

    share = subcommands.add_parser("share", help="push the decisions about pushed code")
    share.add_argument("--from-pre-push", metavar="REMOTE", help=argparse.SUPPRESS)
    share.set_defaults(run=run_share)
    subcommands.add_parser("sync", help="pull everyone's decisions").set_defaults(run=run_sync)
    subcommands.add_parser(
        "team", help="share the decisions in .decreta through this repo, instead of only here"
    ).set_defaults(run=run_team)

    subcommands.add_parser(
        "index", help="have Claude Code map the codebase into linked architecture notes"
    ).set_defaults(run=run_index)

    hook = subcommands.add_parser("hook", help="called by Claude Code, Cursor and Codex")
    hook.add_argument("tool", choices=("claude", "cursor", "codex"))
    hook.add_argument("event", choices=("session-start", "before-tool", "after-tool"))
    hook.set_defaults(run=run_hook_command)
    return commands


def run_record(options: argparse.Namespace) -> None:
    project = this_project()
    entry = new_entry(
        "decision",
        options.title,
        options.body,
        options.visibility,
        current_reader(project).email,
        teams=tuple(options.team) or only_team_of_reader(project, options.visibility),
        sources=tuple(options.source),
        paths=tuple(path_in_repo(project, Path.cwd() / path) for path in options.path),
        tags=tuple(options.tag),
        repo=project.repo,
        branch=branch_to_record_on(project),
        base_commit=git.base_commit(project.code_root, project.main_branch),
    )
    if options.replaces:
        entry = as_replacement_for(unlocked(existing_entry(project, options.replaces)), entry)
    if options.related:
        entry = with_related_added(entry, related_ids_for(project, entry, options.related))
    save(project, with_agent_session(entry))
    print(entry.id)
    print_decisions_near(project, entry)


def run_update(options: argparse.Namespace) -> None:
    project = this_project()
    if options.topic is not None or options.no_topic:
        move_to_topic(project, existing_entry(project, options.id), options.topic)
        if not any([options.title, options.body, options.why]) and not any(
            [options.tag, options.related, options.source]
        ):
            print(options.id)
            return
    entry = unlocked(existing_entry(project, options.id))
    changed = as_changed(
        entry, options.title or entry.title, options.body or entry.body, options.why
    )
    if options.tag:
        changed = with_tags_added(changed, tuple(options.tag))
    if options.related:
        changed = with_related_added(changed, related_ids_for(project, changed, options.related))
    if options.source:
        changed = with_sources_added(changed, tuple(options.source))
    save(project, with_agent_session(with_contributor(changed, current_reader(project).email)))
    print(entry.id)
    print_decisions_near(project, changed)


def move_to_topic(project: Project, decision: Entry, named: str | None) -> None:
    """A decree can be moved too: its topic holds the link, so the decree itself is unchanged."""
    if decision.type == "topic":
        raise CommandError("A topic cannot be put in a topic")
    if decision.visibility == "private":
        raise CommandError("A private decision cannot be in a topic, as others see the topic")
    name = None if named is None else named.strip()
    if name == "":
        raise CommandError("Name the topic, or use --no-topic to take it out of its topic")
    known = [one for one in entries_for(project, stages_in(project)) if one.type == "topic"]
    by_name = [one for one in known if name and name.casefold() in (one.id, one.title.casefold())]
    to = by_name[0] if by_name else None
    if project.cloud_server:
        chosen = {"topic": to.id} if to else {"new_topic": name} if name else {}
        try:
            cloud.move_to_topic(project, decision.id, chosen)
        except cloud.CloudError as problem:
            raise CommandError(f"Not moved: {problem}") from problem
        return
    person = current_reader(project).email
    if name and to is None:
        # On no branch, or it would go with the branch and leave the decision in no topic.
        to = topics.new_topic(project, name, person, branch=None)
    if to and not is_seen_by_every_reader_of(to, decision):
        raise CommandError("Not everyone who sees that topic may see this decision")
    changed = topics.topics_changed_by_moving(decision.id, known, to, person)
    for topic in changed:
        unlocked(topic)
    for topic in changed:
        save(project, topic)


def print_decisions_near(project: Project, entry: Entry) -> None:
    near = decisions_near(project, entry)
    if near:
        print(near)


def run_show(options: argparse.Namespace) -> None:
    project = this_project()
    entry = existing_entry(project, options.id)
    print(summary_of(entry, stages_in(project)(entry)))


def run_history(options: argparse.Namespace) -> None:
    project = this_project()
    entry = existing_entry(project, options.id)
    print(history.text_for(project, current_reader(project), entry))


def run_set_lock(options: argparse.Namespace) -> None:
    project = this_project()
    entry = replace(existing_entry(project, options.id), is_locked=options.is_locked)
    if project.cloud_server and not options.is_locked:
        # The organisation's rules decide who may unlock, so the server is asked first
        # rather than unlocking here and finding out later.
        try:
            cloud.send_entry(project, entry)
        except cloud.CloudError as problem:
            raise CommandError(f"Not unlocked: {problem}") from problem
        save_entry(project.folder_for(entry), entry)
        return
    save(project, entry)


def run_list(options: argparse.Namespace) -> None:
    project = this_project()
    stage_for = stages_in(project)
    entries = entries_for(project, stage_for)
    if options.path:
        relative = path_in_repo(project, Path.cwd() / options.path)
        entries = [entry for entry in entries if is_about(entry, relative)]
    for entry in entries:
        if options.brief:
            print(f"{entry.id}: {entry.title}")
        else:
            print(summary_of(entry, stage_for(entry)))


def run_context(options: argparse.Namespace) -> None:
    print(context_for_session_start(this_project(), command="decreta"))


def run_search(options: argparse.Namespace) -> None:
    """Every machine holds the decisions its person may see, a cloud project's too, so
    nothing is asked of a server."""
    project = this_project()
    stage_for = stages_in(project)
    visible = entries_for(project, stage_for)
    for entry in search.search(visible, options.query, vectors_of(project, visible)):
        print(summary_of(entry, stage_for(entry)))


def run_graph(options: argparse.Namespace) -> None:
    project = this_project()
    reader = current_reader(project)
    visible = entries_for(project, stages_in(project))
    out = Path(options.out)
    graph.write_graph(project, reader, visible, out)
    print(f"Wrote {out} -- open it in a browser")


def run_setup(options: argparse.Namespace) -> None:
    code_root = Path(git.repo_root(Path.cwd()) or Path.cwd())
    project = options.project or code_root.name
    # A separate decisions repo is only for projects set up that way before.
    default = f"../{project}-decisions" if options.decisions_remote else ".decreta"
    decisions = options.decisions or default
    raise_if_bad_project_name(project)
    if options.cloud:
        raise_if_not_https(options.cloud)
    if not is_moved_to_cloud(code_root, options):
        print("Nothing moved; this project stays on the free version")
        return
    added = set_up(code_root, project, decisions, options.command, options.tools, options.cloud)
    for path in added:
        print(f"Hooks added to {path.relative_to(code_root)}")
    connected = this_project()
    if connected.cloud_server:
        print(f"Decisions are shared live through {connected.cloud_server}")
        print(cloud.catch_up(connected))
    else:
        print(prepare_decisions_folder(connected, options.decisions_remote))
    for note in add_git_hooks(connected, options.command):
        print(note)
    offer_search_by_meaning()
    print(READY)


def is_moved_to_cloud(code_root: Path, options: argparse.Namespace) -> bool:
    """False only when the person was asked and wants to stay on the free version."""
    # Imported here, as every hook starts through this file and needs none of it.
    from decreta import bringing_in

    try:
        existing = find_project(code_root)
    except NotAnDecretaProjectError:
        return True
    if existing.code_root != code_root:
        return True
    server = options.cloud or existing.cloud_server
    if server is None:
        return True
    if options.cloud and existing.cloud_server not in (None, options.cloud.rstrip("/")):
        raise CommandError(f"This project is already on {existing.cloud_server}")
    if options.cloud and options.project not in (None, existing.name):
        raise CommandError(
            f"This project is called {existing.name} already; leave out --project to keep its name"
        )
    try:
        is_moved = bringing_in.bring_in(code_root, server, bool(options.cloud), options.decisions)
    except cloud.CloudError as problem:
        raise CommandError(
            f"{problem}\nThe move is not finished, and nothing is lost. Once that is solved, "
            "run this again"
        ) from problem
    return is_moved or existing.cloud_server is not None


# The last line of setup. Agents are asked to pass it on, never to star for the person.
READY = "Decreta is ready. If it's useful, star it: github.com/decreta-ai/decreta"

SEARCH_MODEL = "decreta[embeddings]"


def offer_search_by_meaning() -> None:
    """An agent running setup cannot answer a question, so it is told the command instead,
    to pass on to its person."""
    if importlib.util.find_spec("fastembed") is not None:
        return
    if not sys.stdin.isatty():
        print(f'Search by meaning is off. To add it (about 65 MB): pip install "{SEARCH_MODEL}"')
        return
    answer = input("Add search by meaning? It downloads about 65 MB. [Y/n] ").strip().lower()
    if answer not in ("", "y", "yes"):
        print(f'Skipped. Add it later with: pip install "{SEARCH_MODEL}"')
        return
    installed = subprocess.run([sys.executable, "-m", "pip", "install", SEARCH_MODEL], check=False)
    if installed.returncode != 0:
        print(f'Could not install it. Try: pip install "{SEARCH_MODEL}"')


def run_login(options: argparse.Namespace) -> None:
    # Imported here, as every hook starts through this file and needs none of it.
    from decreta import browser_login

    raise_if_not_https(options.server)
    try:
        token = options.token or (
            token_typed_in()
            if options.paste_token
            else browser_login.token_from_browser(options.server)
        )
        me = cloud.request_with_token(options.server, token, "GET", "/v1/me")
    except cloud.CloudError as problem:
        raise CommandError(f"Could not sign in: {problem}") from problem
    cloud.save_token(options.server, token)
    print(f"Signed in to {options.server} as {me['email']}")
    if git.user_email(Path.cwd()) not in (None, me["email"]):
        print(f"Your Git email is not {me['email']}; set it, or DECRETA_USER, to match")


def token_typed_in() -> str:
    if sys.stdin.isatty():
        return getpass.getpass("Your personal token: ").strip()
    return sys.stdin.readline().strip()


def raise_if_not_https(server: str) -> None:
    """The token travels with every request, so it must never cross the network unencrypted;
    plain http is only for a server on this machine."""
    address = urllib.parse.urlsplit(server)
    is_local_test_server = address.scheme == "http" and address.hostname in LOCAL_TEST_HOSTS
    if not address.hostname or (address.scheme != "https" and not is_local_test_server):
        raise CommandError(
            f"{server} must start with https:// (plain http is only for 127.0.0.1, localhost "
            "or [::1])"
        )


def on_cloud_server(run: admin.Run) -> Callable[[argparse.Namespace], None]:
    """Runs one of admin.py's commands on the server asked for, or this project's."""

    def run_there(options: argparse.Namespace) -> None:
        server = getattr(options, "server", None) or this_project().cloud_server
        if server is None:
            raise CommandError("This project is not on Decreta Cloud; see decreta setup --cloud")
        raise_if_not_https(server)
        try:
            run(server, options)
        except cloud.CloudError as problem:
            raise CommandError(str(problem)) from problem

    return run_there


def run_share(options: argparse.Namespace) -> None:
    remote = options.from_pre_push
    pushed = sharing.branches_in_pre_push(remote, sys.stdin) if remote else set()
    print(sharing.share(this_project(), pushed))


def run_sync(options: argparse.Namespace) -> None:
    print(sharing.sync(this_project()))


def run_team(options: argparse.Namespace) -> None:
    try:
        print(share_through_code_repo(this_project()))
    except ValueError as problem:
        raise CommandError(str(problem)) from problem


def run_topics(options: argparse.Namespace) -> None:
    project = this_project()
    author = current_reader(project).email
    print(topics.file_into_topics(project, author, branch_to_record_on(project)))


def run_index(options: argparse.Namespace) -> None:
    print(indexing.write_component_notes(this_project(), decreta_command()))
    try:
        run_topics(options)
    except CommandError as problem:
        print(f"Topics skipped: {problem}")


def run_hook_command(options: argparse.Namespace) -> None:
    run_hook(options.tool, options.event)


def this_project() -> Project:
    try:
        return find_project(Path.cwd())
    except (NotAnDecretaProjectError, ValueError, KeyError) as problem:
        raise CommandError(str(problem)) from problem


def existing_entry(project: Project, entry_id: str) -> Entry:
    entry = entry_visible_to(project, current_reader(project), entry_id)
    if entry is None:
        raise CommandError(f"No entry {entry_id!r} that you can see")
    return entry


def related_ids_for(project: Project, entry: Entry, entry_ids: list[str]) -> tuple[str, ...]:
    """Refuses an id the person cannot see, so a typo fails loudly, and one that some of
    this entry's readers may not see, since an id is built from its entry's title."""
    related = [existing_entry(project, entry_id) for entry_id in entry_ids]
    for other in related:
        if not is_seen_by_every_reader_of(entry, other):
            raise CommandError(
                f"{other.id} is {other.visibility}, so a {entry.visibility} entry cannot name it"
            )
    return tuple(other.id for other in related)


def with_agent_session(entry: Entry) -> Entry:
    """Claude Code gives each command it runs its session's id; keeping it with the entry
    lets a teammate see which session made or changed a decision."""
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    return with_contributor(entry, f"claude-session:{session}") if session else entry


def unlocked(entry: Entry) -> Entry:
    if entry.is_locked:
        raise CommandError(f"{entry.id} is a decree, locked; a person must unlock it first")
    return entry


def branch_to_record_on(project: Project) -> str | None:
    """Outside Git a decision is current at once. Inside Git it needs a branch to follow,
    and a detached HEAD has none."""
    if git.repo_root(project.code_root) is None:
        return None
    branch = git.current_branch(project.code_root)
    if branch is None:
        raise CommandError("Check out a branch first, so the decision can follow its code")
    return branch


def only_team_of_reader(project: Project, visibility: str) -> tuple[str, ...]:
    if visibility != "team":
        return ()
    teams = current_reader(project).teams
    if len(teams) != 1:
        raise CommandError("Say which team with --team, or use --visibility company")
    return teams


def save(project: Project, entry: Entry) -> None:
    try:
        save_entry(project.folder_for(entry), entry)
    except ValueError as problem:
        raise CommandError(str(problem)) from problem
    if project.cloud_server and entry.visibility != "private":
        not_sent = cloud.push(project, entry)
        if not_sent:
            print(f"decreta: saved here, not shared yet ({not_sent})", file=sys.stderr)
