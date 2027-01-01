# rex bridge

_a Rex server's sessions in the Dactyl window_

`dactyl-rex` is a small client for Rex's server api. a machine that runs Rex's server shows up in Dactyl without dactyl-core on it. python 3, standard library only.

## connect from the window

- open the palette (`ctrl-shift-p`) and run "Connect to a Rex server", or open the session switcher in the top bar and pick the same row
- type an ssh host and press Enter, or click a host from your `~/.ssh/config`
- the popup shows connecting, connected, or why not: cannot log in, unknown or untrusted host, rex not found, server not running, cannot reach
- the same popup disconnects, reconnects and forgets a server
- servers are remembered by ssh target, in `~/.local/state/dactyl/rex`. no password or key is stored
- it never installs or starts a Rex server

## what you get

- each Rex session is a session in the sidebar, grouped under the server's name; the group's `+` makes a new one there
- each Rex window is a tab with its label; splits keep their shape and ratios
- each pane shows the program, folder, title, agent status and ports that the server reports
- changes on either side follow to the other
  - from the server: sessions, windows and splits that are created, closed, renamed, moved or resized
  - from Dactyl: new tabs and splits (a new shell is moved to the server once nothing runs in it), tab and session names, split sizes, swaps, closing. tabs into splits, panes into tabs of their own and both to another session of the server, see [moves](#moves)
- closing a pane ends that terminal in Rex. Dactyl asks first when a program is running in it, as for any other pane; settings > closing changes that
- disconnecting takes the panes out of the window and ends nothing on the server
- a dropped connection keeps the pane and its last screen, says so on the bottom row, and retries after 1, 2, 4, 8, 15 and then every 30 seconds. Enter retries now
- after a reconnect the screen and scrollback are drawn again from the server

## terminal size

- a Rex terminal has one size, set by the client that owns it
- a pane takes an unowned terminal once a window has shown it, so a tab you never opened resizes nothing
- while another client owns it, a pane asks for its size but does not take it
- typing into the pane, or focusing it when the program asks for focus reports, takes it

## hosts that a plugin registers

a plugin can add a machine (`rex hosts add NAME ssh://HOST`, `hosts.put`) and open a tab on it. what the machine has decides how the tab runs:

| on the machine | the tab is |
| --- | --- |
| dactyl-core | a terminal of that core, as for any machine Dactyl knows |
| a Rex server | a new terminal on that server, shown as a pane is here |
| neither | a plain ssh connection. its first line says so: "Plain ssh connection to HOST. Its programs end if the connection drops." |

- `rex hosts list` says which it is
- nothing is installed or started on the machine
- the tab is in the plugin's own session. the server is not listed in the sidebar unless you connect to it yourself
- its terminals are in one session on the server, named after the host and made when it is missing
- a dropped connection, or a machine that sleeps, keeps the tab and its last screen, and retries as above. `rex hosts check HOST` retries now
- when the server no longer has the terminal, as after a long sleep, the tab starts a new shell there and says so
- closing the tab ends its terminal, and the session on the server once that is empty. if the server cannot be reached then, the terminal stays there
- each such tab holds its own ssh connection
- with plain ssh, a dropped connection is made again in a new shell, and the tab says so

## how it runs

- one background process per server keeps the window and the server alike, and one per pane carries the terminal
- the server's process asks for all session layouts at once and attaches to no session. a pane attaches only to its own
- ssh runs as `ssh -T -o BatchMode=yes ... -- host 'sh -c ...' rex` and then `rex __internal dial-stdio` with `REX_AUTOSTART=0`
  - `PATH` also gets `~/.local/bin`, `/usr/local/bin` and `/opt/homebrew/bin`
- the server's process holds one ssh connection that panes share
  - a pane opens two ssh channels, and OpenSSH's default allows ten per connection
  - past that, ssh opens another connection for each channel
- a pane looks at the program, folder and ports every 1.5 seconds. once the server has sent an event about the program or its ports, that is every 15 seconds, after each such event, and 1.5 seconds after Enter
- a connection is closed when the server sends more than 8 MiB in one message, 16 KiB before the first message, or 1 MiB in one of the stream's own notes. rex 1.0.1 sends at most 1 MiB in a message
- it is also closed when 10,000 events, or 8 MiB of them, wait to be read. the pane connects again and reads everything anew
- a server that stops answering is given up on: after 60 seconds for the first reply, 30 seconds in which nothing arrives, or 120 seconds for one answer
- a server with no `ports` method is asked once per connection, and its panes list no ports
- a folder on an ssh server that also exists on this computer is shown with the server's name in front, `/box:/home/me`: the window starts shells and runs git in the folder it is given
- needs dactyl-core. a window on herdr-core is not supported
- `uninstall.sh` stops the background processes

## from a terminal

- `dactyl rex-server connect HOST`, `disconnect HOST`, `reconnect HOST`, `forget HOST`, `status`
- `dactyl rex-server ls -S SERVER`: the sessions, windows and terminals on a Rex server
- `dactyl rex-server attach -S SERVER BLOCK`: puts this terminal on one Rex terminal; `--watch` shows it without typing or resizing
- `dactyl rex-server open -S SERVER [SESSION]`: one Dactyl terminal per Rex terminal, each running `attach`, without following later changes
- `dactyl -S SERVER ls`, `send`, `capture`, `wait` and others run on the Rex server: [the list](../rex-cli/PARITY.md)
- `dactyl-rex` in this folder takes the same commands without `rex-server`
- `-S` takes a host's name from `dactyl hosts`, `unix:///path/to/server.sock`, `ssh://[user@]host[:port]` or a host name. without it: `$DACTYL_REX_SERVER`, `$REX_SERVER`, then the local socket
- `--rex PATH` when `rex` is somewhere else on the server

## moves

- `rexmove.py` has the window's moves and their undo, run as `dactyl-rex arrange`. each is one write, so a dropped connection took all of it or nothing, and after a drop the server is asked what it has
- a window to another session is `session.transfer_window`, a window into a split one `session.move_block` for each of its blocks
- Rex has no call that gives a block its own window. a new window opens with a stand-in, the block goes beside it, the stand-in closes
  - the stand-in is a `sleep` of 1 to 5 seconds, so it ends by itself if the connection drops. Dactyl never lists it. an open Rex window shows the new tab, under its final name, for the round trip before the block is in it
- a block is in no session for a moment while its window changes sessions. a pane asks for it again for up to a second, and the layout for about 0.2 seconds, before either takes it as closed. a program that ended closes its pane at once
- a pane that closes while its tab moves is left out, and the rest moves as a whole
- what a server has no call for is refused before anything changes. `moves` in the status file names what it can do

## what does not map

| Rex | what the bridge does |
| --- | --- |
| floating layers | shown beside the tiled panes |
| zoomed and detached blocks | zoom is not copied |
| blocks with no terminal (files, onboarding, tunnels) | left out |
| a session with no windows | not in the sidebar. it comes back to its place with its next window |
| reordering sessions from Dactyl | not carried |
| reopening a closed pane from Dactyl | not supported |
| a name cleared in Dactyl | the Rex name stays |
| the program's arguments | not reported by Rex: a script shows as its shell, and a pane with an agent report shows as that agent |
| the stream's Ghostty snapshot | skipped; the screen is redrawn from `terminal.format` |
| input | decoded as UTF-8. legacy mouse reports that are not UTF-8 are lost |
| resume records, lua actions, keymaps, pairing, tailscale | not used |
| reconnect tokens and stream resume | not used: a reconnect draws the screen again |
| ports | listed in the ports popup; forwarding needs a server that allows `ssh -L` |

## tests

- `python3 test.py`: `ls`, `open --dry-run` and `attach` against a fake server that reports revision 31 or 57, and how text from a server is cleaned. with dactyl-core, which local shells are moved to the server
- `python3 real-test.py`: real openssh into the `tools/phone-test` sandbox. connecting and its failures, splits and tabs, agent status, killed connections, a dactyl-core restart, disconnect and reconnect, a stopped server. skipped without the Rex binary
- `compat/acceptance/run.sh . rex-sandbox`: a plugin's own flow on a machine with dactyl-core, with a Rex server and with neither, over real openssh in a sandbox. with the Rex binary it is Rex's own server, else `compat/rex-serve`

revision 57:

- the bridge asks for 57 and uses whatever the server answers. a 1.0.1 server answered 31
- plugin blocks are recognised by `terminal` in their flavor's `ui` list from `block_creator.list`, and reached with `block.method`
- sources: rex server 1.0.1's `rex api describe block.method`, and https://github.com/devlead/Devlead.Rex.Client/pull/22

## where the protocol comes from

Rex's server documents its own api: `rex api list`, `rex api describe <method>`, and `GET /llms.txt` on its socket. the bridge was written from those. it holds no code from Rex or from other Rex clients.
