---
id: the-map-page-has-one-column-65d853f83318c5b5
type: decision
title: The map page has one column to read in, and each thing is said once
visibility: company
author: unknown
decided_at: 2026-12-28T12:38:16+00:00
updated_at: 2026-12-28T12:38:16+00:00
team:
contributors:
  - claude-session:f4c347a8-b4a1-4ec2-a684-9a4c94237f71
sources:
paths:
  - decreta/design/app
tags:
  - web-app
related:
  - the-map-is-one-shared-source-2db211dd244d3cc8
repo: decreta
branch: one-column-map
base_commit: 2240a97a5f96a6d10c2658ba31a1384ae3cb87a5
replaces:
why_changed:
is_locked: no
---
The side column lists the decisions, then shows the topic or decision chosen, with a way back; there is no panel over the map. The founder found the page heavy: the same decision showed in the list, on a branch card and in the panel. So the branch cards, the people list, the sort controls and the linked concepts are gone from the map, and Comment, Ask for a review, History and Details each wait behind one word. In Cloud, the pages, dark mode and Sign out are in the menu under the person's picture. Labels use the body's letters, not capitals in mono.