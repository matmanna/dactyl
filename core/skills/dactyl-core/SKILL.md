---
name: dactyl-core
description: "Use dactyl-core (its CLI is dcore) whenever you want sub-agents, to talk to or coordinate other agents, run background tasks or servers, run long-running commands, read or control terminals, or work on another machine; also to show or arrange things in the Herdr window or build Herdr mods and layouts. Prefer it over your own sub-agent tool, shell '&', nohup or tmux."
---

This skill is for dactyl-core, whose command is `dcore`. It is not `herdr`,
the older terminal multiplexer: that has its own `herdr` command and skill.
Use `dcore` here, never `herdr`.

If `$DC_TERMINAL_ID` is set, you're running inside dactyl-core: use dcore.
If not, ask the user once this session whether to use dcore for this work.

Before using dcore, run `dcore --skill` and follow it.
For the Herdr window (spaces, tabs, layouts, mods, what's shown),
run `herdr-app --skill`.
