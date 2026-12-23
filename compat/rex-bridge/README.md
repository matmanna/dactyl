# rex bridge

_terminals from a Rex server, shown in Dactyl panes_

`dactyl-rex` is a small client for Rex's server api. it runs inside a Dactyl terminal and puts one Rex terminal on it, so a machine that runs Rex's server (a mac, for one) shows up in Dactyl without dactyl-core on it. python 3, standard library only.

## what it does

- `dactyl-rex ls -S SERVER`: the sessions, windows and terminals on a Rex server
- `dactyl-rex attach -S SERVER BLOCK`: puts this terminal on one Rex terminal
  - draws the screen and scrollback, then follows the live output
  - sends what you type, and this terminal's size
  - `--watch` shows it without typing or resizing
- `dactyl-rex open -S SERVER [SESSION]`: starts one Dactyl terminal per Rex terminal, each running `attach`, and gives each a tab in the open Dactyl window
  - names them `rex-<session>-<block>` and labels them `rex.server`, `rex.session`, `rex.window`, `rex.block`
  - `--dry-run` prints the `dcore run` commands and runs none

## reaching a server

- `-S unix:///path/to/server.sock`: a server on this machine
- `-S ssh://[user@]host[:port]` or `-S host`: runs `ssh host rex __internal dial-stdio`, the same relay Rex's own cli uses
  - uses your ssh keys, agent and `~/.ssh/config`; it does not answer password prompts
  - `--rex PATH` when `rex` is not on the remote `PATH` for non-interactive ssh
- with no `-S`: `$DACTYL_REX_SERVER`, then `$REX_SERVER`, then the local socket
- it needs nothing from Superlogical's services

## what does not map one to one

| Rex | Dactyl | what the bridge does |
| --- | --- | --- |
| session -> windows -> blocks, layout held by the server | terminals in dactyl-core, layout held by the window | one Dactyl terminal per Rex terminal. splits and their sizes are not copied |
| floating layers, zoomed and detached blocks | none | listed as terminals; `ls` marks floating ones |
| a block has one owner, and the owner sets its size | every viewer has its own size | `attach` takes ownership, so a Rex app showing the same terminal is resized to this pane |
| the stream opens with a snapshot in Ghostty's binary format | any terminal | the snapshot is skipped and the screen is redrawn from `terminal.format` as escape sequences. output in between can be drawn twice |
| input is a JSON string | raw bytes | typed bytes are decoded as UTF-8. legacy mouse reports that are not UTF-8 are lost |
| blocks with no terminal (files, onboarding, tunnels) | none | skipped, and `open` says which |
| custom (plugin) blocks with a terminal, from api revision 57 | a terminal | shown. typed text goes to the block's `input` method through `block.method`, one call at a time. mouse reports and most function keys are passed as text |
| program status, resume records, ports, titles from the server | `OSC 7501`, `OSC 7577` read by dactyl-core | not carried: the Dactyl pane shows the bridge, not the agent's state |
| new terminals, closes and renames on the Rex side | none | not followed. run `open` again |
| lua actions, keymaps, the command palette, pairing, tailscale | Dactyl's own | not used |
| reconnect tokens and stream resume | none | not used: a dropped connection ends `attach` |

## what was checked

against a throwaway Rex 1.0.1 server (api revision 31) on linux, in an isolated folder:

- `ls` over the unix socket, and over a stand-in `ssh` that runs `rex __internal dial-stdio` locally
- `attach` in a test pty: the earlier screen is drawn, a typed command runs, `tput cols` and `tput lines` report the pty's size and follow a resize, UTF-8 input arrives, and the snapshot and Rex's own messages do not reach the screen
- `open --dry-run` prints the expected `dcore run` line

`ls`, `open --dry-run` and `attach` were run again against a 1.0.1 server after the revision 57 changes.

`python3 test.py` runs `ls`, `open --dry-run` and `attach` against a fake server that reports revision 31 or 57.

revision 57:

- the bridge asks for 57 and uses whatever the server answers. a 1.0.1 server answered 31
- plugin blocks are recognised by `terminal` in their flavor's `ui` list from `block_creator.list`, and reached with `block.method`
- sources: rex server 1.0.1's `rex api describe block.method`, and https://github.com/devlead/Devlead.Rex.Client/pull/22
- never run against a 1.1 server. not confirmed: `data.connect` on a plugin block's `terminal`, `resize` on a plugin block, and blocks on another host

`ls`, `open` and typing were run over openssh against a 1.0.1 server in a separate sandbox, from a Dactyl window on a hidden display.

not checked: a second physical machine, a mac, a real Rex server above revision 31, a full-screen program such as vim, a long scrollback.

## where the protocol comes from

Rex's server documents its own api: `rex api list`, `rex api describe <method>`, and `GET /llms.txt` on its socket. the bridge was written from those. it holds no code from Rex or from other Rex clients.
