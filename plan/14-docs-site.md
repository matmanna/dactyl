# docs site

_brief for one opus subagent: build a small docs site for dactyl with waku and fumadocs_

status: not started. written 2026-12-19. nothing in here has been built or tested yet.

## goal

- a docs site where the docs are the homepage
- readers: selfhosters who will run dactyl in the recommended setup and want to know why it is built this way
- second readers: people who want to contribute code or mods
- premise to keep in view on every page: bring what makes rex good to everyone, as open source

## fixed copy

use these two verbatim. do not reword them.

- tagline: Open source terminal multiplexer for coding agents following Herdr's base, Rex's standards, and your flow.
- description: Dactyl is an open source, extensible terminal multiplexer and desktop terminal for people who run several coding agents across a laptop and remote machines. Terminals keep running when the window closes and come back after restarts, every pane, tab and space shows which agent is working, blocked or done, and a phone companion attaches to the same sessions. It builds on Herdr's server and aims for Rex-level simplicity and polish.

## before writing any code

- read, in this order: `research/README.md`, `plan/README.md`, then every file both indexes point to
- read `DESIGN.md` and `PRODUCT.md` at the repo root for colors, type and tone
- read the owner's global writing rules at `~/.claude/CLAUDE.md` and follow them in every page, heading and ui string
- check the current fumadocs docs for its waku setup and the current waku docs before scaffolding. the brief author did not verify that integration or any scaffold command, so take the commands from those docs, not from memory
- check free disk first with `df -h /`. the root disk had 2.7 GB free when this was written. if an install would not fit, stop and report; do not delete anything to make room
- two plan files still describe an unmodified herdr core: `plan/04-sequence.md` and `research/04-architecture.md`. the fork decision in `plan/13-dactyl-core.md` is newer and wins where they disagree

## where it lives

- new folder `site/` at the repo root
- content as mdx under `site/content/docs/`
- no commit, no push, no deploy. leave the work in the tree and report

## stack

- waku for the app, fumadocs for docs layout, search, sidebar and mdx
- static output if waku and fumadocs support it together; say so in the report if they do not
- package manager: bun or pnpm, both are installed. pick whichever the fumadocs waku guide uses
- no analytics, no trackers, no external fonts loaded from a cdn

## what to explain

the site has to make five setups and one outside product easy to tell apart.

| name | app | server | who it is for |
| --- | --- | --- | --- |
| herdr | stock herdr app | herdr-core | baseline, not ours |
| dactyl layout on herdr | herdr app with the dactyl layout, themes and mods | herdr-core | people who want the look and keep everything else |
| dactyl-core as a drop-in | herdr app plus the core switch mod | dactyl-core | people who want the server changes inside their normal herdr |
| dactyl, recommended | separate dactyl app home with layout, themes and mods | dactyl-core | most readers |
| full forks | forked app and forked server | dactyl-core | where the project is heading; state plainly what exists today and what does not |
| rex | rex | its own | the closed product dactyl measures itself against |

- check each row against the repo before publishing it. `plan/13-dactyl-core.md`, `clients/linux/setup/run-dactyl.sh`, `clients/linux/mods/dactyl-core-switch/` and `integrations/herdr-app/hc` are the sources
- for anything about rex, cite `research/01-rex.md` and `research/09-superlogical-vision.md`. rex is closed, so claims about its internals are inferences; label them as such
- do not copy rex artwork, screenshots or copy

## pages

keep each page short. a page that is mostly a table and a diagram is fine.

1. home (the docs index)
   - tagline, description, the mascot
   - one table: the six rows above
   - one "start here" link to the recommended install
2. install, recommended setup
   - only commands that were run and worked during this task. source: `clients/linux/setup/install.sh` and `run-dactyl.sh`
   - linux only today; say so
3. the setups
   - one section per row of the table: what you get, what you give up, how to switch
4. components
   - dactyl-core, the layout, each mod under `clients/linux/mods/`, themes, the icon system, the claude code integration, the bridge and relay under `services/`
   - per component: what it does, where it lives in the repo, state (works, partial, planned)
5. how it fits together
   - architecture diagram: app, layout and mods, core, terminals, agents, remote machines, phone
   - a second diagram for what survives closing the window and a restart
6. compare
   - herdr vs rex vs dactyl, feature by feature, from `research/03-rex-vs-herdr.md` and `research/07-features.md`
   - parity table: rex feature, dactyl state, where it is tracked. source `plan/01-gap-analysis.md` and `plan/07-convenience-features.md`
   - cells say yes, partial, no or planned. no marketing words
7. decisions
   - one short entry per decision, each with a pros and cons table and what was rejected
   - at least: build on herdr and not from scratch, fork the server as dactyl-core, keep a separate app home, mods and layout before an app fork, glass themes, program icon detection
   - sources: `research/04-architecture.md`, `research/08-open-questions.md`, `plan/02-herdr-core.md`, `plan/03-herdr-app.md`, `plan/09-phase-0-findings.md`, `plan/13-dactyl-core.md`
8. roadmap
   - from `plan/04-sequence.md` and `plan/08-v1-linux-android.md`, corrected for the fork decision
   - three states only: done, in progress, later. no dates unless a plan file gives one
9. contribute
   - repo map, how to write and check a mod (`herdr-app check <mod dir>`), how the layout and themes are generated, where open questions are listed

## writing rules

- the owner's `~/.claude/CLAUDE.md` rules apply in full. the ones that matter most here:
  - all lowercase headings and body, short sentences, bullets and tables over paragraphs
  - no em or en dashes, only us keyboard characters
  - claims as large as the evidence. name the source or cut the claim
  - no lists of exactly three, no closing summaries, no bolded lead-ins inside bullets
  - none of the banned words or constructions listed there
- the two fixed copy blocks above keep their own capitalisation
- cut prose that a table or diagram already says
- every technical decision gets pros and cons, not a verdict alone
- write for someone who wants the shape of the system, not a tour of the code
- diagrams: use what fumadocs supports natively (check its docs); plain svg otherwise. every diagram needs a text alternative
- name products exactly: Herdr, Rex, Dactyl in running copy where a proper noun is needed. if Hack Club is mentioned, write it exactly that way

## design

- dactyl branding from `DESIGN.md` and `assets/`. palette: `#2E5BFF`, `#6C93FF`, `#B7A8FF`, `#FFB3A1`, `#FFD98A`; eye `#10164F` to `#2A3396`
- neutrals plus one accent for the ui. the gradient belongs to the mascot and logo, not to page backgrounds or buttons
- avoid: monospace eyebrow labels, card grids, card inside card, badges on everything, emoji in headings or controls, purple defaults, copy that sells
- light and dark themes, both checked
- motion: short and springy on things the reader touches (sidebar items, tabs, copy buttons). nothing loops unless it shows work in flight. honor `prefers-reduced-motion`
- cute is welcome where it does not get in the way of reading

## mascot

- source artwork: `assets/app-icon.svg` and the files in `assets/logo-candidates/`. redraw from those paths as inline svg; do not invent a new character
- one place on the site, the home page, plus a small one for the 404 page
- behaviours, all driven by real state:
  - eye follows the pointer within a small range
  - blinks at irregular intervals
  - a small hop when the reader copies a command
  - the waving hand on the far wing moves once on first load
- no sound. no behaviour that repeats on a timer other than the blink
- with reduced motion on: static, eye still tracks nothing
- keep it under about 15 kB of svg and script together; no animation library unless one is already a dependency

## checks before reporting

- the site builds and the dev server serves every page
- every internal link resolves
- every command printed on the site was run during this task, or is marked as not yet verified
- a grep over `site/content` for em dashes, en dashes and the banned word list returns nothing
- both themes and a narrow viewport looked at in a browser
- keyboard: sidebar, search and theme switch reachable and usable

## rules for the subagent

- work only inside `site/`. read anything in the repo; change nothing outside `site/`
- do not touch `~/.config/herdr-app`, `~/.config/herdr-core`, `~/.config/herdr`, `~/.herdr-app-dactyl`, or any running herdr or dactyl process
- do not build anything under `core/`
- do not send the owner's name, email or project details to outside services
- stop dev servers you started, by process id
- if a source file and this brief disagree, follow the source and say so in the report

## report back

- what was built and where
- which checks ran and their results, with failures quoted
- every claim on the site that could not be verified from the repo
- every place this brief was wrong or out of date
