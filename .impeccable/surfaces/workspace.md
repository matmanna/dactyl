---
version: 1
slug: "workspace"
primary_target: "workspace"
related_targets: []
---

# Surface brief: workspace

## Scope
Desktop window (Linux first) and phone companion (iOS first, Android follows its native rules). Delivered as Paper mockups. Mode: Operate.

## Audience and job
Developers running coding agents and shells across a laptop and remote machines. Job: continue work in terminals, see which agent needs an answer, trust that work survived a restart.

## Proof
Synthetic content only. No claims about speed, counts or users.

## Constraints
Global UI rules in ~/.claude/CLAUDE.md apply: no eyebrows, no context leakage, no decorative badges or glows, no nested cards, one icon set, US keyboard characters only in copy.

## Direction
The usual, executed at full craft, with Rex as the reference for structure: machines and sessions live in a title bar switcher menu, tabs sit in the title bar, agent state lives in an Activity popover grouped Blocked, Working, Done. No persistent sidebar. Ghostty sets the terminal restraint. Things 3 sets the phone list.

## Open decisions
License, phone pairing mechanism, final client toolkit, light theme.

## Direction contract

THESIS: The terminals are the screen. Everything else is a standard native control that stays out of the way until asked. Refuses the dashboard with a status dot on every row.

OWN-WORLD: Neutral dark window, one system accent for selection only, status color only on the thing that needs a person. Rounded native menus, popovers and a title bar that holds session, tabs and Activity. Recognizable with content removed by its empty title bar and an unframed terminal.

STORY: The person opens the window and sees their work. One control tells them how many agents need an answer. They open it, answer, and go back. After a restart, the terminals are simply there; a single quiet line says what came back.

FIRST VIEWPORT: 1440 x 900 window. Title bar 48px: session switcher pill at left, tabs, Activity control at right. Two terminals fill the rest edge to edge, divided by one hairline. Primary action is typing. Activity shows a count only when something is blocked.

FORM: The category standard (the standing exit), chosen on the decision round. seed:72ecd7a6e037d5f9. Position in ordered list: not applicable.

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
