# gap analysis

_each rex advantage, what herdr-core and herdr-app do today, and what is left_

sources: rex docs as recorded in `research/01-rex.md`; herdr-core and herdr-app source and docs read 2026-12-17 (list in [README.md](README.md)).

## table

| rex advantage | herdr today | gap | where the change goes |
|---|---|---|---|
| terminals outlive the window | yes. holders own terminals; the core runs them, the window arranges them | none | - |
| terminals outlive a server restart or update | yes. "Updates restart the core while holders keep the terminals running" | none | - |
| layout comes back after reboot or crash | yes. kept panes return in their last folders | none | - |
| program reports how to resume (`OSC 7577`) | yes. implemented per pty with a token and mac | none | - |
| resume for programs that do not report (detect rules) | no. only reported programs restart; others get a fresh shell | yes | core |
| user trust rules for what may relaunch | not found in config or resume code | yes | core |
| built-in resume rules for agents | none in core. herdr-app lists pi as the reporting program | partly | core or a wrapper |
| old screen shown after a restart | available, off by default (`restore_screen`) | default | core config, set by app |
| program status (`OSC 7501`) | yes. stored as reported, never guessed | none | - |
| one sidebar of machines, projects, sessions | herdr-app has spaces and an agents sidebar; structure differs | design | app layout and mods |
| activity list: blocked, working, done | agents sidebar shows working, blocked, done, idle | design | app layout and mods |
| session switcher from the title bar | command palette and sidebar exist; no switcher seen | design | app mod |
| restrained visual design | herdr-app ships its own layouts (herdr, terminals, herdr 98) | design | app layout and theme |
| phone client | unknown. core has an end-to-end encrypted network module; no client read | unknown | separate client |
| remote machines | yes, over ssh | none | - |
| scripting | javascript mods in the app; templates in core | none (different model) | - |

## the real list

what herdr lacks compared with rex, after reading the code:

1. resume rules for programs that do not report (`npm run dev`, `ssh`, most agents today)
2. a trust step before relaunching
3. saved screens on by default
4. the rex-like window: studio sidebar, activity grouping, switcher, quiet styling
5. a settings page for resume
6. a phone client (state unknown)

## added from superlogical's vision page

their stated direction adds these, none of which herdr has as a finished feature:

7. live session sharing with other people
8. a web client
9. durable session history
10. an audit record and production controls

see [06-vision-alignment.md](06-vision-alignment.md).

## everyday features

port forwarding, file upload and download, a remote path picker, undo close, link handling, notifications and about forty smaller items are listed one by one in [07-convenience-features.md](07-convenience-features.md). most have not been checked against herdr-app yet.

## where herdr is already ahead of or equal to rex

- open source, apache 2.0
- core can be driven from a shell or by agents (`hc run`, `hc send`, `hc wait`)
- agents can start and supervise other agents
- the window is fully restylable through layouts and mods
- linux desktop app exists today (needs a vulkan driver)

## where both fall short of what dactyl wants

- no per-client or per-extension permissions
  - core: "There is no separate API password or per-client permission check"
  - app: "Mods are trusted code, not sandboxed extensions"
- state on disk is not encrypted and may hold secrets
- update manifests are checked by checksum from the same service, not by a separate signature
- environment is not restored on resume (rex says so; herdr restores a login environment, not the program's)
- herdr-app sends usage telemetry by default

## corrections to earlier notes

- `research/02-herdr.md` describes the herdr tui's own server and session files. herdr-core is a separate, newer codebase with different behavior. the slow reopen the owner saw was in the tui, not in herdr-app.
- the earlier claim that herdr does not relaunch programs is true of the tui and only partly true of herdr-core: it relaunches programs that report through `OSC 7577`.
- herdr-core uses ghostty's vt library, which the earlier notes listed as not stated.
