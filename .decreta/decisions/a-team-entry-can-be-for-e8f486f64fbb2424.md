---
id: a-team-entry-can-be-for-e8f486f64fbb2424
type: decision
title: A team entry can be for several teams
visibility: company
author: unknown
decided_at: 2026-12-28T13:46:25+00:00
updated_at: 2026-12-28T13:46:25+00:00
team:
contributors:
  - claude-session:64eb6fe6-e751-4059-877e-95f405e992e0
sources:
paths:
  - decreta/entry_file.py
  - decreta/visibility.py
tags:
  - visibility
related:
repo: decreta
branch: one-column-map
base_commit: 2240a97a5f96a6d10c2658ba31a1384ae3cb87a5
replaces:
why_changed:
is_locked: no
---
Entry.teams lists them and anyone in one of them sees the entry (decreta record --team, repeated). In the file, team holds the first and other_teams the rest as a JSON list on one line: an older Decreta refuses a list under a name it does not know, but passes over a single line, so to it the entry is for the first team only and never for more people. An entry may name another team entry only when that one is for all of its own teams.