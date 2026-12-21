# Decreta

Shared decisions for coding agents, with boundaries on who sees what.

## Why it exists

Every agent session starts from zero. A developer and their agent spend an hour deciding
why refunds must go through a queue; the code shows what they built, but nothing records
why. Weeks later another agent sees the queue, calls it needless complexity and removes
it, and the bug it prevented comes back. Meanwhile the team that owns the code finds out
last, and has to dig through someone else's transcript to understand the change.

Decreta keeps the reason with the code. Agents record decisions as they make them, and the
next agent, or person, to touch that code is told them first.

## What it does

- **Agents record decisions as they make them**, with `decreta record`, and change them
  with `decreta update`. Each decision has its date, author, everyone who gave input,
  the files it is about and its history. Decreta groups decisions into topics itself.
- **Every session starts with the decisions that matter**, and an agent about to edit a
  file is told the decisions about that file first.
- **Decisions follow the code.** A decision on your branch is yours until you push, then
  proposed, then current once merged. Abandoned branches take their decisions with them.
- **Boundaries.** Entries are private, team or company. Private ones never leave your
  machine.
- **Safeguards.** Agents cannot edit decision files directly, and a person can lock a
  decision, making it a decree that no agent can change.
- **Day one is not empty.** `decreta index` has Claude Code read your codebase and map it
  into linked architecture notes, one per component,
  then files every decision into a topic: the feature or area it is about.
- **See the decisions, not just the list.** `decreta graph` draws a map of concepts, the
  topics your decisions are about, in one self-contained page. Click a concept to read its
  decisions; a line between two concepts means their decisions replace, name or relate to
  each other, or touch the same files. No server, open it in any browser.

It works with Claude Code, Cursor and Codex (also when run through T3 Code), needs a Python
of 3.10 or later on PATH, and stores everything as plain markdown in a Git repo of your own.

## Getting started

Install the command (Decreta is not on PyPI yet):

```sh
pip install git+https://github.com/decreta-ai/decreta
```

Optionally, add the small embedding model (30 MB, CPU only) so `decreta search` and
`decreta record` find decisions alike in meaning, not only in words:

```sh
pip install "decreta[embeddings] @ git+https://github.com/decreta-ai/decreta"
```

In your code repo, connect it to a project and install the hooks:

```sh
decreta setup --decisions-remote git@github.com:your-team/shop-decisions.git
```

This writes `.decreta/config.json`, clones or creates the decisions repo next to your code,
and adds hooks for Claude Code, Cursor and Codex, plus Git hooks that share decisions when
you push and fetch them when you pull. Commit `.decreta/config.json` and the tool settings so
your team gets the same setup.

A team using Claude Code can use the plugin for its Claude Code hooks instead:

```sh
claude plugin install decreta --marketplace decreta-ai/decreta
decreta setup --tools codex cursor
```

Pick one for the whole team: either the plugin, or `.claude/settings.json` committed with
Decreta's hooks, since a teammate with both gets every hook twice. Plugin teams commit only
`.codex` and `.cursor`, or run `decreta setup --tools` with no names to install no tool hooks.
Upgrade the pip command and the plugin together, so hooks and agents run the same version.

T3 Code runs Claude Code and Codex with the project's own settings, so the hooks `decreta
setup` writes fire there as they do in the terminal. If you gave T3 Code its own Claude home
folder, it skips your user settings and with them the plugin: use the hooks `decreta setup`
writes rather than the plugin.

## Commands

| Command | What it does |
| --- | --- |
| `decreta record` | Record a decision; `--tag X` for a label, `--related ID` to link another entry, `--replaces ID` when it takes over from one |
| `decreta update ID` | Change a decision in place, with `--why` if the reason matters; `--tag X` and `--related ID` add more |
| `decreta list`, `show ID` | The entries you may see; `--path X` for only those about a file or folder, `--brief` for just id and title (no stage or lock status; `show ID` for that) |
| `decreta history ID` | How an entry changed, and what it replaced; fetched on demand, never shown automatically |
| `decreta context` | What an agent is told at the start of a session |
| `decreta search QUERY` | The decisions closest in meaning to a question, plus exact keyword matches |
| `decreta topics` | File new decisions into topics with one cheap Claude Code call; nothing new, no call |
| `decreta graph` | Write one HTML file: a map of the concepts your decisions are about, to open in a browser |
| `decreta lock ID`, `unlock ID` | Stop agents changing a decision; only people can do this |
| `decreta share`, `sync` | Push or pull decisions by hand; the Git hooks do this for you |
| `decreta index` | Map the codebase into linked architecture notes with Claude Code, then file topics |

## Limits, plainly

- Visibility is filtered on each machine, not enforced by a server. Anyone with the
  decisions repo can read its files. Use separate repos for things that must stay apart.
- Squash and rebase merges leave no trace Decreta can read, so their decisions stay
  proposed. Prefer merge commits.
- Cursor cannot refuse an edit before it happens, and a determined agent could still write
  a file through the shell. The decisions repo's Git history is the backstop.
- `decreta search` ranks by meaning with a small local embedding model, then adds exact
  keyword matches; the agent running it judges which really answer. Without the
  `embeddings` extra it matches keywords only. `decreta record` and `update` print the three
  closest decisions, so a duplicate or a clash with a teammate shows up at once. The
  vectors are cached under `~/.decreta/vectors`; the hooks never load the model.

## Decreta Cloud

[Decreta Cloud](https://decreta.ai) is the hosted, paid service. It shares decisions live
instead of on push, and enforces visibility on the server. Point a repo at it instead of a
decisions repo:

```sh
decreta login https://app.decreta.ai   # paste the token from "Connect a machine" in the web app
decreta setup --cloud https://app.decreta.ai --project shop
```

Each decision is sent the moment it is recorded (and kept to send later if the server is
down); hooks pull teammates' decisions at session start and before an edit, so two people's
agents working at the same time hear about each other within seconds. A teammate's decision
on a branch not pushed yet shows as "in progress". Private entries never leave the machine.
`decreta search` in a cloud project ranks the decisions already on the machine and asks the
server nothing.

## Licence

MIT
