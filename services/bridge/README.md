# dactyl bridge (v1 MCP control bridge)

Read+write MCP access to dactyl-core for external apps (muse/chatgpt, Claude Duet, Grok bot, dots, any MCP client).

## Local MCP server (`dactyl-mcp.py`)

a stdio MCP server over the local `dactyl-core` command. each app you add gets its own token and does only what you allow.

```
python3 services/bridge/dactyl-mcp.py
```

- an install has it at `~/.local/share/dactyl/client/services/bridge/dactyl-mcp.py`, and `dactyl apps add` prints the command with that path
- it runs `dactyl-core` or `dcore` from `PATH` or `~/.local/bin`
- `DACTYL_CORE` names another one: a path, or `hc` to use herdr-core instead
- `dactyl_bridge_status` shows which command is in use
- text, command lines, names, labels, folders and file paths from an app go to the core over a connection (`dactyl-core connect`), not as arguments of a command
  - a program that is started has its own arguments, as any program does
- tests: `services/bridge/test.py` runs every tool on a throwaway dactyl-core

tools: `dactyl_list_machines`, `dactyl_list_terminals`, `dactyl_get_terminal`, `dactyl_read_output`,
`dactyl_start_terminal`, `dactyl_send_text`, `dactyl_send_keys`, `dactyl_wait_terminal`, `dactyl_interrupt`,
`dactyl_kill_terminal`, `dactyl_remove_terminal`, `dactyl_keep_terminal`, `dactyl_list_templates`,
`dactyl_machine_exec`, `dactyl_read_file`, `dactyl_write_file`, `dactyl_bridge_status`, `dactyl_read_audit`,
`dactyl_prompt_list`, `dactyl_approve_prompt`. an app is shown only the ones it may use.

### let an app in

- `dactyl apps add NAME` gives a token once. put it in the app's settings for this server as `DACTYL_APP_TOKEN`
  - in a terminal it goes to a new file only you can read, in `~/.config/dactyl/new-tokens/`, and the path is printed. delete the file after you read it
  - in a pipe or a script it is printed. with `--json` it is `token`, or `token_file` in a terminal
- `--allow` says what it may do:
  - `read` (the default): list and read terminals, wait for them, list prompts, read its own lines of the audit log
  - `type`: the same, and send text, press keys and interrupt. anything typed into a shell runs as you
  - `full`: everything, with starting and ending terminals, running programs, and reading and writing files
- `--session S` and `--folder DIR` keep an app with `read` or `type` to those sessions and folders. give either more than once
  - a terminal is in a folder when it started there and its program is there now
  - terminals on other machines are left out
- `dactyl apps ls` shows each app and what it may do
- `dactyl apps change NAME --allow type` changes it. `--anywhere` drops the sessions and folders
- `dactyl apps revoke NAME` takes access away
- a change counts from the next call, also in a server that is running. a call in progress ends within about a second
- the list is `~/.config/dactyl/apps.json`, readable only by you. it holds a sha-256 of each token, not the token
- if that file is damaged, or another user can change it, no app is let in

### apps without a token

- if you used this server before there were tokens, apps without one keep full access
- otherwise they get nothing
- this is settled the first time the new server starts, and `dactyl apps ls` shows it
- `dactyl apps revoke --without-token` ends it. `dactyl apps change --without-token --allow read` narrows it
- a wrong token gets nothing, whatever apps without one may do

### prompts

- `dactyl_prompt_list` gives an app what each waiting agent asks. no app can answer: `dactyl_approve_prompt` is always refused
- sending text, pressing keys and interrupting are refused while a terminal waits for a person
  - for a program that reports its status, the core checks this in the same step as it presses a key, also for an interrupt
  - like other keys, an interrupt of such a program waits until a person there stops typing
- you answer in a terminal with `dactyl prompts approve TERMINAL`, `deny` or `pick TERMINAL NUMBER`, or in the window's activity list
  - `dactyl prompts ls` lists them and `dactyl prompts show TERMINAL` prints one
  - for a request for permission or a plan you read the prompt, then type the number shown under it. a question can be answered by a script
  - if the prompt changed since you read it, nothing is sent
  - no answer is ever sent for you, and none after a timeout
- `dactyl prompts reply TERMINAL TEXT` sends text to an agent whose turn has ended, or to a claude code question or plan
  - with `-` it reads the text from standard input, so the text is in no process list
  - `--unread-input` sends also when its input cannot be read, and says sent only when the agent's state changes. the other checks stay
  - its input has to be empty. before enter it checks that the input shows your text alone and that the agent is in front, else the text stays in the pane without enter and the command says so
- only claude code's prompts can be answered this way: to run a command, create a file or edit a file, its questions and its plans, when all of the prompt fits on the screen
- for anything else, go to its pane. codex, opencode and crush do not report that they wait, so their prompts are found by what is on the screen

### safety

- kill switch: `~/.config/dactyl/bridge.OFF` (or `$DACTYL_BRIDGE_OFF`) stops new work and ends a call in progress
- audit log: `~/.local/state/dactyl/bridge-audit.jsonl` (or `$DACTYL_STATE`)
  - one line per call: time, app, tool, arguments, ok, error or refused, and the message of an error
  - left out: results, the content of written files, sent text and pressed keys. command lines are kept
  - at 5 MB it moves to `bridge-audit.jsonl.1`, replacing the one before

## Still to build (M2b)

- the same tokens over the **herdr-mobile-compatible** transport
- remote MCP path (herdr-mobile transport/relay) + OAuth for cloud connectors
- Dactyl UI: "Connect an app" palette entry + settings page, bot inbox/notifications
- answering prompts of agents other than claude code
- docs and a verified test with a real external MCP client (Claude Duet/Grok/dots/muse)
