# Product

<!-- impeccable:product-schema 1 -->

## Platform

adaptive

## Stack
Based on Herdr (herdr-core server, herdr-app client). Design deliverable is Paper mockups; client toolkit for the final build is undecided.

## Users
- Developers who run several coding agents (Claude Code, Codex and similar) across a laptop and remote machines.
- Developers who use terminals all day and want a multiplexer that does not feel like one.
- Teams that share servers and attach to the same machines.
- Situation: opening the app to continue work, or checking from a phone to see which agent needs an answer.

## Product Purpose
- Dactyl is an open source, extensible terminal multiplexer and desktop terminal for coding agents.
- Terminals keep running when the window closes and come back after restarts.
- Success: a person opens it and sees their terminals, not a dashboard, and always knows which agent needs them.
- Design goals are in `site/content/docs/feel.mdx`; new design work is judged against them.

## Positioning
- Rex-level simplicity and polish, with Herdr-level extensibility, and open source.
- Rex is closed source. Herdr is open but visually busy.

## Operating Context
- Primary window: Linux desktop first.
- Companion: phone app attached to the same sessions.
- Remote machines connect over SSH or a private network.
- Agents report status (working, blocked, done); programs can report how to resume.

## Capabilities and Constraints
- Spaces, tabs and panes, each pane a live terminal.
- Agent status per pane, tab and space.
- Resume after window close, restart and reboot.
- Multiple machines in one window.
- Command palette as the entry to everything else.
- Extensibility (mods, layouts, resume rules, keybindings) must be reachable but not on the main screen.
- License: MIT; `core/` is Apache-2.0.
- Undecided: pairing mechanism for the phone, final client toolkit.

## Brand Commitments
- Name: Dactyl.
- Reference for craft level only: Rex by Superlogical. Not a look to copy.

## Evidence on Hand
- A beta of the server and the Linux window files is published. All screen content in mockups is synthetic.

## Product Principles
- Terminals are the surface. Chrome earns its place or goes.
- Status is readable at a glance and quiet when nothing needs the person.
- Restoring work is shown only when it matters.
- Power lives behind the command palette, not on the main screen.
- One vocabulary across desktop and phone.
- Personality belongs in the first start and empty states, never on top of someone's work.
