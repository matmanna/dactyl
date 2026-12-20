# icon stacks

_how program icons, stacks and decks behave in the sidebar, tabs and phone_

written 2026-12-18. the look follows rex screenshots the user supplied (a sidebar row with slivers above the icon, a tab with fanned wide tiles). rex's own rules for ordering and limits are not documented anywhere i read, so the rules below are dactyl's proposal, not a copy of rex's behaviour.

mockups are in the paper file "Dactyl": artboards "Program icons", "Program icons, full set", "Program icons, wide set" and "Icon stacks". files are in `design/icons/`, built by `design/tools/build_icons.py`.

## terms

- tile: one program's icon. a rounded square in the program's colour with its mark in the middle
- wide tile: the same icon at 82x64 instead of 64x64. used in tabs and decks
- stack: a square tile with slivers of other tiles showing above it. used where space is narrow (sidebar rows, phone titles)
- wide stack: the same thing built on a wide tile. a trial, drawn beside the square stack on the "Icon stacks" artboard so the two can be compared in a sidebar row
- deck: wide tiles fanned to the right, each one smaller and more tilted. used where there is horizontal room (tabs)
- attention dot: a small blue dot on the top right corner of the front tile

## what a stack shows

- a stack belongs to one session (one sidebar row, one tab)
- it lists the programs that session contains
  - one entry per distinct program, not per pane. three shells are one shell tile
  - a program counts while it is the foreground program of at least one pane in the session
- the front tile is the active program: the foreground program of the session's focused pane
- the rest are ordered by how recently each was the active program, most recent first
- a session with one program shows a plain tile, no slivers

## limits

- stack: front tile plus at most 2 slivers
- deck: front tile plus at most 3 tiles behind it
- programs past the limit are not drawn and there is no "+2" counter. the full list is in the row's tooltip and in the session's pane list
- reason for no counter: at 22 px a counter is unreadable, and the stack is a hint about what is in the session, not an inventory

## reordering

- when the active program changes, the stack reorders so the new active program is in front
- the previous front tile moves to the first position behind it
- changes that trigger a reorder
  - focus moves to another pane in the session
  - the foreground program of the focused pane changes (an agent starts a build, a build exits back to the shell)
- a program that exits is removed. if it was in front, the next most recent takes its place
- to avoid flicker, a foreground program that lasts under 1 second does not reorder the stack. the 1 second figure is a guess and needs tuning with real sessions
- when the session is not focused, the stack still follows its own focused pane, so the sidebar shows what each session is doing now

## attention dot

- shown when any program in the session is blocked and waiting on the user (a permission prompt, a question)
- the blocked program moves to the front of the stack even if it is not in the focused pane, so the row's icon matches the row's text ("Allow pnpm db:migrate?")
- when the block clears, the stack goes back to the normal order
- one dot per stack, regardless of how many programs are blocked
- the dot is the only colour signal on the stack. working and done states are shown by the row's other indicators, not on the icon

## where each form is used

| place | form | size of front tile |
| --- | --- | --- |
| sidebar session row | wide stack | 24 px (28 px in the activity sidebar) |
| sidebar tab row, under its session | wide stack | 18 px |
| phone session title | stack | 32 px |
| desktop tab | deck | 20 px high |
| phone tab switcher | deck | 28 px high |
| command palette result | plain tile | 22 px |
| pane header | plain tile of that pane's program | 16 px |

- at 22 px and below, slivers are flat colour with no mark. the mark only appears on the front tile
- in a deck, tiles behind the front one keep their marks, but only the right part of each is visible

## drawing rules

- every tile sits on a ring in the colour of whatever is behind the stack, so neighbours separate without a drop shadow
  - the ring colour has to follow the row state (plain, hovered, selected) and the theme
- stack slivers
  - each sliver is 10 units narrower than the one in front (on a 64 unit tile) and sits 8 units higher
  - each is darkened by 10 percent per step back
- deck tiles, front to back
  - offsets to the right: 0, 52, 94, 130 units on an 82 unit wide tile
  - rotation: -5, 3, 8, 12 degrees
  - scale: 1.0, 0.94, 0.89, 0.85
- near-black tiles get a faint light outline, near-white tiles a faint dark one

## motion

- reorder: the new front tile slides and scales into place while the old one moves back, about 180 ms, ease out
- add or remove: fade and slide, about 120 ms
- attention dot: fades in, does not pulse
- with reduce motion on, all of these become instant swaps

## which icon a program gets

- matched on the foreground process name first (`nvim`, `docker`, `pnpm`)
- then on the command for wrappers: `npx vite` is vite, `uv run pytest` is uv
- a program can name its own icon through the status report it already sends
- user overrides live in `programs.json`, which herdr-app already reads for program definitions. whether that file can carry an icon name today is not checked
- no match: the shell tile
- user-supplied icons: an svg mark plus a background colour, rendered on the same tile so third-party icons match the set

## the icon set today

- 124 programs, each with a square and a wide tile
- groups: agents, languages, files and data, editors and terminal programs, version control and builds, frameworks and platforms, deployment and infrastructure
- 13 marks are drawn for dactyl (shell, folder, file, json, markdown, image, logs, tests, package, secrets, database, typescript, javascript)
- 110 marks come from the glyph files in the rex-rune repository and one (deno) from the icons herdr-app ships. all are the trademarks of their owners
  - fine for mockups
  - before shipping, take each mark from its owner's brand kit and check its usage rules
- brand colours were picked from memory and need checking against each brand kit
- missing and wanted: react, next.js, java, kotlin, c#, aws, google cloud, lazygit, tmux

## accessibility

- the stack's label lists the programs in order with the active one first: "Claude Code, with Crush and shell"
- the attention dot adds "needs your input" to the label. colour is never the only signal, the row text says the same thing

## needs from herdr-core and herdr-app

- per pane: the foreground program, and an event when it changes. `OSC 7501` status covers programs that report; whether core tracks the foreground process for programs that do not report is not checked
- per session: which pane is focused. the app already knows this
- a mod can draw the stack if the layout lets a sidebar row render a custom element. not checked against the mod guide

## open questions

- square stack or wide stack in sidebar rows. the wide one costs about 6 px of row width at 22 px high (28 px wide against 22)
- should a deck show only running programs, or also ones that ran earlier in the session
- should the stack count programs in background tabs of the same session
- is 2 slivers the right limit at 22 px, or should small sizes show 1
- what a session row's stack should count now that tabs are listed under it: programs across the session (built today) or one tile per tab. rex's setting reads "Show zero to three pane icons in vertical tabs, or up to five in horizontal tabs", which is about tabs, not sessions
- a tab with one program shows a flat wide tile in the top bar. only two or more fan out

## attention in the sidebar, added 2026-12-18

what a row shows comes from what the program reported to core (`OSC 7501`): `state`, and when the program gave them `kind`, `msg`, `progress`. mods read it from `terminals()[i].report`.

- states
  - working: three dots, the middle one pulsing against the outer two
  - blocked: orange dot, and the row's second line says what it wants
  - failed (the program reported `error`): red dot and its message
  - done: green dot. herdr's `done` already means "finished while you were not looking" and turns to idle once looked at, so this is the unread mark. the word "Done" is gone
  - idle: nothing
- blocked kinds, as core records them: `permission` reads "Needs permission", `question` reads "Has a question", `auth` reads "Needs sign-in". anything else reads "Needs input". the program's own message follows after a colon when it sent one
- where it shows
  - session row: the most urgent of its agents (blocked, failed, done, working, idle)
  - tab row under a session: the same for that tab, with the message as a tooltip
  - folded group header: the most urgent of its sessions, plus a count of sessions
  - session picker: the same mark at the end of each row
  - activity: its own view, as in rex's screenshot: one card per agent that reports something, under "Needs you", "Failed", "Working", "Done"
    - a card has the program tile, the title the program reported (else the tab or session name), the session name, the time since its state changed, the state mark, and a chip with the agent's message
    - the card of the focused pane is raised
    - sidebar open: the eye button and the activity key swap the session list for the cards
    - sidebar closed: the same key opens the cards in a popup; picking one goes there and closes it
    - nothing to show: "Nothing needs you. Idle agents are not listed."
- motion
  - folding a session's tabs or a group animates height over 160 ms
  - a session's icon lifts 4 px once when it turns blocked, then rests. nothing loops except the working dots
  - colour changes do not animate: the toolkit animates only opacity, size and position
- desktop notification
  - the layout names `dactyl-toast` as its toast mod. herdr posts a notification when an agent needs the person or finished unseen
  - window in front: an in-window toast, clicking it goes to the agent
  - window not in front or not visible: `notify-send` with the title, body and the agent's message. needs `notify-send` on the path
  - clicking the desktop notification does nothing yet
  - on wayland `visible` stays true unless the compositor reports suspended, so the test is mostly "is the window active"
- sound: herdr's own "blocked" and "done" sounds are unchanged
- not built: progress pies (`progress` is read but not drawn), marking a tab unread by hand, per-status switches for each channel
