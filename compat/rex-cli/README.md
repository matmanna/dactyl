# rex cli

_rex's command line, carried out on dactyl-core_

a python program, `rex`, that takes `rex` commands and flags and turns each into calls on dactyl-core (over its socket, or through `dcore connect`), edits of the window's layout document and, for focus and zoom, commands to the dactyl window (through `herdr-app do`). it is for scripts and habits written against rex's cli. the command names, flags, json shapes and exit statuses follow rex's public cli reference; the code and help text are dactyl's own.

## what it does

- sessions, windows and blocks on top of dactyl-core terminals
  - a session is a space, a window is a tab, a block is a terminal
  - the same spaces and tabs the dactyl window shows, with the same names and order
- arrange them: `rex split --split --ratio`, `rex move`, `rex swap`, `rex window move`, `rex session move`
- start things
  - `rex new`, `rex run`, `rex split`, `rex window new`, with `--cwd`, `--env`, `--shell`, `--label`, `--keep-open`, `--host`
  - `--wait` exits with the program's status
- type and read
  - `rex send` types exact text, `rex send --submit` pastes and presses enter, `rex send-key` presses keys
  - `rex capture` prints the screen and scrollback
- wait and watch
  - `rex wait` returns a block's exit status, or returns when a window or session closes
  - `rex events --json` prints one json object per line in rex's wrapping
- `rex-apps on`, `off` and `status`, dactyl's own addition: lets rex's apps reach these terminals over ssh. experimental, off by default: see [rex serve](../rex-serve/README.md)
- `rex-server connect`, `disconnect`, `reconnect`, `forget`, `status`, `ls`, `attach` and `open`, dactyl's own addition: rex servers on other computers, as `dactyl-rex` has them: see [the bridge to rex servers](../rex-bridge/README.md)
- `-S HOST` on a host that has a rex server and no dactyl-core runs the command on that server, or refuses it by name: see [PARITY.md](PARITY.md)
- `apps add`, `ls`, `change` and `revoke`, dactyl's own addition: which apps may use the mcp server, and for what: see [the bridge](../../services/bridge/README.md)
- `prompts ls`, `show`, `approve`, `deny`, `pick` and `reply`, dactyl's own addition: read what a waiting agent asks, answer it, or send text to one that ended its turn (as an argument, or on standard input with `-`)
- `plugin add`, `check`, `list`, `info`, `update`, `enable`, `disable`, `options` and `remove`, dactyl's own addition: lua plugins from git repositories. `plugin list --tried` prints published ones that were tried in dactyl: see [plugins](../../site/content/docs/plugins.mdx)
- git worktrees, dactyl's own addition
  - `worktree new BRANCH` starts a session in the branch's worktree, and makes the branch and worktree when needed. `--from` picks where a new branch starts
  - its folder follows the window's [folder for new worktrees](../../site/content/docs/agents.mdx), Worktrunk's included
  - `worktree ls` shows which sessions are in which worktree
  - `worktree rename BRANCH NAME` renames the branch, and the folder and session named after it. a remote branch keeps its name. it refuses to move a folder with another worktree inside
  - `worktree rm` refuses while there are changes, terminals or another worktree in it, and keeps the branch. `--branch` deletes the branch too, unless it has commits found nowhere else or another worktree uses it
  - only for repositories on this machine
- `browser [ADDRESS]`, dactyl's own addition: opens a web page in [a browser pane](../../clients/linux/browser/README.md): the one open in the same tab, else in the same worktree or folder, else a new one
  - a site that `links` sends to your own browser opens there, and so does a page whose program is not installed
  - `--new` always opens another pane, `--check` says what the terminal can draw, `--print` prints the program and arguments and starts nothing
  - it takes the placement flags of `rex split`. not on another machine
- `send-to-agent [TEXT]`, dactyl's own addition: puts text in the input of the agent beside this pane and focuses it. it never presses enter
  - text comes from standard input without TEXT. `--image FILE` adds a picture, `-b` names the pane, `--json` prints what got it
  - the pane: the one this pane was opened from when an agent runs there, else an agent in the same tab, else the terminal beside it
  - `--agents-only` leaves out a terminal without an agent, and exits 3 when there is no other pane
  - an agent is found as `prompts reply` finds it, by the program in the front of the terminal
  - control characters are taken out. a program that takes no pastes gets the text on one line
  - refused: a pane on another machine, and an agent that waits for an answer, as the text could give one
  - a picture is pasted as its path, on its own, the way a terminal passes on a dropped file. the clipboard is not used, and the file must stay until the agent has read it
- `pane-api -- COMMAND`, dactyl's own addition: runs a program with a socket on which it can find, split, focus and type into panes
  - `TERMINAL_BROWSER_TERMINAL_SOCKET` holds its path, and it speaks protocol 1 of that variable: one json request and one json answer per connection
  - methods: `hello`, `getCurrentPane`, `listPanes`, `neighbor`, `split`, `sendText`, `pasteKey`, `focusPane`
  - `sendText` follows the rules of `send-to-agent`. `pasteKey` types ctrl+v. no method presses enter
  - the program is started without `HC_TERMINAL_ID` and `HC_TERMINAL_SOCKET`, since clients of the protocol leave the socket alone when the first is set
  - the socket is in `$XDG_RUNTIME_DIR/dactyl-pane-api/`, or in `~/.local/state/dactyl/pane-api/` when that is unset. only you can open it, and it is removed when the program ends. a pane made with `split` gets its own
- `links [KEY VALUE]`, dactyl's own addition: where web links open. `click` says which links a click opens in a pane: `none`, `localhost`, `listed`, `all` or `only-listed`; `new` is `on` when it may open a new one; `pane` and `outside` are lists of hosts; `open` is what shows pages, a block type or a command with `{url}`. kept in `~/.config/dactyl/links.json`, or under `XDG_CONFIG_HOME`
  - a command is started by `pagestart.py`, which waits up to 2 seconds for a window to show the pane. before that, the terminal says it shows no images
- `page reload`, `page address`, `page outside`, dactyl's own additions: for the page in a pane, the nearest one or the BLOCK named
  - `page state loading|ready|none` is for the program that shows the page
- `page pick`, `page screenshot`, `page tool`, dactyl's own additions: the browser pane's page tools, in the pane that `page reload` would take
  - `page pick` waits for a click on an element and prints it as json. it exits 1 when picking is cancelled in the pane, and ctrl-c stops it
  - `page screenshot` prints the path of the png. `--full` has the whole page, `-o FILE` says where it goes
  - `page tool` lists your own tools, `page tool NAME` runs one and prints its result
  - `--send` gives the result to the agent beside the browser pane, prints nothing and does not wait. the palette uses it
- `page devtools`, dactyl's own addition: opens chromium's devtools for the page in a pane to its right, and closes them when they are open. `--split` and `--ratio` place the pane as `split` does
- `page console`, `page network`, dactyl's own additions: what the page wrote to its console and asked the network for, for an agent beside it. they work with devtools closed
  - `page console` prints the newest 50 messages with their place in the source. `-n` takes up to 200, `--errors` leaves only errors and warnings
  - `page network` lists requests, `--failed` only those that failed. `--reload` loads the page again first, which records all of them
  - `page network --request N` prints one request with its headers and the response's body
  - without `--private` these read `(hidden)`: request bodies, the values of headers and parameters whose names look like credentials, such as `Cookie`, `token`, `code` or `key`, and in an address the name and password, and what follows the `#` unless it is a route such as `#/rooms`
    - it goes by names, so a secret under another name, or in the path of an address, is printed
    - `--private` goes with `--request N`. for a request without a number, `--reload` first. addresses in `page console` and the page's own address in `--json` stay hidden
    - response bodies and the text of console messages are printed as they are
  - `--json` for both
- `open URL` opens a pane while the window is open, except for the sites in `outside` and when `open` in `links` is `outside`. `--as-click` opens it where a click would. your own browser is `REX_OPENER`, else `xdg-open` (`open` on macos). `--among` is for the window: it prints what to do as json
- `block settings FLAVOR [KEY VALUE]`, dactyl's own addition: shows or changes the settings of a block type. `--json` adds their schema
  - only `dev.dactyl.browser` has settings today
- targets as in rex: a full id, a label, a window position, or the end of an id
- exit statuses as in rex: 0 ok, 1 failed, 2 bad command line, 3 target not found, 4 server unreachable
- file copy to and from this machine or another one that dactyl-core knows
- `rex open` when the server is this machine
- port forwards, on this computer or to another machine with `-S HOST`
  - `forward new -L 8080:localhost:80` opens a port of the machine here, `forward new -R 3000:localhost:3000` opens a port of this computer there. `forward open` and `forward share` do the same for one port
  - `forward ls` lists them and `forward close` stops them. `--detach`, dactyl's own addition, leaves one running and returns
  - each is an `ssh` with your own settings and host key check, and without a shared connection (`ControlMaster`). the window's ports button runs the same commands
  - one that drops starts again by itself, with growing pauses up to a minute. it stops when you close it, or when ssh needs an answer only you can give
  - on either end a forward asks for 127.0.0.1 only. `-b ADDRESS`, or an address in front of the port, opens more, and says so
  - the machine needs an ssh server and no dactyl-core. a Herdr Network machine takes `-L` only
- a command that is not built exits 1 with one line: `rex: the command 'terminfo status' is not supported yet`

## what is covered

- [PARITY.md](PARITY.md) lists every command and flag from rex's reference with its state: `works`, `partial` or `not possible yet`
- the main differences
  - focus and zoom need the dactyl window open
  - `rex skill setup` installs hooks for claude and codex only
  - `rex do` takes rex's client action names that have a window command, and dactyl's own window commands
  - `rex api list` shows rex's methods that work here, then dactyl-core's own
  - lua scripts, custom actions and rex's api methods are run by `compat/rex-lua/dactyl-lua`

## changed from earlier versions

- an unknown command exits 2, where it exited 1
- `cp` moves its files into place after all of them are copied, and `label:path` reaches another machine
- `api describe` of a name that rex and dactyl-core share shows rex's, and `api list --json` starts with rex's methods
- `server stop --if-idle` also counts sessions without a live terminal and attached clients
- text output writes control characters in names, titles and folders as `\x1b`. `rex ls` and json are as before
- `block inspect`, `block types` and `actions` name the terminal `com.superlogical.terminal`. `dev.dactyl.terminal` is still accepted as input
- `block call process` returns `{child, foreground}`, where it returned the foreground program alone
- `block call format` returns `content`, where it returned `text`
- `split` draws the direction and ratio
- with the window open, a new block takes the focus only in the session the window is showing
  - `split`, `run`, `window new`, `block new` and lua's `new_window` in another session leave the window where it is
  - `--focus` (lua: `focus = true`) switches to it anyway
  - rex's public docs do not say whether creating something in another session switches to it
- `skill show` prints this program's guide, where it printed dactyl-core's

## examples

```sh
rex new api --cwd ~/src/api
rex split -s api --label logs -- tail -f app.log
rex send --submit -s api -w 1 'make test'
rex capture -b logs --trim
rex run -s api --wait -- make test
rex wait --for 10m logs
rex ls --json
rex -S studio forward new --detach -L 8080:localhost:80
rex -S studio forward share --detach 3000
rex forward ls
```

## setup

- `clients/linux/setup/install.sh` links the program into `~/.local/bin`
  - as `dactyl`, always
  - as `rex`, only when no other `rex` is on `PATH`, so a real rex install is left alone
- without installing: `compat/rex-cli/dactyl help`
- to answer for a real `rex` too: [below](#as-rex-beside-a-real-rex)
- `dactyl` here starts `rex`, the program itself, from compiled code it keeps in `~/.cache/dactyl/cli` (or `XDG_CACHE_HOME`)
  - python compiles a script on every run otherwise. running `rex` directly still works, about 30 ms slower
  - a file there is used only if you own it, nobody else can write to it, and it was made from the current source. otherwise the code is compiled again
  - nothing is written under `python3 -B` or `PYTHONDONTWRITEBYTECODE`, or into a folder that belongs to another user
  - uninstalling with `uninstall.sh` removes it. removing a system package leaves it in each home folder
- dactyl-core answers `ls`, `send`, `wait` and `capture` itself, without python (`core/crates/dactyl-core/src/dactyl_cli.rs`)
  - `dactyl` is a shell script and a python program in one file. the shell part asks `dcore dactyl-cli check 2` and uses python when the answer is not `yes`, as with an older dactyl-core
  - for `send` and `capture` with `-b`, `wait` on a block, and `ls`. also with `-s`, `--for`, `--submit`, `--trim`, `--unwrap`, `--format`, `--json` and `-q`
  - everything else goes to python: other flags, `-S`, errors about a target, a window or session to wait for, and a core that is not running
  - when you change what these commands print, raise the number in `dactyl` and `EDITION` in `dactyl_cli.rs`, and change both sides
  - `rex` run directly is always python

## as rex, beside a real rex

if you have both, a shell alias is not enough: it only works where you type, while scripts, skills and mcp servers run a program called `rex`. give them one, on linux and macos:

```sh
mkdir -p ~/.local/dactyl-rex
printf '#!/bin/sh\nPATH="$PATH:$HOME/.local/bin" exec "$HOME/.local/bin/dactyl" "$@"\n' > ~/.local/dactyl-rex/rex
chmod +x ~/.local/dactyl-rex/rex
export PATH="$HOME/.local/dactyl-rex:$PATH"
```

- put the last line in your shell's profile, then open a new shell
- this hides your real `rex` from everything that sees that `PATH`. to undo: delete the line and `~/.local/dactyl-rex`
- only typing it yourself? `alias rex=dactyl` is enough

on windows `dactyl` has only `update`, so it cannot answer for `rex`. with dactyl inside wsl, a `rex.cmd` in a folder on your `PATH` can reach it.

```bat
@wsl.exe --exec sh -c "PATH=$PATH:$HOME/.local/bin exec $HOME/.local/bin/dactyl \"$@\"" rex %*
```

- it drives the dactyl in wsl, nothing on the windows side
- a program that starts `rex` without a shell, as node's `spawn` does, does not find a `.cmd` file. give it `cmd.exe /c rex` as the command
- it competes with a real `rex` on windows. to undo: delete `rex.cmd`

## needs

- python 3 and `dcore` on `PATH`
- `compat/rex-lua` beside this folder, for the layout code and the lua runner
- optional: `git` repository for `rex skill --project`, `ssh` for forwards to another machine, `herdr-app` for window commands, `ss` for `rex forward open BLOCK`, `xdg-open` for `rex open` (on macos `lsof` and `open`, which come with it)

## settings

| variable | does |
| --- | --- |
| `REX_BLOCK`, `REX_SESSION`, `REX_SERVER`, `REX_CLIENT` | defaults, as in rex. dactyl-core sets `REX_BLOCK` in every terminal it starts, and `DC_TERMINAL_ID` stands in for it in a terminal of an older core |
| `REX_DCORE` | the dcore program to run (default `dcore`) |
| `DACTYL_CLI_FAST` | `0` always uses python |
| `DACTYL_CLI_PYTHON` | the python that `dactyl` starts (default `python3`) |
| `REX_HERDR_APP` | the window program to run (default `herdr-app`) |
| `HERDR_APP_HOME`, `DACTYL_APP_HOME` | the window's home (default `~/.herdr-app-dactyl`) |
| `REX_LUA` | the lua runner (default `../rex-lua/dactyl-lua`, then `dactyl-lua` on `PATH`) |
| `REX_OPENER` | the program that opens files, and pages outside dactyl (default `xdg-open`, on macos `open`) |
| `REX_APP` | the launcher `rex app` starts (default `clients/linux/setup/run-dactyl.sh`) |

## tests

- `compat/rex-cli/window-test.py` runs layout, focus and zoom against a real window on a hidden display, with a temporary home
  - needs `Xvfb`, `xwd`, `herdr-app` and `dcore`; exits 77 when one is missing
  - set `TMPDIR` to a short path

- `compat/rex-cli/test.sh`
  - starts a throwaway dactyl-core with its own config, state and socket folders under a temp dir, and checks it is empty before any command that changes something
  - stops that server by its pid at the end
- `REX_TEST_DIR=/some/dir compat/rex-cli/test.sh` puts the folders there
  - keep the path short: a unix socket path is limited to 107 bytes
- `compat/rex-cli/test_fast.py` runs `ls`, `send`, `wait` and `capture` with and without python and compares output, errors, exit status and typed bytes
  - needs a `dcore` built from this tree. `test_fast.py bench` times both
- `compat/rex-cli/test_agent_pane.py` runs `send-to-agent` and every method of `pane-api` against stand-ins that write down what is typed into them
- `compat/rex-cli/test_forward.py` runs forwards to another machine against a stand-in `ssh`, then against an `sshd` of its own on 127.0.0.1 with its own keys and settings. without `sshd` it does the first part only
- the dactyl window is replaced by a stand-in that records the commands it is sent
- another machine is a second throwaway core reached through a stand-in `ssh`
