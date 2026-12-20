# alignment with superlogical's vision

_where rex is heading, and what dactyl does about each part_

source for their side: `research/09-superlogical-vision.md`. their page gives no detail on parts 2 and 3, so the dactyl side of those is our own reading.

## their three parts against ours

| their part | what it means | herdr today | dactyl plan |
|---|---|---|---|
| 1. an excellent multiplexer | durable sessions, any device, native feel | core keeps terminals alive, resumes reporting programs, ssh machines; desktop app on linux, macos, windows | phases 1, 2 and 4: the window, resume parity, glass |
| 1. sharing | live session shared with other people | core has device membership, invites and an encrypted transport (not read in detail) | new phase 6 |
| 1. web | sessions reachable in a browser | none found | new phase 6 |
| 2. composable | structured data and actions; software can drive it | `hc` commands, events, openrpc schema, templates, mods | keep and document; add session history |
| 3. safe in production | permissions, audit, controls | none: any local process has full access | phase 3, widened |

## principles to adopt

- the session is the unit. name things after sessions in the ui and the docs, not after terminals or panes.
- everything a person can do in the window, a program can do through the api, and the reverse is visible in the window.
- history is kept by default and is the user's own data, on their machine.
- other people can be let in to one session without being given the machine.

## what changes in the plan

- phase 3 (permissions) is no longer optional hardening. it is the base for sharing, web and phone, so it moves ahead of glass in priority when the two compete for time.
- scoped tokens gain a "share" use: a token for one session, read-only or read-write, with an expiry.
- a new phase 6 covers sharing and a web client.
- a new item in the core list: session history (what ran, where, exit status, status changes), readable through the api. see 02, item 7.
- an audit log of api calls by client is added to the permissions work.

## what we do not copy

- "production applications" and "incident response" as product areas. their page defers these and gives no design. dactyl waits until there is something concrete to respond to.
- a hosted service as the default. sharing and web work through the user's own machines or a relay they can host.

## open decisions

- whether a web client is in scope at all, or the phone and desktop clients are enough
- whether sharing is read-only first
- how long history is kept by default
