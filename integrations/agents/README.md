# agent resume reporter

_tells the terminal how to reopen coding agent sessions_

a small background program. every 5 seconds it looks for these agents in terminals that speak `OSC 7577` (dactyl-core, herdr-core), works out the command that reopens the same session, and reports it. after the program is lost, for example after a reboot, a kept terminal starts that command again.

## what it reports

| agent | command | how the session is found |
| --- | --- | --- |
| codex | `codex resume <id>` | the id on its command line, else the first rollout file under `~/.codex/sessions` made in the same folder after it started |
| opencode | `opencode -s <id>` | the id on its command line, else the newest session from `opencode session list` for the same folder, updated after it started |
| crush | `crush --session <id>`, else `crush --continue` | the id on its command line |
| gemini | `gemini --resume <id>`, else `gemini --resume` | the id after `--resume` or `--session-id` on its command line, else the newest session for the folder |
| amp | `amp threads continue <id>`, else `amp` | the thread id on its command line |
| pi | `pi --session <id>`, else `pi --continue` | the id on its command line, else the newest session for the folder |
| aider | `aider --restore-chat-history` | the chat history file in the folder |
| droid | `droid --resume <id>`, else `droid --resume` | the id on its command line, else the last modified session |
| goose | `goose session --resume --session-id <id>` or `--name <name>`, else `goose session --resume` | the id or name on its command line, else the most recently used session in any folder |
| qwen | `qwen --resume <id>`, else `qwen --continue` | the id on its command line, else the newest session for the project |
| copilot | `copilot --resume=<id>`, else `copilot --continue` | the id on its command line, else the newest session for the repository and branch |
| kimi | `kimi --session <id>`, else `kimi --continue` | the id on its command line, else the newest session for the folder |
| bob | `bob chat --resume <id>`, else `bob chat --resume latest` | the task id on its command line, else bob's most recent task |

- codex, opencode and amp with no session id found are reported as the bare command, so the app still comes back
- the agents from gemini down are matched by program name only, as the command itself or as the script a `node`, `bun`, `deno` or `python` runs
- bob's status (working, blocked, done) comes from its own hook: [../bob/](../bob/README.md)
- claude code is not covered here. it reports through its own hook: [../claude-code/](../claude-code/README.md)

## set it up

- `clients/linux/setup/install.sh` runs `clients/linux/setup/resume.py`, which copies the script to `~/.local/share/dactyl/` and starts the user service `dactyl-agent-resume.service`
- run it once by hand: `python3 integrations/agents/dactyl-agent-resume.py --once`

## needs

- linux (`/proc`), python 3, systemd for the service
