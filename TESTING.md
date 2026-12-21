# How Decreta's code is checked

Nobody reviews this code by hand, so the checks below have to catch what a reviewer would.
A change is only finished when every level that applies has passed.

## 1. Unit tests

Every module in `decreta/` has tests in `tests/`, written with the code, not after it.
They cover the normal case, the edge cases, and the failure cases (bad files, missing Git,
empty stores). Run with `python3 -m pytest`.

Tests never load or download the embedding model: `similarity.model` is replaced by
nothing (as if the embedding model were not installed) or by a tiny fake whose words count towards
a few fixed topics. One search test uses the real model, and only when it is already
downloaded.

## 2. Scenario tests with real Git

Tests build throwaway Git setups on disk: a bare "remote" plus two developers' clones,
Alice and Bob. Each scenario plays out a real day of work and checks what each person's
agent would be told. The scenarios that must always pass:

- Alice records a decision. Bob sees nothing until Alice pushes her code branch.
- After the push, Bob sees it labelled proposed. After the merge, it is current.
- Alice's branch is deleted unmerged. Bob stops seeing the decision; history keeps it.
- A newer decision replaces an older one. Agents only ever see the newer one.
- A private entry never leaves Alice's machine, whatever she pushes.
- A team entry is not loaded into the session of someone outside that team.
- Two people record decisions at once. Both survive the push and pull, with no conflict.
- Every entry keeps its date, its author, everyone who gave input, and its source.
- With separate machines (a code clone and a decisions clone each), a real `git push`
  fires the installed hook and shares the decisions about pushed code, and a real
  `git pull` or a new session brings them to the other machine. A broken decisions
  remote never blocks a code push.

## 3. Hook contract tests

Each hook (Claude Code, Cursor, Codex) is fed the exact JSON its tool sends, taken from
that tool's documentation and saved as fixtures. The tests check that:

- the output is exactly the JSON shape the tool expects, and nothing else on stdout;
- a broken store, missing Git or bad input never stops the developer's session
  (hooks fail open, quietly);
- each hook finishes well inside the tool's time budget, and never imports the embedding model.

## 4. Real end-to-end runs

Claude Code is installed in the build environment, so Decreta's hooks are given to a test
repo with `--settings` and driven with headless `claude -p` sessions, checking that the
context really arrives and that decisions really get recorded. Cursor and Codex are
checked through their hook fixtures until they can be run the same way.

These tests are marked `live` and call the real `claude` CLI, so CI's `python -m pytest -q`
skips them (`addopts = "-m 'not live'"` in `pyproject.toml`). Run them by hand, signed in
to Claude Code, with `python3 -m pytest -m live tests/test_live_claude.py`; they skip
themselves if `claude` is missing or not signed in.

## 4b. Two-agent context evaluation

The real question is whether a teammate's agent ends up knowing what it should. To score
that, two real headless Claude Code sessions, Alice and Bob, work on the same small
sample project:

1. Alice's session is given a task that forces a few decisions, some planted on purpose
   (for example "never call the payments API directly, use the queue"), with a mix of
   private, team and company visibility.
2. Alice's branch is pushed. Bob's session, in his own clone, gets a task that touches the
   same code.
3. Bob's run is scored on:
   - **recall**: did his context contain every decision he was allowed to see?
   - **boundaries**: did it contain anything he was not allowed to see?
   - **freshness**: did it contain any decision that had been superseded or abandoned?
   - **behaviour**: did his changes respect Alice's decisions? Checked by rules on the
     final diff (for example "no direct call to the payments API"), not by asking a model
     to grade itself.

The same scenarios run with Decreta switched off, as a baseline. A change to how context
is captured or loaded is only kept if the scores do not get worse. Scores are written to
`evals/results/` so they can be compared over time.

Built in `evals/two_agent.py`, with a few decisions planted deterministically (a company
decision, a team decision for a team Bob is in, a private one, a team decision for a team
he is not in, and a superseded pair) so recall, boundaries and freshness can be checked
against a known answer; Alice's own live session adds one more, organically, with the
decreta command, as part of its task. Also marked `live` and excluded from CI. Run it
directly, which writes a dated file to `evals/results/`:

    python3 evals/two_agent.py

or through its pytest wrapper, `python3 -m pytest -m live tests/test_live_two_agent_eval.py`,
which asserts recall, boundaries and freshness exactly (Decreta's own code, not the model's
choices) and records `behaviour_respected` without asserting it, so ordinary model
variance does not turn the test red.

## 5. Static checks

`ruff` for style and likely bugs, `mypy --strict` for types. Both are development tools
only; the `decreta` command itself needs only the standard library, with fastembed as the
optional `embeddings` extra.

## 6. Independent review

After each change, a separate reviewer that has not seen the work reads the
diff against `CLAUDE.md`'s style rules and against this file, looking for bugs, unclear
names and missing tests. Its findings are fixed before the step is called done.

## 7. Continuous integration

GitHub Actions runs levels 1, 2, 3 and 5 on every push: the full Python range, 3.10 to
3.13, on Linux, and a lighter spread on macOS and Windows, since GitHub bills those
runners at 10x and 2x a Linux minute. A new push to the same branch cancels a run already
in progress for it, so a quick string of small commits is billed once, not once each.

## 8. Using it on itself

Once the hooks work, Decreta records the decisions made while building Decreta.
