---
id: the-map-s-key-filters-and-3cf8b6dc860b4161
type: decision
title: The map's key filters, and every dropdown is one of ours
visibility: company
author: unknown
decided_at: 2026-12-28T13:46:25+00:00
updated_at: 2026-12-28T13:46:25+00:00
team:
contributors:
  - claude-session:64eb6fe6-e751-4059-877e-95f405e992e0
sources:
paths:
  - decreta/design/app/Menu.tsx
  - decreta/design/app/map/state.tsx
tags:
  - design
related:
repo: decreta
branch: one-column-map
base_commit: 2240a97a5f96a6d10c2658ba31a1384ae3cb87a5
replaces:
why_changed:
is_locked: no
---
Pressing a state in the map's key keeps only decisions in that state, using the same filter as the side column; pressing it again undoes it. Clear filters resets state and person but not the sorting, which is saved with the other preferences. Topics left out fade together with their lines, over a solid ground so no line shows through. Menu.tsx holds Select (one choice) and MultiSelect (tick boxes), used everywhere in place of the browser's own select; both can have a box to search and add. Enter takes the first match, and only adds when nothing matches.