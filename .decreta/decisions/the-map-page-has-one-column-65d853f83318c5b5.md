---
id: the-map-page-has-one-column-65d853f83318c5b5
type: decision
title: The map page has one column to read in, and colours say where each decision stands
visibility: company
author: unknown
decided_at: 2026-12-28T12:38:16+00:00
updated_at: 2026-12-28T13:30:55+00:00
team:
contributors:
  - claude-session:f4c347a8-b4a1-4ec2-a684-9a4c94237f71
  - claude-session:64eb6fe6-e751-4059-877e-95f405e992e0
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
why_changed: The founder asked to tell apart what is not pushed and what is not merged, and to filter by state and person from one small button
is_locked: no
---
The side column lists the decisions, then shows the topic or decision chosen, with a way back; there is no panel over the map. The founder found the page heavy: the same decision showed in the list, on a branch card and in the panel. So the branch cards, the people list and the linked concepts are gone from the map, and a decision's comments read as a conversation, each beside its writer's picture, with the box for a new one always there. Ask for a review, Link an issue or pull request, History, Linked decisions and Details are rows that open in place. Linked decisions lists the decisions this one names, those that name it and those about the same files, with the reason, and is left out when there are none. The map is on Mist, like the picture on Cloud's sign-in page, and a colour says where a decision stands: Ink to review, Clay locked, a dashed outline not pushed yet, Sand pushed but not merged yet, Paper merged. A topic wears the first of those any of its decisions has, the list has a tag in the same colour, and a key on the map names them, so colour is never the only sign. A window of 1000 px or less has no room for the map, so the column lists the topics in its place, each with its circle, or every decision when All decisions is chosen, and search still finds them all. In a wider window Hide map gives the same page, and Show map brings the map back from the same place. What waits for the reader's own review comes first in every list. The browser keeps these choices, and Cloud also saves them with the account. One button beside the search holds every choice about the list, so the column stays light: topics or all decisions where there is no map, the state, any number of people, and the order, by last modified or created. State and people also dim the map, and a dot on the button says something is left out. In Cloud, the pages stay in the header, and only dark mode and Sign out are in the menu under the person's picture. In a narrow window that menu fills the screen and holds the pages too.