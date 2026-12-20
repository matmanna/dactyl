# agent resume reporter

_tells the terminal how to reopen codex, opencode and crush sessions_

a small background program. every 5 seconds it looks for these agents in terminals that speak `OSC 7577` (dactyl-core, herdr-core), works out the command that reopens the same session, and reports it. after the program is lost, for example after a reboot, a kept terminal starts that command again.

## what it reports

| agent | command | how the session is found |
| --- | --- | --- |
| codex | `codex resume <id>` | the id on its command line, else the first rollout file under `~/.codex/sessions` made in the same folder after it started |
| opencode | `opencode -s <id>` | the id on its command line, else the newest session from `opencode session list` for the same folder, updated after it started |
| crush | `crush --session <id>`, else `crush --continue` | the id on its command line |

- an agent with no session yet is reported as the bare command, so the app still comes back
- claude code is not covered here. it reports through its own hook: [../claude-code/](../claude-code/README.md)

## set it up

- `clients/linux/setup/install.sh` runs `clients/linux/setup/resume.py`, which copies the script to `~/.local/share/dactyl/` and starts the user service `dactyl-agent-resume.service`
- run it once by hand: `python3 integrations/agents/dactyl-agent-resume.py --once`

## needs

- linux (`/proc`), python 3, systemd for the service
