# changes to herdr-core

_the server-side work, in priority order_

file names below are from the herdr-core repository as read on 2026-12-17. "not verified" marks things inferred from names or docs without reading the code.

## how resume works today

- each terminal gets a private token in `OSC7577_TOKEN`
- a program sends `OSC 7577` with its argv, optional cwd, a timestamp and a mac
- core accepts a report only if the mac matches and the time is within 60 seconds
- core records the reporting process and its ancestors, and prefers the outermost reporter
- after the program is lost, core writes a private launch file and starts the saved argv through the user's shell
- guards already in place
  - resume is disabled if the state directory is not private or core runs elevated
  - a program lost within 10 seconds of a relaunch clears its record, which stops relaunch loops
  - a 2 second grace before a normal exit clears a record
- resume applies to kept terminals (`hc run --keep`); other terminals end with their program
- a kept terminal with no report gets a fresh shell and never reruns its task

## 1. resume rules for programs that do not report

the main gap. rex calls these detect rules.

- what it does
  - when a kept terminal's program is lost and it left no report, match its command line against user rules
  - on a match, relaunch that command in the saved folder
- design
  - reuse the existing record and launch path: a matched rule produces the same record a report would
  - capture the foreground command line while the program runs (`foreground.rs` exists; what it captures is not verified)
  - rules live in `config.toml`, for example

    ```toml
    [[resume.rule]]
    match = ["npm", "run", "dev"]
    action = "relaunch"

    [[resume.rule]]
    match = ["ssh", "*"]
    action = "relaunch"

    [[resume.rule]]
    match = ["psql", "*"]
    action = "never"
    ```

  - rule changes apply at the next recovery, like other core settings
- safety
  - relaunch only the exact recorded argv in the recorded folder
  - no rule matches by default; the user opts in per command
  - the existing rapid-loss guard applies unchanged
  - do not store argv that carries values looking like secrets; fall back to a shell and say why
- size: medium. new config section, a matcher, capture of the command line, tests beside the existing resume tests

## 2. a trust step for reported resumes

- today a report is authenticated (it came from a program in that terminal) but nothing found lets the user say which commands may relaunch
- add `allow` and `deny` rules in the same `[[resume.rule]]` table, checked before any launch
- default: allow reported resumes, as now, so behavior does not change for current users
- add a per-machine switch: on a remote machine, wait for the user instead of relaunching
  - needs a "pending resume" state a client can show and confirm
- size: small to medium

## 3. built-in rules for agents

- rex ships rules for claude, codex, copilot, crush, gemini, opencode and pi, though only two report today
- options
  1. small wrapper scripts or hooks that make each agent send `OSC 7577` with its own resume command (for claude code: a hook that reports `claude --resume <id>`)
  2. detect rules that relaunch the agent with a "continue last session" flag
- recommend 1 where the agent exposes a session id, 2 otherwise
- these can ship outside core, as templates or an install command, which keeps core free of agent brands (its readme says it does not recognize them)
- size: small per agent

## 4. saved screens on by default

- `restore_screen` exists and defaults to false
- cheapest path: the dactyl setup writes `restore_screen = true`; no code change
- upstream ask: make it the default, or let a client request it per terminal
- check first: how large saved screens get and whether `history_mb` bounds them

## 5. client permissions

neither rex parity nor a quick change, but needed for the phone and for extensions.

- today any process running as the user can drive core
- proposal
  - scoped tokens issued by core: read status, read output, send input, run commands, per machine or per terminal
  - unscoped access stays the default for the local socket, so current clients keep working
  - a token is required on any network path
- read `network/` first: it already has device membership, invites and an end-to-end encrypted transport, and may cover part of this
- size: large. propose upstream before writing code

## 6. signed updates

- today: sha-256 from the same release service, no separate signature on the manifest
- if dactyl ships its own builds, sign the manifest with a key held offline and verify it in the updater
- size: small

## 7. session history

added after reading superlogical's vision page (see [06-vision-alignment.md](06-vision-alignment.md)).

- a durable record per session: what ran, in which folder, on which machine, when it started and ended, exit status, and status changes
- readable through the api and shown in the window
- stored locally in the state directory, with a size or age limit in config
- commands may carry secrets, so the same rule as resume applies: do not store argv that looks like it holds one
- check first what `events.rs` and `notes.rs` already keep
- size: medium

## 8. audit log and session sharing

- with scoped tokens (item 5) in place, record each api call with the token that made it
- a share token grants one session, read-only or read-write, with an expiry
- transport: core's existing encrypted network module, after reading it
- size: large; depends on item 5

## not proposed

- restoring a program's environment: rex does not either, and it risks writing secrets to disk
- guessing status from screen text: core's stated position is to store what programs report. any fallback belongs in a client or a wrapper.

## checks before starting

- does `foreground.rs` already give the command line of the running program
- do reported resumes work for terminals not started with `--keep`, or only kept ones
- what happens to a pending resume when no client is attached
- how big saved screens are with `restore_screen = true` and 20 terminals
