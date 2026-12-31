# agents

_how coding agents tell the terminal what they are doing and how to reopen them_

| folder | agents | what it does |
| --- | --- | --- |
| [resume](resume/README.md) | codex, opencode, crush, gemini, amp, aider, droid, goose, qwen, copilot, kimi, bob, and pi and omp before they did it themselves | one background script that reports how to reopen each session |
| [claude-code](claude-code/README.md) | claude code | a hook that reports the same from claude code itself |
| [bob](bob/README.md) | bob | a hook for live status: working, blocked, done |

- pi (from 1.7.0) and omp (from 19.3.0) report their state and session themselves, so they have no folder here
- settings > agents in the Dactyl window switches the hooks and the background reporter off and on (`clients/linux/setup/agents.py`)
- a folder is a way of reporting. to add resume for another agent, add it to the script in `resume/`
