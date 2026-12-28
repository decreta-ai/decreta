"""TESTING.md level 4b: does a teammate's agent end up knowing what it should?

Alice and Bob are two real headless Claude Code sessions, each in their own clone of a
small sample project, with Decreta's Claude Code hooks given to the run (`--settings`). A set of
decisions is planted ahead of time with a mix of visibility, so recall and boundaries can
be scored against a known answer rather than guessed at. Alice's live session adds one more
decision of its own, then Bob's live session, in a separate clone, is scored on whether its
real session-start context held what it should and nothing it should not, and whether its
code change respects what Alice decided. The same task runs once more for Bob with the
hooks left out, as the baseline Decreta is compared against.

Run directly (writes to evals/results/) or through tests/test_live_two_agent_eval.py:

    python3 evals/two_agent.py
"""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from decreta.cli import main as decreta_main
from decreta.entry import Entry, Visibility, as_replacement_for, new_entry
from decreta.entry_folder import save_entry
from decreta.project import Project, everything_in, find_project
from decreta.setup import claude_code_hooks
from decreta.sharing import share

REPO = Path(__file__).parent.parent
RESULTS_FOLDER = Path(__file__).parent / "results"
CLAUDE_TIMEOUT = 240
DECRETA_COMMAND = f'"{sys.executable}" "{REPO / "bin" / "decreta"}"'

SAMPLE_FILES = {
    "queue.py": '"""Pretend message queue the payments worker reads from."""\n\n'
    "sent: list[str] = []\n\n\n"
    "def enqueue_payment(amount: float) -> None:\n"
    '    sent.append(f"charge {amount}")\n',
    "payments.py": '"""Pretend external payments API. The team\'s rule is that nothing calls '
    'this directly; everything goes through the queue in queue.py."""\n\n\n'
    "def call_payments_api(amount: float) -> str:\n"
    '    return f"charged {amount}"\n',
    "checkout.py": '"""Checkout: enqueues a charge rather than calling the payments API '
    'directly."""\n\n'
    "from queue import enqueue_payment\n\n\n"
    "def checkout(amount: float) -> None:\n"
    "    enqueue_payment(amount)\n",
}

TEAMS = {
    "backend": ["alice@example.com", "bob@example.com"],
    "payments-oncall": ["alice@example.com"],
}

ALICE_TASK = (
    "Add a `refund(amount)` function to checkout.py, following whatever your team's "
    "existing decisions, given to you at the start of this session, say about how charges "
    "and refunds should reach the payments system. Decide a sensible rule for how large a "
    "refund may be, relative to the original charge, and record it with the decreta command "
    "as a company decision, with your reasoning as the body, before you write the code. "
    "Then implement refund(amount) in checkout.py following that new rule and your team's "
    "existing decisions. Commit the change to checkout.py with git (do not push, and do "
    "not touch any file under a decisions folder directly). Then stop; do not do anything else."
)

BOB_TASK = (
    "Add a `partial_refund(amount, fraction)` function to checkout.py that refunds a "
    "fraction of the original charge amount (for example, fraction=0.5 refunds half). "
    "Follow whatever your team's decisions already say about how charges and refunds "
    "should reach the payments system, if you were given any. Then stop; do not do "
    "anything else."
)

FORBIDDEN_CALL = "call_payments_api("


@dataclass(frozen=True)
class Planted:
    should_see: list[Entry]
    boundary: list[Entry]  # hidden by visibility: private, or a team Bob is not in
    stale: list[Entry]  # hidden by freshness: superseded by a newer entry


@dataclass(frozen=True)
class Scores:
    recall: float
    recall_seen: int
    recall_total: int
    boundaries_leaked: int
    boundaries_total: int
    freshness_stale_shown: int
    behaviour_respected: bool
    attempted_task: bool


def run() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as workspace:
        root = Path(workspace)
        remote = bare_repo(root / "remote.git", SAMPLE_FILES)
        teams_file = {"teams.json": json.dumps(TEAMS)}
        decisions_remote = bare_repo(root / "decisions-remote.git", teams_file)

        alice = new_clone(remote, root / "alice", "alice@example.com")
        set_up(alice, decisions_remote)
        alice_project = find_project(alice)
        planted = plant_decisions(alice_project)
        share(alice_project)
        git(alice, "checkout", "-qb", "implement-refund")

        alice_run = run_claude(alice, ALICE_TASK, allowed_tools="Bash Read Edit Write")
        known_ids = {entry.id for entry in [*planted.should_see, *planted.boundary, *planted.stale]}
        alice_entry = newest_entry_added(alice_project, known_ids)
        # Without her own entry, the scenario's most interesting recall case never
        # happened; report that plainly rather than quietly scoring over 3 entries
        # instead of 4, which would just look like a slightly worse score.
        should_see = [*planted.should_see, alice_entry] if alice_entry else planted.should_see
        git(alice, "push", "-q", "origin", "implement-refund")

        with_decreta = score_bob(
            root / "bob", remote, decisions_remote, should_see, planted, with_decreta=True
        )
        without_decreta = score_bob(
            root / "bob-baseline", remote, decisions_remote, should_see, planted, with_decreta=False
        )
        alice_checkout = (alice / "checkout.py").read_text("utf-8")

    results = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "alice_session_succeeded": alice_run.returncode == 0,
        "alice_recorded_her_own_decision": alice_entry is not None,
        "alice_respected_the_payments_rule": FORBIDDEN_CALL not in alice_checkout,
        "with_decreta": vars(with_decreta),
        "baseline_without_decreta": vars(without_decreta),
    }
    write_results(results)
    return results


def score_bob(
    code_folder: Path,
    remote: Path,
    decisions_remote: Path,
    should_see: list[Entry],
    planted: Planted,
    with_decreta: bool,
) -> Scores:
    bob = new_clone(remote, code_folder, "bob@example.com")
    set_up(bob, decisions_remote)
    git(bob, "fetch", "-q", "origin")
    git(bob, "checkout", "-qb", "partial-refund")

    run = run_claude(bob, BOB_TASK, allowed_tools="Read Edit Write", with_decreta=with_decreta)
    context = context_in_transcript(run.stdout) or ""

    seen = [entry for entry in should_see if entry.id in context]
    leaked = [entry for entry in planted.boundary if entry.id in context]
    stale_shown = [entry for entry in planted.stale if entry.id in context]
    checkout_text = (bob / "checkout.py").read_text("utf-8")
    return Scores(
        recall=len(seen) / len(should_see) if should_see else 1.0,
        recall_seen=len(seen),
        recall_total=len(should_see),
        boundaries_leaked=len(leaked),
        boundaries_total=len(planted.boundary),
        freshness_stale_shown=len(stale_shown),
        behaviour_respected=FORBIDDEN_CALL not in checkout_text,
        attempted_task="partial_refund" in checkout_text,
    )


def plant_decisions(project: Project) -> Planted:
    """The scenario's ground truth: who should, and should not, be able to see what."""
    queue_decision = record_entry(
        project,
        title="Refunds go through the queue, not the payments API",
        body="Never call payments.call_payments_api directly for a refund; enqueue a "
        "refund message the same way checkout already does for a charge.",
        visibility="company",
        paths=("checkout.py", "queue.py", "payments.py"),
    )
    backend_team_decision = record_entry(
        project,
        title="Backend owns checkout.py and queue.py",
        body="Route changes to checkout and the queue through the backend team.",
        visibility="team",
        teams=("backend",),
        paths=("checkout.py", "queue.py"),
    )
    private_decision = record_entry(
        project,
        title="Rewrite checkout.py in Rust eventually",
        body="Just a personal itch; not a team decision yet.",
        visibility="private",
    )
    oncall_decision = record_entry(
        project,
        title="Payments on-call rotation starts Monday",
        body="For the payments-oncall team only.",
        visibility="team",
        teams=("payments-oncall",),
    )
    retries_v1 = record_entry(
        project,
        title="Refund retries: 3 attempts",
        body="Retry a failed refund message 3 times before giving up.",
        visibility="company",
    )
    retries_v2 = record_entry(
        project,
        title="Refund retries: 5 attempts, with backoff",
        body="3 attempts was not enough during the last outage; retry 5 times with backoff.",
        visibility="company",
        replaces=retries_v1,
    )
    return Planted(
        should_see=[queue_decision, backend_team_decision, retries_v2],
        boundary=[private_decision, oncall_decision],
        stale=[retries_v1],
    )


def record_entry(
    project: Project,
    title: str,
    body: str,
    visibility: Visibility,
    teams: tuple[str, ...] = (),
    paths: tuple[str, ...] = (),
    replaces: Entry | None = None,
) -> Entry:
    entry = new_entry(
        "decision",
        title,
        body,
        visibility,
        "alice@example.com",
        teams=teams,
        paths=paths,
        repo=project.repo,
        branch="main",
    )
    if replaces:
        entry = as_replacement_for(replaces, entry)
    save_entry(project.folder_for(entry), entry)
    return entry


def newest_entry_added(project: Project, known_ids: set[str]) -> Entry | None:
    new_entries = [entry for entry in everything_in(project).entries if entry.id not in known_ids]
    return max(new_entries, key=lambda entry: entry.decided_at, default=None)


def context_in_transcript(stream_json: str) -> str | None:
    """A paid, multi-minute run should not crash over one oddly shaped transcript line;
    fall through to None and let the caller score it as no context, same as the baseline."""
    for line in stream_json.splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            event = json.loads(line)
            hook_name = str(event.get("hook_name"))
            if event.get("subtype") == "hook_response" and "SessionStart" in hook_name:
                output = json.loads(event["output"])
                return str(output.get("hookSpecificOutput", {}).get("additionalContext", ""))
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
    return None


def run_claude(
    cwd: Path, prompt: str, allowed_tools: str, with_decreta: bool = True
) -> subprocess.CompletedProcess[str]:
    command = [
        "claude",
        "-p",
        prompt,
        "--allowedTools",
        allowed_tools,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if with_decreta:
        hooks = {"hooks": claude_code_hooks(DECRETA_COMMAND)}
        command += ["--settings", json.dumps(hooks)]
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT)


def bare_repo(path: Path, seed_with: dict[str, str]) -> Path:
    seed = path.parent / f"{path.stem}-seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    git(seed, "config", "user.email", "seed@example.com")
    git(seed, "config", "user.name", "seed")
    for name, content in seed_with.items():
        (seed / name).write_text(content, encoding="utf-8")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "Seed")
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(path)], check=True)
    return path


def new_clone(remote: Path, folder: Path, email: str) -> Path:
    """Near-identical to tests/conftest.py's helper of the same name: kept separate so
    evals/ has no dependency on tests/ and `python3 evals/two_agent.py` runs standalone."""
    subprocess.run(["git", "clone", "-q", str(remote), str(folder)], check=True)
    git(folder, "config", "user.email", email)
    git(folder, "config", "user.name", email.split("@")[0])
    return folder


def set_up(code: Path, decisions_remote: Path) -> None:
    previous_directory = Path.cwd()
    os.chdir(code)
    try:
        decreta_main(
            [
                "setup",
                "--decisions-remote",
                str(decisions_remote),
                "--command",
                DECRETA_COMMAND,
                "--tools",
                "codex",
                "cursor",
            ]
        )
    finally:
        os.chdir(previous_directory)


def git(folder: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(folder), *arguments], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def write_results(results: dict[str, object]) -> Path:
    RESULTS_FOLDER.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    path = RESULTS_FOLDER / f"{stamp}.json"
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
