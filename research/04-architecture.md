# architecture, performance, security

_the technical plan, written 2026-12-17_

the plan was first drawn for our own server (`dactyld`). the base decision in [03-rex-vs-herdr.md](03-rex-vs-herdr.md) now points at `herdr-core`. the targets and security choices below hold either way; where a choice depends on the base, it says so.

none of the numbers are measurements of rex or herdr. they are proposed targets.

## shape

- one server process owns every pty, the terminal state, scrollback, sessions, resume rules and status
  - `herdr-core` if the spike passes, our own rust server otherwise
  - runs as a systemd user service, so closing the app kills nothing
- thin clients draw and send input: linux desktop, macos, ios
- a shared rust core in each client: protocol, session and status models
- extensions run out of process

## targets

| goal | target | measured by |
|---|---|---|
| reattach after closing the window | under 100 ms to first full frame | client start to first paint |
| server restart with 20 panes | under 1 s to usable, programs relaunching in the background | scripted restart test |
| keypress to glyph, local | under 10 ms added | loopback pty latency test |
| idle | under 1% cpu, under 150 mb for 20 panes of 10,000 lines | soak test in ci |
| phone on a poor connection | usable at 300 ms round trip | network shaping in tests |

## performance choices

- snapshot on attach, then row-level damage; never resend a whole screen
- batch pty output per frame (about 8 ms)
- scrollback in an in-memory ring buffer, written to disk in compressed chunks in the background
- on restart, load the visible screen first and older lines on demand
- persist layout and each pane's command and folder on every change (sqlite in wal mode if it is our server)
- run resume rules after the ui is usable, a few panes at a time
- status from osc sequences where programs send them, with a per-agent fallback matcher
- benchmarks in ci for each target; a regression over 10% fails the build

## security choices

- local
  - socket in `$XDG_RUNTIME_DIR`, mode 0600, peer credentials checked on connect
- remote machines
  - reuse ssh: server on the remote, client tunnels the socket through the user's ssh config
  - no new listening port and no new credentials
- phone
  - pairing by qr code carrying a one-time secret
  - then mutual keys and end-to-end encryption (noise protocol)
  - a relay, if needed for reachability, sees only ciphertext
  - paired devices are listed and revocable in settings
- permission prompts answered from the phone
  - show the exact command and the machine
  - "yes" is a signed reply bound to that one prompt, so a replay cannot approve another command
- extensions
  - declared permissions: read status, read pane output, send input, open panels
  - "send input" and "read output" are per-session grants the user approves
  - separate processes, no access to the server's keys
  - on `herdr-core` this has to wrap or replace herdr's unsandboxed plugins
- resume rules
  - relaunch only the recorded command in the recorded folder
  - never relaunch on a remote machine without the settings toggle
  - values that look like secrets are not written to disk (rex's docs warn that its saved commands can hold a secret)
- escape sequences
  - clipboard write, title and hyperlink sequences are filtered or gated per session, since agent output is untrusted text
- supply chain
  - `cargo deny` and `cargo audit` in ci, pinned dependencies, signed releases

## terminal emulation (only if we own the server)

- first choice: libghostty's vt core
- not verified: how stable its c api is
- fallbacks: `alacritty_terminal` or `vt100`

## milestones

1. spikes: herdr reopen profiling, snapshot-on-attach check, one resume rule, gtk shell with a terminal view
2. server work: resume rules, screen history, attach path (or our own server if the spike fails)
3. linux client: window, panes, tabs, studio sidebar, status indicators
4. resume: rules engine and the settings page
5. remote machines over ssh, device switcher
6. macos client, then ios: pairing, encrypted transport, studio, activity, terminal with permission buttons
7. extensions: permission model, command palette entries, one reference extension (git changes)
8. hardening: fuzz the protocol and the escape-sequence filter, security review, packaging

## risks

- the spike fails and we take on a full server
- phone reachability without a relay is hard on home networks; a relay is a service to run
- agent status detection breaks when an agent changes its output
- upstream declines our changes and we carry a fork
