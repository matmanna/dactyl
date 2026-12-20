# v1: linux client and control bridge

_scope, order and gates for the first shippable dactyl release: the linux desktop client and the MCP control bridge for external bots; android follows later_

written 2026-12-18, from the dactyl paper file (`01MA2YBP7AAYSGJ4DGASZQHSNN`), `research/`, `plan/`, the local herdr-app/herdr-core setup and the owner decisions recorded below.

owner decisions, 2026-12-18:
- linux client is first. **do not start on android yet**; the android plan and phone mockups remain for the follow-on.
- glass is deferred; opaque dark v1.
- monorepo; MIT licence; name Dactyl, binary `dactyl`, Android application id `dev.matmanna.dactyl`, minSdk 26, Linux packages tarball + AppImage first, Android GitHub Releases later.
- Paper **live tokens** are canonical, not the style-guide artboard values; mapping confirmed (`well` = terminal/sidebar, `menu` = popovers/selected rows, `failed #F2615A` pending live token).
- v1 app icon is **"Both wings, simple gradient"** (`assets/app-icon.svg`, paper node `a2VS`).
- linux client: fork-ready `herdr-app` distribution (accepted "if it makes sense" — phase 0 gates).
- v1 notifications: in-app activity count + local Blocked notification; **light theme is not in v1** (dark-only mockups; light tokens later).
- v1 also includes a **control bridge/MCP** for external assistants (Claude Duet, Grok bot, dots, muse/ChatGPT etc.) to read and write Dactyl terminals and agents: **read+write**, working through the same transport as **herdr-mobile** (kept compatible until Dactyl has its own mobile app); the MCP is a read+write grant of one app (muse/chatgpt) at a time, per app permissions.

the base decision (build on `herdr-core`) and the phase 0 gate in `03-rex-vs-herdr.md` and `04-sequence.md` still stand.

## what v1 is

- **linux desktop client**: the dactyl window on a `herdr-core` server, delivered as a dactyl distribution of `herdr-app` (layout, theme, mods, first-run defaults, packaging) with a fork-ready path if the mod API blocks long-term features.
- **control bridge**: a local `dactyl-mcp` MCP server over herdr-core, an outbound `dactyl-bridge` runner, and a remote MCP relay with OAuth so cloud assistants (Claude Duet, Grok bot, dots, custom connectors) can drive terminals and agents without an inbound port.
- **server**: `herdr-core`, plus the minimum changes v1 needs: saved screens on by default, resume rules and trust rules, and scoped tokens for bots/clients.
- **one vocabulary**: Studio, Activity, Blocked, Working, Done, Failed, Resuming, Offline, session, machine, project, and the same role tokens everywhere.

exit criteria for v1 are in [acceptance](#acceptance-criteria-for-v1).

## what v1 is not

- no android app yet (planned follow-on; see the M3/M4 notes kept for later), no macos, ios or web client.
- no glass in v1; keep tokens/roles and layout structure ready, ship glass after v1.
- no session sharing, extension permission model, session history/audit log beyond the bridge's call log, or the convenience list in `07-convenience-features.md`.
- light theme is not in v1 (dark-only mockups; define light tokens later). Notifications in v1: in-app activity count + local Blocked notification.

## design system from the paper file

active paper file: `01MA2YBP7AAYSGJ4DGASZQHSNN` "Dactyl", page `Pa1` (13 artboards, 2640 nodes, no components, 23 live tokens, one page). the duplicate `01MA2W46YFGWXXMQP18RW7AA1X` is archived; do not edit it. `DESIGN.md` and `.impeccable/design.json` now capture the system; reference PNGs in `assets/reference/`; icon candidates in `assets/logo-candidates/`.

### artboards

| artboard | size | state |
|---|---|---|
| Desktop workspace | 1440×900 | current |
| Desktop workspace, Linux glass | 1440×900 | current; glass deferred |
| Desktop command palette | 1440×900 | current |
| Desktop device switcher | 1440×900 | stale: predates deploys group and Vercel pane |
| Desktop sidebar activity | 1440×900 | stale: predates deploys group and Vercel pane |
| Desktop settings (Resume) | 1440×900 | current |
| Phone activity / studio / terminal (+ glass) | 390×844 | for the later android follow-on; iOS chrome in mockups |
| Style guide | 1440×1983 | visual reference; older values than live tokens |
| Logo silhouettes / shading | 1440×2720 / 2426 | candidates; v1 icon chosen |

### live tokens (canonical)

from the Paper token list (2026-12-18):

| token | value | role in DESIGN.md |
|---|---|---|
| `--color-window` | `#1E1F23` | window ground |
| `--color-well` | `#17181B` | recessed surfaces: terminal panes, sidebar/settings rail (mapping pending confirmation) |
| `--color-menu` | `#2A2C31` | popovers, menus, raised surfaces, selected rows (mapping pending) |
| `--color-hairline` | `#34363C` | 1px borders and dividers |
| `--color-ink` | `#ECEDEF` | primary text |
| `--color-ink-2` | `#A4A7AE` | paths, secondary metadata |
| `--color-ink-3` | `#8A8E96` | tertiary detail, placeholders |
| `--color-select` | `#2F6FD6` | selection and primary actions only |
| `--color-needs` | `#FF7A59` | blocked / needs you |
| `--color-done` | `#6FCF97` | done |
| `--font-ui` / `--font-term` | Inter / JetBrains Mono | UI / terminal only |
| `--text-small/body/lead/title` | 12 / 13 / 15 / 17px | type scale |
| `--spacing-1..6` | 4 / 8 / 12 / 16 / 24px | spacing rhythm |
| `--radius-control` / `--radius-menu` | 8px / 12px | control / menu radii |

`failed #F2615A` (research/05) is used on status indicators but is not yet in the live tokens; add it or confirm its replacement. The style guide artboard's older values (`#17181C`, `#1B1C21`, `#0F1013`, `#2B2D33`, `#26282D`, 28/20px type) are reference only.

### status indicators

Working (three dots, brightness steps), Blocked (`needs` dot), Done (`done` check), Failed (`failed` x), Resuming (teal spinner/ring), Offline (gray dot).

### icon and assets

- v1 app icon: **Both wings, simple gradient** (`assets/app-icon.svg`, copied from `assets/logo-candidates/both-wings-simple.svg`, paper node `a2VS`, 64 viewBox).
- still to export: Linux hicolor sizes 16–512, flat one-color variants, Android adaptive/mono/notification marks (later), UI glyph set, licensed service icons (the style-guide 13 marks are placeholders), font files and licences.
- open logo polish from `research/06`: head size, far-wing fingers at 32px, crest reading as dolphin; keep provenance for every shipping raster (`assets/README.md`).

## architecture

```
 linux desktop client (herdr-app + dactyl layout/theme/mods)
        │ unix socket, $XDG_RUNTIME_DIR, mode 0600
        ▼
 herdr-core  ── holders own ptys, ghostty vt, OSC 7577 resume, OSC 7501 status, ssh machines
        │ local socket / JSON-RPC schema
        ├── dactyl-mcp (local MCP stdio + local HTTP)
        │        ▲
        │   dactyl-bridge runner ── outbound WS/bearer ──▶ dactyl-relay (remote MCP + OAuth) ◀── Claude Duet / Grok bot / dots / any MCP client
        ▼
 (later) android app ── dactyl-client-core (Rust/UniFFI) ── core network/
```

- **server**: `herdr-core` unmodified where possible; core changes go upstream first, fork only what upstream declines.
- **linux client**: `herdr-app` (gpui + ghostty + quickjs mods) with a `dactyl` layout/theme, mods for Studio/Activity/device switcher/status/palette entries, a Resume settings page, first-run setup and packaging. The local mod guide confirms mods can draw grouped rows, custom title bars/window controls, overlays/windows/dialogs/popups, palette entries, native animations, drag sources/drop targets and mouse-drag tracking; layouts support resizable panes, pane drag (grip, center swap, edge drop), floating blocks that drag/snap/remember spots, peek drawers and window drag. Limits: no HTML/CSS/webview; mods can't draw outside a block except overlays; can't change terminal text rendering; mods are unsandboxed; gpui draws its own controls (no native GTK/libadwaita); glass/custom shaders and deeper layout primitives need a herdr-app fork or upstream change. **D1 decision**: stay fork-ready — keep dactyl layout/theme/mods in the dactyl repo, pin versions, prototype drag/floating in phase 0, fork herdr-app (still gpui) if the mod API blocks a shipped requirement; do not rewrite in GTK unless gpui itself fails.
- **control bridge (dactyl mcp)**: see [control bridge](#control-bridge-dactyl-mcp-for-bots). Reuses the herdr-mobile remote transport and grants one external app (muse/chatgpt/Claude Duet/Grok/dots) read+write access per grant.
- **android (later)**: native kotlin + jetpack compose + Rust core via UniFFI/JNI, using the same role tokens and vocabulary; not started yet.
- **security for v1**:
  - local socket stays user-private; any network path requires a scoped token.
  - pairing/bot tokens are scoped, listed and revocable; a bot yes to a permission prompt must be bound to that prompt and shown/confirmed in Dactyl; never auto-approve from untrusted input.
  - do not store argv that looks like a secret; telemetry off by default.

## control bridge (dactyl mcp for bots)

goal: let external assistants (Claude Duet, Grok bot, dots, muse/ChatGPT and any MCP client) **read and write** Dactyl terminals and agents. It is a per-app grant: one MCP registration gives one app read+write permissions (scoped, revocable, audited), not a global all-or-nothing switch.

shape (owner decisions, 2026-12-18):
- **transport via herdr-mobile**: the bridge works through the same means as **herdr-mobile**, and stays compatible with it until Dactyl has its own mobile app. herdr-mobile is the reference mobile/remote client for herdr-core's network path; the bridge exposes an MCP endpoint over that same pairing/token/transport layer rather than inventing a second remote path. No inbound port on the desktop; outbound connections/relay as herdr-mobile does. If the herdr-mobile protocol is not published/inspectable in phase 0, mirror its pairing/auth/transport and keep the wire shape compatible; revisit when Dactyl's own mobile app replaces it.
- **`dactyl-mcp`** — MCP server (local stdio + streamable HTTP, and remote through the herdr-mobile transport/relay) with read+write tools over herdr-core:
  - read: `list_machines`, `list_spaces`, `list_tabs`, `list_terminals`, `list_agents`, `get_terminal`, `read_output`, `bridge_status`, `read_messages`, `list_jobs`/`get_job`
  - write: `start_session`/`start_terminal` (machine, folder, command or agent), `send_message`/`send_text`, `send_keys`, `wait_terminal`/`wait_for_status`, `interrupt`, `open_in_window`/`focus_session`, `end_session`/`kill_terminal`, `cancel_job`, `send_job`
  - reports: `post_report`, `read_reports`
- **per-app grants**: each connected app (muse/chatgpt/Claude Duet/Grok/dots) has its own grant/token (issue, list, revoke, scope), bound to the herdr-mobile-compatible auth path. Read+write is the granted capability level in v1; work-mode/approval still surfaces in Dactyl where a command needs a human (permission prompts can be shown/answered by a human, or by the app only under an explicit approve scope with a signed reply bound to that prompt).
- **Dactyl UI**: "Connect an app" / "Connect a bot" in the command palette and a settings page (not in the mockups; same vocabulary/controls) showing connector URL, connected apps, per-app grants/scopes, status, revoke and kill switch; a bot inbox/notification for messages and approval requests.
- **security defaults**: each app token scoped and revocable; audit log of every tool call with app identity; per-workspace allowlists; deny lists; rate limits; idempotency/repeat guards; one-file kill switch `~/.config/dactyl/bridge.OFF`; treat bot/email content as untrusted (approval prompts default to safe answer; canary tests). Read+write means an app can drive terminals — keep token handling out of logs and prompts, and require explicit user grant/approval for each app.
- **v1 scope**: local + herdr-mobile-transport MCP server, the read+write tool list, per-app grant lifecycle, Connect-an-app UI, audit/kill switch, docs, and verification with one real MCP client (Claude Duet/Grok/dots/muse) plus local Claude Code. Vendor-specific channel adapters (e.g. a live Claude Code window answering a bot first) are follow-on.
- **not v1**: bot push-wake, arbitrary file editing UI beyond terminal tools, every vendor's custom integration, a new independent remote transport separate from herdr-mobile.
- **gates**: scoped tokens in core, herdr-mobile transport compatibility, OAuth/MCP connector flow, audit/kill switch.

## phase 0: gates (timeboxed)

start no feature work until these are answered in writing:

from `03`/`04`/`03-herdr-app` (several now answered by the local guide):
- `herdr-app` runs on linux; reopen is fast.
- a throwaway mod draws grouped rows with status; a layout swaps the stock sidebar for it; mods receive status and machine events; menus anchor to the top bar (guide says yes; prototype still required).
- layout/theme file format covers sidebar width, pane headers, rounded panes, active tab pill, window controls (confirmed in guide).
- prototype **drag/floating**: pane drag/resize, floating block drag/snap/peek, custom drag tracking with `on_window_mouse_move`; note any long-term QoL feature that would need a fork.
- read `foreground.rs`, `capability.rs`, `policy.rs`; confirm what `events.rs`/`notes.rs` keep.
- a kept terminal reporting `OSC 7577` returns after core restart; `restore_screen = true` with 20 terminals and state size acceptable.
- open upstream discussions for resume rules and scoped tokens.

bridge (now in v1):
- `hc schema` and events map to the MCP tool list above; confirm terminal `attach` stream supports first paint + live bytes for `read_output`/`wait_terminal`.
- locate/read the **herdr-mobile** transport/protocol and confirm the bridge can reuse it (or mirror it compatibly until Dactyl's own mobile app exists); no local checkout was found on 2026-12-18 and `hc schema` has no device/token methods yet.
- test the MCP connector path with a real external client (Claude Duet/Grok/dots/muse or generic MCP client); confirm generic MCP without vendor changes.
- define per-app grant/token granularity, read+write scopes and audit storage with herdr-core.

android is deferred; its checks (network module, toolchain, QR pair prototype) wait until the follow-on starts.

exit: written go/no-go on D1 (fork-ready herdr-app distribution), bridge feasibility/security model, and the phase 0 findings.

## milestones

sizes are guesses; tracks overlap.

### M0 — foundations and assets (done in part)
- settled: monorepo (`git init` done in `/home/matmanna/projects/dactyl`), MIT `LICENSE`, design system (`DESIGN.md`, `.impeccable/design.json`), reference PNGs, icon candidates, v1 icon `assets/app-icon.svg`, decisions D3/D4/D5/D6/D7/D8/D10 recorded.
- next M0: pin repo layout (`clients/linux`, `crates/`, `services/`, `packaging/`), export UI glyphs/font files and Linux icon sizes, write `assets/README` provenance for shipping rasters.
- no android toolchain work yet (owner: don't start on android).

### M1 — core baseline and bot access (about 2–3 weeks)
- setup writes `restore_screen = true` and telemetry off; confirm state size bound.
- resume rules for non-reporting programs (detect rules in `config.toml`), trust/allow/deny rules, "ask before relaunch on a remote machine" with pending-resume state; upstream PR first, small fork if declined.
- agent hook for claude code (and codex if cheap) reporting `OSC 7577`; ship outside core as wrapper/template.
- scoped tokens in core: read status, read output, send input, run commands, approve; per machine/session; token required on network path; issue/revoke; audit hook.
- config read/write for the Resume settings page.
- tests beside existing resume tests; benchmarks per `research/04`.
- exit: kill core with 20 panes incl. `npm run dev` and `claude`, layout/screens/programs return; tokenless/revoked clients refused.

### M2 — linux client v1 (about 2–3 weeks, after phase 0)
- dactyl layout + dactyl theme from Paper live tokens (opaque dark; confirmed role mapping; system dark/accent hooks where available; light theme is post-v1).
- Studio sidebar mod (machines, projects, session rows with icon/name/path/status, deploys group, footer), Activity sidebar mode (Blocked/Working/Done with age/detail), status indicators (Working dots, Blocked/Done/Failed labels, Resuming/Offline events), device switcher mod, command palette entries, Resume settings page.
- drag & tile behavior: use built-in pane drag/resize/floating where it fits; verify dragging tiles/floating panes feels right; add mod handlers if needed, or fork-ready note.
- first-run setup: install layout/theme/mods, write defaults, core user service, `dactyl` launcher, desktop entry, icons; packaging tarball + AppImage (Flatpak later).
- acceptance: v1 linux acceptance list below; opaque dark; no glass.

### M2b — control bridge (about 2–3 weeks, overlaps M2 after M1 tokens)
- `dactyl-mcp` MCP server (stdio + localhost HTTP + herdr-mobile-compatible remote path) with the read+write v1 tool list over herdr-core socket/schema; unit tests and a fake/real core.
- per-app grants and tokens (issue/list/revoke/scope) through the herdr-mobile-compatible auth; read+write capability per granted app; approval prompts surfaced in Dactyl; audit log; workspace allowlists; deny/approval policy; rate limits; idempotency; kill-switch file; prompt-injection guards.
- "Connect an app" palette entry + settings page (connector URL, connected apps, grants, status, revoke, kill switch); bot messages/inbox toasts.
- remote access path compatible with herdr-mobile (relay via herdr-mobile transport or the same relay mechanism; self-hosted/Cloudflare option as needed).
- docs and setup guide; verify one real external MCP client (Claude Duet/Grok/dots/muse) + local Claude Code session; canary security tests.
- exit: bridge acceptance list below.

### M3 / M4 — android follow-on (deferred, do not start yet)
- kept from the previous draft: `dactyl-client-core` Rust crate with UniFFI/JNI, QR pairing over core `network/`, Compose app (Studio/Activity/Machines/Terminal, permission Yes/No, key row, input bar, pairing, notifications), native Android design translated from the phone mockups and role tokens. Start only after the Linux v1 and bridge are usable and the owner says go.

### M5 — hardening and release (about 2 weeks)
- security review: pairing/bot secret lifetime, key storage, token scopes, approval signing, revocation, relay trust, escape-sequence/clipboard filtering, secret-looking argv, logs.
- tests/fuzzing: protocol and escape filter fuzz, unauthorized-client tests, reconnect/offline tests, bug-bash.
- CI: rust fmt/clippy/test, `cargo deny`, `cargo audit`; benchmark suite with 10% regression gate; linux layout/mod checks; signed release artifacts.
- release: Linux package + icons + desktop entry + first-run; provenance for rasters; docs (install, bots setup, resume, troubleshooting); alpha/beta channel.
- final design pass: icon at 16–512px, one icon set, placeholder service icons replaced or documented, DESIGN.md/design.json committed.

## acceptance criteria for v1

linux:
- close and reopen the window: first full frame under 100 ms.
- restart core with 20 panes: usable under 1 s, programs relaunch in background, few at a time.
- `npm run dev` and `claude` come back in their folders; a divider marks resume; `psql` stays closed (unsafe default); ssh remote asks per setting.
- saved screens on by default; 10,000 lines scrollback per pane; state within configured bound.
- local keypress adds under 10 ms; idle under 1% cpu and under 150 MB for 20 panes of 10,000 lines.
- Studio/Activity/status/switcher/palette/Resume settings match the designs and vocabulary; live tokens; telemetry off; no glass.

control bridge:
- an external MCP app connects through the herdr-mobile-compatible transport/MCP connector, is granted read+write as one app, lists machines/sessions/agents, starts a session, sends a message, reads output, opens/focuses the session in the Dactyl window, and ends it.
- each app has its own grant/token; revoking one app refuses it while others keep working; unauthorized/revoked tokens refused; kill-switch file stops new work; audit log records each call with app identity; no inbound port on the desktop.
- permission prompts from agents show in Dactyl; app approval is scoped/signed/bound and replay-refused; canary tests pass; local-only and herdr-mobile paths both work.

(later) android acceptance criteria remain as previously drafted; not required for v1 initial release.

## risks and fallbacks

| risk | fallback |
|---|---|
| mods cannot draw grouped sidebar rows or anchored menu | fork herdr-app for the window (still gpui), or gtk4 shell over core (costlier) |
| long-term QoL/drag tiles exceed mod/layout API | fork herdr-app with upstream PRs first; keep dactyl layout/theme/mods in own repo |
| gpui look on linux not accepted by owner | gtk4 + libadwaita shell, shared rust core |
| upstream declines resume rules / scoped tokens | small dactyl fork, rebased often |
| cloud MCP client has connector/OAuth limits | local-only MCP + documented connector bridge; test Claude Duet/Grok/dots/muse early |
| herdr-mobile transport compatibility / no local checkout | mirror its pairing/auth/transport iso-compatibly; revisit when Dactyl's own mobile app exists |
| per-app read+write grants misused | per-app revoke, audit log, kill switch, approval prompts in Dactyl, workspace allowlists, canary tests |
| prompt injection from bot/email content | read-only default, work opt-in, approvals, deny lists, kill switch, canary tests |
| core `network/` not usable for android later | minimal transport + tokens in core fork, or app-managed ssh tunnel, relay later |
| logo/asset polish not done | ship chosen `both-wings-simple` icon with provenance; polish before stable |

## decisions

settled (2026-12-18):
- D1: fork-ready `herdr-app` distribution accepted ("if it makes sense"); phase 0 proto gates it.
- D3 glass: deferred (opaque dark v1).
- D4 phone/Android: deferred; don't start yet; Android first when started (iOS later).
- D5 identity: Dactyl; binary `dactyl`; Android `dev.matmanna.dactyl`, minSdk 26; Linux tarball + AppImage first; Android GitHub Releases later.
- D6 icon: Both wings, simple gradient (`assets/app-icon.svg`); final logo polish later.
- D7 licence: MIT.
- D8 code home: monorepo in `/home/matmanna/projects/dactyl` (git initialised); clients/linux first, crates + services + packaging; forks only when upstream declines.
- D10 resume/telemetry: telemetry off; `restore_screen = true`; relaunch on; ask on remote on; no detect rules enabled by default, suggested rules in settings; claude hook reports `OSC 7577`.
- tokens: Paper live tokens canonical; role mapping confirmed (`well` = terminal/sidebar, `menu` = popovers/selected rows; `failed #F2615A` pending live token).
- D9: notifications in v1 (in-app activity count + local Blocked notification); light theme NOT in v1 (post-v1).
- control bridge: v1 read+write MCP, per-app grant (muse/chatgpt etc.), same transport as herdr-mobile, compatible until Dactyl's own mobile app exists.
- v1 scope: linux client + control bridge; android deferred.

still open / needs confirmation:
- D2 phone transport: wait on reading herdr-mobile/herdr-core `network/`; belongs to android follow-on but affects the bridge path.
- bridge implementation details: exact herdr-mobile protocol, relay/self-host choice, which app is the first integration test (Claude Duet, Grok bot, dots, muse/ChatGPT), approval UX details.

## next five actions

1. finish phase 0 gates (see list) and record D1/bridge go-no-go; no further owner confirmation needed for D1/D3/D9/tokens/bridge read+write.
2. finish phase 0 gate list: mod prototype (grouped sidebar + top-bar menu + drag/floating), core resume/screen checks, read `foreground.rs`/`capability.rs`/`policy.rs`, upstream issues.
3. export remaining assets (UI glyphs, font files, Linux icon sizes) and finish monorepo skeleton (`clients/linux`, `crates/`, `services/`, `packaging/`).
4. build dactyl layout/theme/mod prototype against the live tokens and compare to `assets/reference/` PNGs.
5. design and prototype `dactyl-mcp` against `hc schema`; test relay OAuth with a real MCP client; open upstream scoped-token issue.
