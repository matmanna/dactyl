# dactyl bridge (v1 MCP control bridge)

Read+write MCP access to dactyl-core for external apps (muse/chatgpt, Claude Duet, Grok bot, dots, any MCP client).

## Local MCP server (`dactyl-mcp.py`)

A stdio MCP server over the local `dactyl-core` command. One connected app gets read+write access to terminals and agents.

```
python3 services/bridge/dactyl-mcp.py
```

- it runs `dactyl-core` or `dcore` from `PATH` or `~/.local/bin`
- `DACTYL_CORE` names another one: a path, or `hc` to use herdr-core instead
- `dactyl_bridge_status` shows which command is in use
- tests: `services/bridge/test.py` runs every tool on a throwaway dactyl-core

Tools: `dactyl_list_machines`, `dactyl_list_terminals`, `dactyl_get_terminal`, `dactyl_read_output`,
`dactyl_start_terminal`, `dactyl_send_text`, `dactyl_send_keys`, `dactyl_wait_terminal`, `dactyl_interrupt`,
`dactyl_kill_terminal`, `dactyl_remove_terminal`, `dactyl_keep_terminal`, `dactyl_list_templates`,
`dactyl_machine_exec`, `dactyl_read_file`, `dactyl_write_file`, `dactyl_bridge_status`, `dactyl_read_audit`,
`dactyl_prompt_list`, `dactyl_approve_prompt`.

Safety:
- kill switch: `~/.config/dactyl/bridge.OFF` (or `$DACTYL_BRIDGE_OFF`) stops new work
- audit log: `~/.local/state/dactyl/bridge-audit.jsonl` (or `$DACTYL_STATE`)
  - one line per call: time, tool, arguments, ok or error, and the message of an error
  - left out: results, the content of written files, sent text and pressed keys. command lines are kept
  - at 5 MB it moves to `bridge-audit.jsonl.1`, replacing the one before
- approval prompts are surfaced for a human in Dactyl; `dactyl_approve_prompt` is a v1 stub and never auto-approves

## Still to build (M2b)

- per-app grants and tokens over the **herdr-mobile-compatible** transport (issue/list/revoke/scope; read+write per granted app)
- remote MCP path (herdr-mobile transport/relay) + OAuth for cloud connectors
- Dactyl UI: "Connect an app" palette entry + settings page, bot inbox/notifications
- signed, prompt-bound approvals and replay protection
- docs and a verified test with a real external MCP client (Claude Duet/Grok/dots/muse)
