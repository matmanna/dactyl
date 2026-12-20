# herdr

_what we know about herdr, the open source multiplexer dactyl may build on_

## correction, 2026-12-17

most of this file describes the herdr tui's own server, from the `herdr.dev/tui` docs. herdr-core is a separate, newer codebase and behaves differently. from its source and readme:

- holder processes own terminals, so a core restart or update keeps programs running
- `OSC 7577` program resume and `OSC 7501` program status are implemented
- screen state uses ghostty's vt library
- saved screens after a restart exist and are off by default (`restore_screen`)
- there are no detect or trust rules, so a program that does not report gets a fresh shell
- herdr-app draws with gpui and builds its window from layouts and javascript mods
- the slow reopen noted below was in the tui, not in herdr-app

the plan built on these facts is in [../plan/](../plan/README.md).

## sources

- herdr docs, read 2026-12-17: https://herdr.dev/tui/docs/session-state/ (docs version 0.9.5), https://herdr.dev/core/, https://herdr.dev/tui/docs/socket-api/, https://herdr.dev/tui/docs/agents/, https://herdr.dev/tui/docs/plugins/
- readme: https://raw.githubusercontent.com/herdrdev/herdr/master/README.md
- the project owner's own use of the herdr tui
- an earlier research pass in this project (marked below)
- not read: https://herdr.dev/docs (the fetch failed). the end of the socket api page was truncated.

## how it works

- `herdr-core` owns terminals. docs: "Every program runs in a terminal that lives in herdr-core, not in a window"
- closing the app or the terminal leaves programs running
- detaching the tui keeps the server running
- clients talk to it over a unix socket (named pipe on windows) with newline-delimited json
- `hc schema` prints an openrpc description; the core page invites third-party clients ("Build your own client")
- the readme calls herdr "one rust binary, no electron"
- licence: apache 2.0 for herdr and herdr-core
- earlier pass, not re-verified: three products (`herdr` tui, `herdr-app` built on gpui, `herdr-core`)
- not stated: the terminal emulation library, whether herdr-core can be used as a library, whether "herdr-core" and "the herdr server" are one process

## what survives a server restart

- kept: workspaces, tabs, panes, working directory, layout, focus
- not kept: running processes ("does not preserve running shells, servers, tests, or arbitrary processes")
- screen history is off by default
  - turn on with `pane_history = true`
  - replayed only when the saved layout matches exactly
- panes with no stronger restore path come back as new shells in their saved directory
- files: `session.json`, `session-snapshots/` (up to 48, at most one per 15 minutes), `session-history.json`, `plugins.json`

## agent resume

- on by default; turn off with `resume_agents_on_restore = false`
- an integration reports a session reference (`pane.report_agent_session`), which herdr stores
- on restore herdr runs a resume command
  - `claude --resume <id>`
  - `codex resume <id>`
  - `opencode --session <id>`
- install with `herdr integration install <name>`
- agent resume starts after a client attaches and sends terminal size and theme

## plugins

- a directory with `herdr-plugin.toml`
- commands are argv arrays, run as the user with the full environment
- "Herdr does not review or sandbox plugin code"
- hooks: `[[startup]]` (after restore, once per plugin) and `[[events]]` (named events such as `worktree.created`)
- no restore-specific event is named in the pages read
- event history is not durable

## strengths

- open source under a permissive licence
- a server that already outlives the window
- agent resume by session id for three agents today
- a documented api and an existing plugin ecosystem

## weaknesses, from use and from the docs

- does not relaunch non-agent programs such as `npm run dev` (docs, and the owner's experience)
- the tui is slow to reopen after closing (owner's experience; the docs give no timing and no cause)
- screen history after a restart is opt-in and fragile
- plugins have no permission model
- the ui is denser and less polished than rex's (owner's judgment)
