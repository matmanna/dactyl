# open questions

_decisions not yet made, spikes to run, and claims not yet verified, as of 2026-12-17_

## decisions waiting on the project owner

- confirm building on `herdr-core`, gated on the spike ([03-rex-vs-herdr.md](03-rex-vs-herdr.md))
- logo
  - simple or full dawn gradient
  - how dark the far wing is in the flat version
  - whether to enlarge the far wing's fingers
- name: dactyl alone, or dactyl with `dax` as the command
- which screens to draw next (extensions browser, machines page and phone tab were proposed)

## spikes

- herdr reopen: profile with 20 panes, find whether the time is in the client or the server
- attach: does `herdr-core` give a screen snapshot or replay output
- resume rule: prototype `npm run dev` relaunch, inside or outside core
- gtk4 shell hosting the terminal renderer
- swiftui shell calling the rust core through uniffi

## not verified

- whether rex is closed source and holds terminal state in libghostty (from an earlier pass; not stated in the pages read on 2026-12-17)
- rex's `OSC 7501` status protocol (the page failed to load)
- which agents emit rex's osc sequences today, beyond claude code and pi for resume
- how stable libghostty's vt c api is
- herdr's terminal emulation library, and whether herdr-core can be used as a library
- whether "herdr-core" and "the herdr server" in the docs are one process
- how herdr secures phone and remote connections
- the cause of herdr's slow reopen
- swiftui glass api names and minimum os version
- gpui's state on linux (no longer on the plan, noted for the record)
- name collisions for `dactyl` and `dax`

## pages that failed to load

- https://www.superlogical.com/rex/docs/what-is-rex
- https://www.superlogical.com/rex/docs/build/program-status.md
- https://herdr.dev/docs
- the end of https://herdr.dev/tui/docs/socket-api/ was truncated

## housekeeping

- `.impeccable/surfaces/workspace.md` still says "No persistent sidebar"; the design now has one
- `PRODUCT.md` describes dactyl in relation to herdr and should state the base decision once confirmed
- two desktop artboards (device switcher, activity sidebar) are stale
- service icons in the style guide are placeholders
- design docs not yet written: `DESIGN.md`, `.impeccable/design.json`
