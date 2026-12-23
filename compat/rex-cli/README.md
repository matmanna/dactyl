# rex cli

_rex's command line, carried out on dactyl-core_

one python file, `rex`, that takes `rex` commands and flags and turns each into calls on dactyl-core (through `dcore connect`) and, for layout commands, on the dactyl window (through `herdr-app do`). it is for scripts and habits written against rex's cli. the command names, flags, json shapes and exit statuses follow rex's public cli reference; the code and help text are dactyl's own.

## what it does

- sessions, windows and blocks on top of dactyl-core terminals
  - a session is a space, a window is a tab, a block is a terminal
  - the same spaces and tabs the dactyl window shows, with the same names and order
- start things
  - `rex new`, `rex run`, `rex split`, `rex window new`, with `--cwd`, `--env`, `--shell`, `--label`, `--keep-open`, `--host`
  - `--wait` exits with the program's status
- type and read
  - `rex send` types exact text, `rex send --submit` pastes and presses enter, `rex send-key` presses keys
  - `rex capture` prints the screen and scrollback
- wait and watch
  - `rex wait` returns a block's exit status, or returns when a window or session closes
  - `rex events --json` prints one json object per line in rex's wrapping
- git worktrees, dactyl's own addition
  - `worktree new BRANCH` starts a session in the branch's worktree, and makes the branch and worktree when needed. `--from` picks where a new branch starts
  - `worktree ls` shows which sessions are in which worktree
  - `worktree rm` refuses while there are changes or terminals in it, and keeps the branch
  - only for repositories on this machine
- targets as in rex: a full id, a label, a window position, or the end of an id
- exit statuses as in rex: 0 ok, 1 failed, 2 bad command line, 3 target not found, 4 server unreachable
- forwards, file copy and `rex open` when the server is this machine
- a command that is not built exits 1 with one line: `rex: the command 'terminfo status' is not supported yet`

## what is covered

- [PARITY.md](PARITY.md) lists every command and flag from rex's reference with its state: `works`, `partial` or `not possible yet`
- the main differences
  - `rex split` puts the block in the anchor's window; the window decides where it sits
  - focus, zoom and swap need the dactyl window open
  - `rex api` and `rex do` reach dactyl-core's methods and the window's commands, under dactyl's names
  - lua scripts and custom actions are handed to `compat/rex-lua/dactyl-lua`

## examples

```sh
rex new api --cwd ~/src/api
rex split -s api --label logs -- tail -f app.log
rex send --submit -s api -w 1 'make test'
rex capture -b logs --trim
rex run -s api --wait -- make test
rex wait --for 10m logs
rex ls --json
```

## setup

- `clients/linux/setup/install.sh` links the program into `~/.local/bin`
  - as `dactyl`, always
  - as `rex`, only when no other `rex` is on `PATH`, so a real rex install is left alone
- without installing: `compat/rex-cli/rex help`

## needs

- python 3 and `dcore` on `PATH`
- optional: `herdr-app` for window commands, `ss` for `rex forward open BLOCK`, `xdg-open` for `rex open`

## settings

| variable | does |
| --- | --- |
| `REX_BLOCK`, `REX_SESSION`, `REX_SERVER`, `REX_CLIENT` | defaults, as in rex. `DC_TERMINAL_ID` stands in for `REX_BLOCK` inside a dactyl terminal |
| `REX_DCORE` | the dcore program to run (default `dcore`) |
| `REX_HERDR_APP` | the window program to run (default `herdr-app`) |
| `HERDR_APP_HOME`, `DACTYL_APP_HOME` | the window's home (default `~/.herdr-app-dactyl`) |
| `REX_LUA` | the lua runner (default `../rex-lua/dactyl-lua`, then `dactyl-lua` on `PATH`) |
| `REX_OPENER` | the program `rex open` uses (default `xdg-open`) |
| `REX_APP` | the launcher `rex app` starts (default `clients/linux/setup/run-dactyl.sh`) |

## tests

- `compat/rex-cli/test.sh`
  - starts a throwaway dactyl-core with its own config, state and socket folders under a temp dir, and checks it is empty before any command that changes something
  - stops that server by its pid at the end
- `REX_TEST_DIR=/some/dir compat/rex-cli/test.sh` puts the folders there
  - keep the path short: a unix socket path is limited to 107 bytes
- the dactyl window is replaced by a stand-in that records the commands it is sent
- another machine is a second throwaway core reached through a stand-in `ssh`
