---
id: the-map-is-one-shared-source-2db211dd244d3cc8
type: decision
title: The map is one shared source that Cloud and decreta graph both build
visibility: company
author: noreply@anthropic.com
decided_at: 2026-12-25T18:30:22+00:00
updated_at: 2026-12-28T12:38:33+00:00
team:
contributors:
  - claude-session:31823e73-c474-5722-8ceb-2b548e95b38b
  - unknown
  - claude-session:f4c347a8-b4a1-4ec2-a684-9a4c94237f71
sources:
paths:
  - decreta/design/app
  - decreta/graph.py
  - webui
tags:
related:
repo: decreta
branch: shared-map
base_commit: 0a705e021363f1caade7325eb235a8cbf1b063db
replaces:
why_changed: The panel and the pill of pages are gone; how the page is laid out is a decision of its own
is_locked: no
---
The map (side column, concept map and their styles) lives once, in decreta/design/app. decreta graph inlines a build of it (decreta/design/map-build, rebuilt with npm run build in webui/) so the page still works offline from one file, and Decreta Cloud copies the same source in with python -m decreta.design src/shared --map-source before it builds. Cloud adds what needs its server (comments, reviews, unlocking, settling overlaps, live updates) through slots, so the two maps cannot drift apart again.