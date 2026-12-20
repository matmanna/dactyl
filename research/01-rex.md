# rex

_what we know about superlogical's rex, and why it is the reference for dactyl's feel_

## sources

- rex docs, read 2026-12-17: `features/session-restore.md`, `build/program-resume.md`, `customize/resume-rules.md`, `linux/server-modes.md` under https://www.superlogical.com/rex/docs/
- two in-app screenshots and two logo images supplied by the project owner
- the rex homepage, https://www.superlogical.com/rex
- an earlier research pass in this project (marked "earlier pass, not re-verified" below)
- not read: `what-is-rex` and `build/program-status.md` (the fetch failed)

## how it works

- a rex server owns all state. docs: "the Rex Server is what stores all that state"
- clients are apps for mac, windows and ios
- client restart: sessions come back "as-is with full history"
- server restart: sessions, tabs and panes come back with their labels
  - scrollback after a server restart is not stated
- state is saved under `~/.local/state/rex` on linux, in `servers/<id>/snapshot`
- a personal server stops about 10 seconds after its last session and last connection close
- shared and login servers start at boot through systemd
- earlier pass, not re-verified: rex is closed source, and terminal state is held in libghostty on the server. the pages read on 2026-12-17 state neither.

## resume after a server restart

order rex tries, per the docs:

1. the program supports the program resume protocol and a trust rule allows it
2. a `detect` rule matches the command
3. otherwise a shell starts in the saved working directory

details:

- program resume protocol uses `OSC 7577`
  - the terminal sets `OSC7577_TOKEN` in the program's environment
  - the program sends its resume command with a sha-256 mac
  - a trust rule must still allow the command
- saved per program: `command`, `program_path`, `cwd`, `chosen`, `trusted`
- a failed resume is not retried ("It never tries twice")
- environment variables are not restored
- saved commands are plain text and can hold a secret (the docs say so)
- built-in rules: `claude`, `codex`, `copilot`, `crush`, `gemini`, `opencode`, `pi`
  - today only claude code (through a hook from `rex skill setup`) and pi (after 1.6.1) report
- no built-in rule for `npm run dev` or `ssh`; the docs show example user rules for both
- neovim is the worked example for a custom reporter

## status

- earlier pass, not re-verified: programs report status through `OSC 7501`

## ui, from the screenshots

- left sidebar titled "Studio"
  - machines as bold headers
  - lowercase project groups under each machine
  - rows with a colored app icon, a name and a dim path
  - "deploys" is a sidebar group, not a pane
  - selected row is a rounded pill
  - footer of small icon buttons
- top bar: sidebar toggle, a pill naming the current session, a "..." button
- panes are rounded dark panels with a small header (icon, name, dim path)
- activity list grouped blocked, working, done, with a status line and a time per row
- session switcher drops from the title bar: filter field, machines, sessions with shortcuts
- phone: back button, title pill, full terminal, bottom pill of session icons

## logo

- rounded square with a mesh gradient (magenta, orange, yellow, violet, cyan)
- one soft dinosaur head, white at the top right, tinted by the background toward the bottom left
- eye is a dark oval, mouth is a dark wedge
- a flat one-color version exists for badges

## strengths we want

- resume that covers any program through a protocol plus user rules
- one sidebar that shows every machine, project and session
- status visible without opening a session
- very little chrome; the terminal takes the room
- a phone client that is a real terminal, with the same sessions

## weaknesses or gaps

- licence and source availability not stated in the pages read
- environment is not restored
- most agents do not report resume yet (five of seven built-in rules have nothing to act on)
- no linux desktop client in the client list on the pages read
