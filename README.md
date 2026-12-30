# Decreta

The decision registry for you, your team and AI agents. A person decides once; every
agent remembers. Website and docs: [decreta.ai](https://decreta.ai).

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
- **Safeguards.** Agents cannot edit decision files directly. Ask your agent to lock a
  decision and it becomes a decree no agent can change; only a person can unlock it.
- **Day one is not empty.** `decreta index` has Claude Code read your codebase and map it
  into linked architecture notes, one per component,
  then files every decision into a topic: the feature or area it is about.
- **See the decisions, not just the list.** `decreta graph` draws a map of concepts, the
  topics your decisions are about, in one self-contained page. Click a concept to read its
  decisions; a line between two concepts means their decisions replace, name or relate to
  each other, or touch the same files. No server, open it in any browser.

It works with Claude Code, Cursor and Codex (also when run through T3 Code), needs a Python
of 3.10 or later on PATH, and stores everything as plain markdown in your project's
`.decreta` folder.

## Getting started

Install the command:

```sh
pip install decreta
```

In your project, connect it and install the hooks:

```sh
decreta setup
```

This writes `.decreta/config.json` and adds hooks for Claude Code, Cursor and Codex.
Decisions are kept in `.decreta/`, one markdown file each. Setup adds `/.decreta/` to your
`.gitignore`, so by default they stay on this machine only, like Claude's own memories, and
are lost with the machine until you share them.

Run in a terminal, setup also offers the small embedding model (about 65 MB, CPU only) so
`decreta search` and `decreta record` find decisions alike in meaning, not only in words.
To add it later, or when an agent ran setup for you:

```sh
pip install "decreta[embeddings]"
```

### Working as a team

```sh
decreta team
```

This stops Git ignoring `.decreta/`. Commit it (the config and the decisions) and push, and
your teammates get the decisions when they pull, like any other file. Each teammate runs
`decreta setup` after cloning to install the hooks. Commit the tool settings too, so
everyone gets the same setup.

Set Decreta up inside each repo you want to share. If you run `decreta setup` in a folder
that is not a Git repo, such as a folder holding several repos, it still works, but only on
your machine: nothing is committed, and it cannot switch to a team directly. To share
later, set up each repo and ask your agent to move each decision into the right one.

To give only some tools hooks, name them: `decreta setup --tools claude cursor`.

T3 Code runs Claude Code and Codex with the project's own settings, so the hooks `decreta
setup` writes fire there as they do in the terminal.

## Commands

| Command | What it does |
| --- | --- |
| `decreta record` | Record a decision; `--tag X` for a label, `--related ID` to link another entry, `--replaces ID` when it takes over from one |
| `decreta update ID` | Change a decision in place, with `--why` if the reason matters; `--tag X` and `--related ID` add more |
| `decreta update ID --topic NAME` | Move a decision to another topic, or a new one; `--no-topic` takes it out |
| `decreta list`, `show ID` | The entries you may see; `--path X` for only those about a file or folder, `--brief` for just id and title (no stage or lock status; `show ID` for that) |
| `decreta history ID` | How an entry changed, and what it replaced; fetched on demand, never shown automatically |
| `decreta context` | What an agent is told at the start of a session |
| `decreta search QUERY` | The decisions closest in meaning to a question, plus exact keyword matches |
| `decreta topics` | File new decisions into topics with one cheap call to your Claude Code, or Codex if you have no Claude Code; nothing new, no call |
| `decreta graph` | Write one HTML file: a map of the concepts your decisions are about, to open in a browser |
| `decreta lock ID`, `unlock ID` | Lock a decision so no agent can change it; agents lock when asked, only people unlock |
| `decreta team` | Share `.decreta/` through the repo instead of keeping it on this machine |
| `decreta index` | Map the codebase into linked architecture notes with Claude Code, then file topics |

## Limits, plainly

- Visibility is filtered on each machine, not enforced by a server. Once a team shares
  `.decreta/`, anyone with access to the code can read its team and company decisions.
  Private decisions (`--visibility private`) live in `~/.decreta/private` and never enter
  the repo.
- Teammates get a decision when they pull it, so usually once its code is merged.
- Squash and rebase merges leave no trace Decreta can read, so their decisions stay
  proposed. Prefer merge commits.
- Cursor cannot refuse an edit before it happens, and a determined agent could still write
  a file through the shell. Git history is the backstop.
- `decreta search` ranks by meaning with a small local embedding model, then adds exact
  keyword matches; the agent running it judges which really answer. Without the
  `embeddings` extra it matches keywords only. `decreta record` and `update` print the three
  closest decisions, so a duplicate or a clash with a teammate shows up at once. The
  vectors are cached under `~/.decreta/vectors`; the hooks never load the model.

## Decreta Cloud

[Decreta Cloud](https://decreta.ai/cloud) is the hosted, paid service for teams. It shares
decisions live in seconds instead of on pull, and enforces visibility on the server. It also
adds a web app where everyone, including people who don't write code, reads decisions on a
live map, searches them, comments and asks a teammate for a review; an audit history of who
changed, locked or unlocked each decision; and a choice of which members may unlock.
Point a repo at it:

```sh
decreta login   # opens your browser: sign in, or start your team, and press Connect
decreta setup --cloud https://app.decreta.ai --project shop
```

Already using the free version? Leave out `--project`: the same command moves the project's
decisions to Cloud, with their dates, authors, links and locks. You move your own, and an admin
can move the whole team's. Private ones stay on your machine, and copies of the files that moved
are kept in `~/.decreta/moved`. If it stops half way, nothing is lost: run it again.

An agent can run both for you; the only step left to a person is that click. On a device with
no browser, `decreta login --paste-token` asks for a token made under "Connect a device" in the
web app.

An admin, or their agent, runs the organisation with these. The first change opens the browser,
where the admin presses Allow; after that they work for an hour. Reading asks nobody.

| Command | What it does |
| --- | --- |
| `decreta members` | Everyone in the organisation, with their role and teams |
| `decreta members add EMAIL` | Add someone, as a paid seat; `--role admin`, `editor` or `viewer`, and `--team X` |
| `decreta members change EMAIL` | `--role X`, `--team X` or `--no-teams`, `--can-unlock yes` |
| `decreta members remove EMAIL`, `sign-out EMAIL` | Remove someone and their seat, or sign them out everywhere |
| `decreta teams`, `teams add X`, `rename X Y`, `remove X` | The organisation's teams |
| `decreta organisation`, `organisation rename X` | Its name, and the rules on who may unlock decisions, which only the web app changes |
| `decreta billing`, `billing subscribe yearly` | The plan, or the page to pay on; a person enters the card |

Each decision is sent the moment it is recorded (and kept to send later if the server is
down); hooks pull teammates' decisions at session start and before an edit, so two people's
agents working at the same time hear about each other within seconds. A teammate's decision
on a branch not pushed yet shows as "in progress". The decisions live on the server and in
`~/.decreta/cloud`, so the project's `.decreta/` only holds `config.json`: commit it so
teammates connect to the same server. Private entries never leave the machine.
`decreta search` in a cloud project ranks the decisions already on the machine and asks the
server nothing.

## Licence

Apache 2.0. See `LICENSE` and `NOTICE`. The licence covers the code, not the Decreta name
or logo.
