# rex serve

_Rex's clients, showing the terminals that dactyl-core runs_

`dactyl-rexd` is a bridge that answers Rex's server api on a unix socket. Rex's command line, and possibly its phone clients, then see and type into the same live terminals as the Dactyl window. this is an experiment, unaffiliated with and not endorsed by Superlogical. python 3 standard library and a running dactyl-core.

## what it does

- sessions, windows and splits from the window's layout document
  - terminals that are in no space are listed in a session called `terminals`
- live terminal output, and input as text, pastes and keys
- events for new, closed and renamed things, titles, foreground programs and agent status
- create, split, close and rename, written back so the Dactyl window follows
- the key bindings and actions your `init.lua` makes (`client.keymap`)
- a `rex` stand-in for clients that arrive over ssh
- compressed messages for a client that offers `permessage-deflate`; one that does not gets them plain

## what differs from a Rex server

- the Dactyl window owns every terminal's size
  - a client's resize and take-control requests are accepted and change nothing
  - a phone shows the desktop's columns and rows
- the stream opens with an empty snapshot, then dactyl-core's repaint as escape sequences
  - scrollback is the last 2000 lines (`--history`)
  - colors the desktop theme sets are not sent
- closing is immediate: there is no undo, and it kills the program
  - a client that offers an undo after closing a terminal cannot deliver it
- ending a whole session is refused (`refused`, status 403), since it kills every program in it
  - also refused: closing a session's only window when it has two or more terminals
  - closing one terminal works, as does closing one window of several
  - `--allow-destroy` turns destroying on
- focus and active window are kept by the bridge, separate from the Dactyl window's
- only terminal blocks: no files, tunnels, plugins, floating panes, zoom, detach, move or transfer
- `format` gives `text` and `vt`; `html` needs a newer dactyl-core
- unknown methods answer `method_not_found`
- Rex's command line 1.0.1 has no `attach` command; `dactyl-rex attach` from `../rex-bridge` works against this bridge

## turn it on for rex's apps

- `dactyl rex-apps on`, `off` or `status`, or settings > machines > "Let Rex's apps connect". off by default. on macos its tests ran on a github mac, a phone was not tried
- `on` sets `~/.local/bin/rex` to the dactyl cli (`../rex-cli/dactyl`), which then hands these calls to `rex` here:
  - `server status`, `server start`, `__internal dial-stdio`, `__internal autostart-status` and `version`
  - every other command, and every call made as `dactyl`, stays the cli's
- it refuses, and changes nothing, when `~/.local/bin/rex` is not Dactyl's or another `rex` is on `PATH`
- `off` ends the bridge that was started this way, and removes the link if `on` made it
- the setting is `~/.local/state/dactyl/rex-apps.json`
- on linux, `sudo loginctl enable-linger "$USER"` keeps dactyl-core running after you log out. logging out was not tried on macos
- on nix, `python3` has to be on the ssh `PATH`
- the download and the packages include the bridge

## run it by hand

- on this machine
  - `./dactyl-rexd` listens on `$XDG_RUNTIME_DIR/dactyl-rexd/server.sock`
  - `rex -S unix://$XDG_RUNTIME_DIR/dactyl-rexd/server.sock ls`
  - `--dcore PATH` when `dcore` is not on `PATH`
  - `-v` logs each client's name, version and revision, whether it gets compressed messages, the methods it uses and which were refused; never what was typed or shown
- the stand-in, `rex` in this folder
  - `dactyl rex-apps on` is the way to use it; no link to it is needed
  - it answers `[-S SOCKET] server status --json`, `server start`, `__internal dial-stdio`, `__internal autostart-status` and `version`
  - it starts the bridge when none runs, unless `REX_AUTOSTART=0`; the log is `~/.local/state/dactyl-rexd/log`
- socket override: `--socket PATH` (repeatable), or `DACTYL_REXD_SOCKET`
  - the folder must be yours with mode 0700; the socket is 0600 and only your uid is served

## phones

nothing here has been tried on a phone. it is not known whether the phone apps offer compression; `-v` shows it.

- [Heeler](https://docs.heelerapp.com/rex) (iOS, third party) is the likelier one
  - it looks for a socket in fixed places and forwards it over ssh; it does not run `rex`
  - start the bridge with `./dactyl-rexd --socket ~/.local/state/rex/run/server.sock`, on a machine without Rex
  - the ssh server must allow forwarding to a unix socket: `AllowStreamLocalForwarding` and `AllowTcpForwarding` not `no`
  - it runs `awk`, `ls`, `id`, `uname` and `grep` on the machine
  - its pane resizing has no effect, see above
- Rex's own iPhone app
  - its docs say it connects over ssh, Tailscale or pairing; the bridge does nothing for Tailscale or pairing
  - over ssh it needs `rex` on the non-interactive `PATH` or in `~/.local/bin`; `dactyl rex-apps on` is for that
  - which commands the app runs is a guess, based on what Rex's command line does
  - it probably loads the snapshot; whether it accepts the empty one is untested
- both: the machine must be reachable over ssh, and dactyl-core has to keep running after logout (`loginctl enable-linger`)

## in the phone test sandbox

- `tools/phone-test/phone-test up KEY --rex`, plus `--heeler` for Heeler: see [the kit](../../tools/phone-test/README.md)
- `phone-slot.sh OUTDIR` writes the folder the kit takes; `--rex` runs it for you

## newer dactyl-core

used when `hello.features` lists them; an older core works without:

- `terminal_modes`: modes without a repaint
- `read_formats`: `html`, and `unwrap` for `text`
- `extra_events`: `status_removed` and `pwd` changes; clipboard reporting is never asked for

## tests

- `./test.sh`: a throwaway dactyl-core in its own temp home, then the bridge
  - `DCORE=path` and `REX=path` choose the binaries
  - the `rex` command line checks are skipped unless `REX=path` is set
  - a stand-in `ssh` covers the remote paths
  - `KEEP=1` keeps the temp folder and its log

## code map

- `dactyl-rexd`: the server
- `rex`: the stand-in for ssh clients
- `../rex-cli/rexapps.py`: `dactyl rex-apps`
- `snapshot.py`: the empty snapshot, made by `make-snapshot.py`
- `phone-slot.sh`: the folder for the phone test sandbox
- `../rex-lua/rexlayout.py`: reading and editing the layout document
- `../rex-lua/coreconn.py`: the connection to dactyl-core

## breaking with Rex updates

- built against Rex 1.0.1, api revision 31; older clients are answered at their revision
- Rex makes no compatibility promise for Ghostty's snapshot format
  - a client built on a newer ghostty may refuse `snapshot.py`; rebuild it with `make-snapshot.py` from a matching commit
- a later api revision may add calls that a client requires on connect

## sources

nothing was decompiled or read out of the Rex binary, and no Rex code, artwork or text is included.

- the api description that a throwaway Rex 1.0.1 server serves (`/llms.txt`, `/api/help`)
- messages between Rex's command line and that server, recorded through a local logging proxy
- Superlogical's public docs at <https://www.superlogical.com/rex/docs>
- [Heeler](https://github.com/ZingerLittleBee/Heeler) and [chompy](https://github.com/jeffarese/chompy) (both Apache-2.0), read for how clients use the api; no code copied
- `snapshot.py` is output of [ghostty](https://github.com/ghostty-org/ghostty)'s encoder (MIT, copyright Mitchell Hashimoto and Ghostty contributors), at the commit `core/scripts/fetch-ghostty.sh` pins
