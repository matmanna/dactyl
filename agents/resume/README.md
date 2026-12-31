# agent resume reporter

_tells the terminal how to reopen coding agent sessions_

a small background program. every 5 seconds it looks for these agents in terminals that speak `OSC 7577` (dactyl-core, herdr-core), works out the command that reopens the same session, and reports it. after the program is lost, for example after a reboot, a kept terminal starts that command again.

## what it reports

| agent | command | how the session is found |
| --- | --- | --- |
| codex | `codex resume <id>` | the session file the process holds open and wrote last, else the id on its command line |
| opencode | `opencode -s <id>` | the session in the last lines its run wrote to `opencode.log`, else the id on its command line. with no log open, the newest session from `opencode session list` |
| crush | `crush --session <id>`, else `crush --continue` | the session in its own last line of `.crush/logs/crush.log`, else the id on its command line |
| gemini | `gemini --resume <id>`, else `gemini --resume` | the id after `--resume` or `--session-id` on its command line, else the newest session for the folder |
| amp | `amp threads continue <id>`, else `amp` | the thread id on its command line |
| pi before 1.7.0 | `pi --session <id>`, else `pi --continue` | the id on its command line, else the newest session for the folder |
| omp before 19.3.0 | `omp --resume <id>`, else `omp --continue` | the id on its command line, else the newest session for the folder |
| aider | `aider --restore-chat-history` | the chat history file in the folder |
| droid | `droid --resume <id>`, else `droid --resume` | the id on its command line, else the last modified session |
| goose | `goose session --resume --session-id <id>` or `--name <name>`, else `goose session --resume` | the id or name on its command line, else the most recently used session in any folder |
| qwen | `qwen --resume <id>`, else `qwen --continue` | the id on its command line, else the newest session for the project |
| copilot | `copilot --resume=<id>`, else `copilot --continue` | the id on its command line, else the newest session for the repository and branch |
| kimi | `kimi --session <id>`, else `kimi --continue` | the id on its command line, else the newest session for the folder |
| bob | `bob chat --resume <id>`, else `bob chat --resume latest` | the task id on its command line, else bob's most recent task |

- opencode and crush say which session only after a message: a new session, or one picked from a list, counts from its first message
- codex, opencode and amp with no session id found are reported as the bare command, so the app still comes back
- an agent is matched by program name only, as the command itself or as the script a `node`, `bun`, `deno` or `python` runs
- later versions of pi and omp report their own session, and the newest report wins, so the script stays silent for them
  - the version is read from the `package.json` of the program on the agent's `PATH`. a program without one, such as omp's single file, counts as a later version
- bob's status (working, blocked, done) comes from its own hook: [../bob/](../bob/README.md)
- claude code is not covered here. it reports through its own hook: [../claude-code/](../claude-code/README.md)

## set it up

- `clients/linux/setup/install.sh` runs `clients/linux/setup/resume.py`, which copies the script to `~/.local/share/dactyl/` and starts the user service `dactyl-agent-resume.service`
  - on macos the launchd agent `dev.dactyl.agent-resume`, from `~/Library/LaunchAgents`
- run it once by hand: `python3 agents/resume/dactyl-agent-resume.py --once`

## what comes back

- codex, opencode and crush each get their own session back, also with two in one folder and after a new session inside (`/new`, or ctrl+n in crush)
- crush's session is read from a line its skills write after a turn; with that line missing it falls back to the command line, then `--continue`

## tests

- `python3 -B agents/resume/real-test.py [claude codex opencode crush pi omp]` runs the real programs in a scratch dactyl-core, against a fake model server, in namespaces with no network and an empty `/home`
  - it runs on linux only and skips what is not installed. ci does not run it
  - for pi and omp it also checks their state, the skill, and the text and pictures sent to them
  - a resume counts when the next request to the model carries the earlier prompt
- `python3 -B agents/resume/test.py` covers the session lookup; `tools/check.sh mods` runs it
- `compat/rex-cli/test_pi_omp.py` runs stand-ins for pi and omp in a scratch dactyl-core; `tools/check.sh compat-cli` runs it

## needs

- python 3
- linux: `/proc`, and systemd for the service
- macos: `macproc.py` beside the script, which `resume.py` copies there, and launchd for the service. see [macos](../../services/install/README.md#macos-apple-silicon)
