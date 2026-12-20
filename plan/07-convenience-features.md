# rex convenience features

_everything rex clients do beyond sessions and resume, and how dactyl gets each one_

added 2026-12-17 at the owner's request: all of them are in scope.

## source and limits

- the list comes from the readme and product notes of rex-rune (https://github.com/shuv1337/rex-rune), an unofficial linux client for rex, read 2026-12-17
- rex-rune tracks the official clients feature by feature, and names the rex server api revision each feature needs
- items rex-rune marks as its own linux prototypes are labelled "rex-rune only"
- no official rex client was used to confirm any of this
- "herdr today" comes from the herdr-core and herdr-app readmes; "not checked" means the code was not read for it
- sizes are guesses

## where each piece goes

- core: needs the server to know or do something
- app: a mod, layout or setting in herdr-app
- both: core reports, app shows

## 1. ports and forwarding

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| list listening ports | shows tcp listeners in the current session; the focused pane's first | not checked | both | medium |
| copy bind address | enter copies it | none | app | small |
| open a port | opens a local port in the browser | none | app | small |
| forward a remote port | starts an ssh forward for a `127.0.0.1` or `0.0.0.0` listener on an ssh machine, then opens the local address | machines use ssh; no forward command found | both | medium |
| managed forwards | lists active forwards per machine, with stop | none | both | small |
| copy an `ssh -L` command | for people who want to run it themselves | none | app | small |

- default local bind is `127.0.0.1`; binding wider is an explicit choice with a warning
- forwards end when the machine disconnects and are listed as ended, not silently dropped

## 2. files and paths

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| upload | drop or paste files onto a pane to send them to that terminal's machine | not checked | both | medium |
| download | save a file from the terminal's machine, with progress | not checked | both | medium |
| insert path | browse the terminal's machine and paste a quoted path | none | both | medium |
| go to directory | same picker, pastes `cd <path>` without pressing enter | none | both | small after insert path |
| recent paths | recently used paths in the picker | none | app | small |

- a download is never overwritten, opened, run or made executable by the client
- partial downloads are cleaned up on failure
- upload asks before sending to a remote machine the first time

## 3. links

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| web links | ctrl+click opens http, https, ftp and mailto with a tooltip showing the target | app has ctrl+click on terminal addresses; web links not checked | app | small |
| session links | `rex://session` links open a session or tab | terminal addresses such as `t7` and `vps/t7` exist | both | small |
| app links (rex-rune only) | links such as `ssh://user@host`, with ask first, always, or never | none | app | small |
| local file links (rex-rune only) | ctrl+click an absolute path to review and open it, local machine only | none | app | medium |
| `open` from a remote session | a command on the remote machine opens a web link on the local one, off by default | none | both | medium |

- a link printed by a remote program is untrusted: show the real destination before opening anything that is not a web page
- never hand a dactyl session link printed in a terminal to the desktop

## 4. closing and undo

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| close confirmation | always, never, or only if a program is running | closing a pane or tab ends its terminals; confirmation not checked | app | small |
| undo close | closed panes, tabs and sessions keep running for a set time and can be restored | none found | core | medium |
| undo time limit | off, 30 seconds, 1, 2 or 5 minutes | none | core config, app setting | small |

- the confirmation names what will end and defaults to keep running

## 5. navigation

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| session switcher | searchable list on one key | command palette exists; switcher planned as a mod (03) | app | planned |
| abbreviation search | `splr` finds "split right", with matched letters lit | not checked | app | small |
| back and forward | history across panes, tabs and sessions, kept by the server | none found | both | medium |
| go to tab by number | optional tab numbers | not checked | app | small |
| move tab to another session | previous or next session on the same machine | not checked | both | small |
| prompt navigation | jump between shell prompt marks without sending input | not checked | app | small |
| terminal search | search screen and scrollback | not checked | app | small |
| window title | `<tab> - <session> . <machine>` | not checked | app | small |

## 6. panes and tabs

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| splits | right, left, down, up or best fit | splits exist | - | have |
| resize, balance, zoom, swap | pane layout commands | not checked | app | small each |
| move pane to a tab | | not checked | app | small |
| rename pane, copy pane id | | terminals have addresses | app | small |
| focus by direction | | not checked | app | small |
| floating layers | floating panes that can be dragged and resized | layouts have "floating blocks"; a worker opens in "peek" | app | check |
| tab rename, mute, reorder, close others | | name a space or tab exists; rest not checked | app | small each |
| generated titles | tab titles from the running program and directory | an unnamed space follows its first terminal's folder | app | small |
| program icons | icon per running program on tabs and pane headers | not checked | app | medium (icon set) |
| pane header options | placement, fading, inactive pane fading, outline | layout options and pane frames exist | app | small |
| focus follows mouse | | not checked | app | small |

## 7. activity, notifications, sounds

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| status from programs | `OSC 7501` | implemented in core | - | have |
| progress | `OSC 9;4` draws progress | core stores progress 0 to 100 | app | small |
| unseen bell | terminal bell marks a tab | not checked | both | small |
| activity grouping | by priority or by session, with filters and ages | agents sidebar; grouping planned as a mod (03) | app | planned |
| activity chip | count of things needing attention in the toolbar | none | app | small |
| desktop notifications | from status changes and from programs (`OSC 9`, `OSC 777`) | app has sounds in settings; notifications not checked | app | medium |
| sounds | optional, off by default, per kind | settings include sounds | app | check |
| tab mute | silence one tab | not checked | app | small |
| quiet when focused | no alert for the tab the user is looking at; windows coordinate | not checked | app | small |

## 8. machines and server

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| saved machines | unix socket, https/wss, ssh | ssh machines; `hc connect` over stdio | - | have (ssh) |
| start a personal server over ssh | one confirmed start when none is running | machine install copies core and restarts it | - | have |
| host key check | unfamiliar fingerprint shown for confirmation; changed key refused | ssh handles host keys | - | have |
| tailnet discovery | lists tailscale machines | none found | app | medium |
| server facts and controls | version, uptime, confirmed stop server | `hc server restart`, `hc update` | app | small |
| pair device | qr dialog for a phone | core has invites in `network/`; not read | both | phase 5 |
| ssh agent and socket tunnels | per-session tunnels | not checked | core | later |

## 9. keyboard and scripting

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| rebindable shortcuts | layered keymaps, recording in settings | `keys.json`, palette shows every command and key | - | have |
| modes and key sequences | host-defined modes, shown in a chip | not checked | app | medium |
| custom actions | lua on the server | javascript mods in the app, templates in core | - | have (different model) |
| script prompts | a script can ask the user a question in a protected dialog | not checked | both | medium |
| remote control | clients on a machine can change the view, off by default | app has a local control socket for agents | - | have (local) |

## 10. terminal and look

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| ghostty emulation | | ghostty in app and core | - | have |
| selection | word and line, drag autoscroll, copy on select, `OSC 52` copy that never answers reads | select-all exists; rest not checked | app | check |
| kitty graphics | static images | core passes images to viewers | - | check |
| themes | built-in palettes, custom files, ghostty and iterm themes, match system appearance | themes and settings for colors | app | small (importers) |
| fonts | picker, fallbacks, weights, ligatures, live change | settings for fonts, line height, cell width | app | check |
| layout options | zoom, padding, density, animation style, reduced motion | layouts carry these | app | check |
| linux window buttons | follow the desktop's button layout; rounded corners | not checked | app | small |

## 11. integrations and upkeep

| feature | what rex does | herdr today | where | size |
|---|---|---|---|---|
| agent hooks | skill and hooks for claude code, codex, opencode, pi | `hc --skill`, `herdr-app --skill` | core wrappers (02, item 3) | planned |
| resume view | lists resume records per pane with trust reasons, never the arguments | none | app | small, after 02 items 1 and 2 |
| signed updates | signed update checks | checksum only | 02, item 6 | planned |
| copy debug info | omits machine names, addresses and ids | not checked | app | small |
| settings search | | not checked | app | small |

## safety rules carried over from rex-rune

these are worth adopting as written:

- attaching never starts, stops or reconfigures a server, and never creates or destroys a session
- failed input pauses and is never replayed
- anything arriving from a remote machine (files, links, prompts) is untrusted until the user confirms it
- destructive questions default to the safe answer

## order

1. ports and forwarding (section 1)
2. upload, download and the path picker (section 2)
3. close confirmation and undo close (section 4)
4. notifications, bell, activity chip, tab mute (section 7)
5. navigation: back and forward, prompt jumps, search, abbreviation search (section 5)
6. links (section 3)
7. program icons and pane and tab commands (section 6)
8. theme importers, tailnet discovery, key modes, script prompts (sections 8 to 10)

## before starting

- one pass through herdr-app's command reference (`docs/commands.md`) and mod guide to turn every "not checked" above into have or missing; many of these may already exist
- check what herdr-core reports about a terminal's processes, since ports, close confirmation and program icons all need it
- program icons need a licensed icon set; rex's set is superlogical's artwork and is not free to reuse
