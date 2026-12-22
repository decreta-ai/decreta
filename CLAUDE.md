# Working on Decreta

Decreta gives a team's coding agents shared decisions, with boundaries on who sees what.
This repo is the open source `decreta` command and its Claude Code, Cursor and Codex hooks.

## Code style

Short, clear code that the founder can come back to months later and follow at once.
The fewest lines that stay obvious; no speculative options, layers or helpers "for later".
The code should read like plain sentences. Concretely:

- Name functions after what they do, as a verb phrase: `entries_visible_to(reader)`,
  `mark_as_superseded(old, by=new)`, `context_for_session_start(entries)`.
- Keep functions short. A function that needs a comment to explain its steps is
  usually two functions.
- Name booleans as questions: `is_current`, `can_see`, `has_paths`.
- Prefer plain data (dataclasses, lists, dicts) over class hierarchies.
- No clever one-liners, no abbreviations in names, no dead code, no commented-out code.
- Comments explain *why*, never *what*. Most functions need none.
- A dependency in the `decreta` package is the exception, made for a real feature, not the
  default to reach for; hooks still need to stay fast enough for a session-start/before-edit
  budget. `pytest`, `ruff` and `mypy` are development tools only.
- `TESTING.md` says how a change is checked. A change is not done until it passes.
- Any `claude -p` subprocess Decreta's own code spawns (indexing, search, topics) must minimise
  token cost on every axis but the model: no tool it does not need (an unused tool's
  definition still costs context), a cheap pre-filter before sending Claude anything where
  the candidate set could be large, and terse output (ids, not prose) back. The model
  itself is the one exception, by the founder's choice: use the account's normal default,
  not a cheaper tier, since the quality of the judging matters more than shaving that cost.

## Workflow

Work on a branch. When every check in `TESTING.md` passes, the independent review is
clean and GitHub's checks are green, merge into `main` with `git merge --no-ff` and push.
No need to ask. (`--no-ff` leaves a merge commit naming the branch, which is how Decreta
knows a deleted branch's decisions were merged.)

Decreta runs on this repo. Its decisions are in `.decreta/decisions` and arrive at the start
of every session. Record new ones with `python3 bin/decreta record`, change them with
`python3 bin/decreta update`; never edit those files directly.

## Commands

- Run the tests: `python3 -m pytest`
- Check style and types: `ruff check . && mypy --strict decreta tests`
- Try the CLI from the repo: `python3 -m decreta --help`

## Releasing

Bump `version` in `pyproject.toml` on main, by 1 in the last number only (0.1.2 to 0.1.3) unless the founder asks for another. Once the checks pass, the publish workflow uploads that version to PyPI, tags it `vX.Y.Z` and creates the GitHub release. No manual release is needed; an unchanged version publishes nothing.
