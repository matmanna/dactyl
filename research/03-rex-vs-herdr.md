# rex vs herdr, and what dactyl builds on

_startup and resume compared, then the base decision_

sources: [01-rex.md](01-rex.md) and [02-herdr.md](02-herdr.md). read those for the quotes.

## correction, 2026-12-17

the herdr column below is the herdr tui. herdr-core already implements `OSC 7577` resume and `OSC 7501` status and keeps programs alive across a core restart, so the gap to rex is narrower than this table shows. the decision to build on herdr-core stands and is stronger. the up-to-date gap list is in [../plan/01-gap-analysis.md](../plan/01-gap-analysis.md), and the spike is replaced by phase 0 in [../plan/04-sequence.md](../plan/04-sequence.md).

## comparison

| | rex | herdr |
|---|---|---|
| who owns terminals | rex server | `herdr-core` |
| close the app | sessions return with full history | programs keep running in the server |
| server restart: layout | sessions, tabs, panes, labels | workspaces, tabs, panes, folder, layout, focus |
| server restart: screen contents | not stated | off by default, replayed only on an exact layout match |
| server restart: agents | 7 built-in rules, 2 agents report today | on by default, 3 agents resume by session id |
| server restart: other programs | yes, with a user trust or detect rule | no |
| how a program opts in | `OSC 7577` with a token, plus a trust rule | integration reports a session reference over the socket |
| environment restored | no | not stated |
| plugin or script model | lua scripts and events (earlier pass, not re-verified) | unsandboxed argv plugins |
| licence | not stated in pages read | apache 2.0 |

## what the comparison shows

- both keep terminals in a server that outlives the window
- rex's lead is one feature: resume for any program, through a protocol plus user rules
- herdr is ahead on agent resume today
- neither gives timing numbers
- nothing read explains herdr's slow reopen. since detaching leaves the server running, the delay is more likely in the tui attaching than in the server. this is an inference, not a documented fact.

## decision

build dactyl on `herdr-core` as the server. write our own clients and a resume layer.

state: recommended on 2026-12-17, not yet confirmed by the project owner, gated on the spike below.

this reverses an earlier recommendation (own server). the earlier one assumed herdr lacked a server that holds terminals; the docs show it has one.

### why

- ptys, layout persistence, agent resume and a published api already exist
- apache 2.0 allows a fork if upstream declines changes
- native clients were always separate from the server, so that plan is unchanged
- existing plugins and agent integrations keep working
- what we add is bounded: resume rules for non-agent programs, screen history on by default, a faster attach if the client is the slow part

### costs

- plugins are unsandboxed; our permission model has to wrap or replace them
- no restore event for plugins, so resume rules likely need a change in core
- we depend on upstream's direction and may carry a fork
- how herdr secures phone and remote connections has not been read

### the spike (about two days)

- run herdr with 20 panes and profile reopen: is the time in the client or the server
- check whether `herdr-core` gives a client a screen snapshot on attach or replays output
- prototype one resume rule (`npm run dev`) and see whether it can live outside core

### what flips the decision to our own server

1. the slow reopen comes from how `herdr-core` stores or serves terminal state
2. `herdr-core` cannot give a snapshot on attach
3. upstream refuses resume rules and the fork diverges heavily
