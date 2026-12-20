# superlogical's vision

_what the makers of rex say they are building, and what it means for dactyl_

source: https://www.superlogical.com/vision, read 2026-12-17 through a fetch tool and paraphrased. the page loaded in full. its updates, privacy and press kit links were not read.

## what the page says

- the goal: a multiplexer for all work, not only terminals
  - the page lists local development, remote access, coding agents, background jobs, production applications, live debugging, sandboxes, shared terminals, incident response and operational history
- the problem it describes
  - software work spans local machines, remote hosts, sandboxes, services and production
  - work happens three ways: a person at an interface, automatic jobs (ci, background processes), and parallel agents
  - today each has its own tools: interactive tools assume a person, automatic work ends up in jobs and logs, production sits behind separate controls
  - the page says ai made this split more costly but did not cause it
- the missing piece, in its words: a durable session around the work itself
  - spans apps and environments
  - carries relevant context by default
  - exposes structured data and actions
  - keeps history
  - can be driven by software while staying visible to and controllable by people
- the plan has three parts
  1. build an excellent multiplexer
  2. make everything in it composable
  3. make it safe and operable in production
- part 1 is a terminal multiplexer
  - long-lived sessions of terminal blocks; close the app, reconnect from another device, resume
  - reachable through the web and native macos and ios apps
  - live session sharing with other people is built in from the start
  - native scrollback, selection and scrolling
- parts 2 and 3 are deferred: the page says more will come later
- the team: mitchell hashimoto (ghostty, hashicorp), jack pearkes (hashicorp), alasdair monk and hector simpson (design at poolside, vercel, heroku, hashicorp)
- funded by two venture firms and a list of individuals

## what the page does not say

- licence, open or closed source
- pricing or business model
- linux, windows or android
- protocols
- dates
- anything it will not do

## what this changes for dactyl

- rex is the first step of a larger product. the terminal is where it starts, and sessions, structured data and production controls are where it is going.
- the session is the unit, not the terminal. a session holds terminals now and other things later.
- sharing a live session with other people is a first-version feature for them. dactyl had it nowhere.
- web access is a first-version client for them. dactyl had desktop and phone only.
- "structured data and actions" and "drivable by software" describe what herdr-core already does for terminals (`hc run`, `hc send`, `hc wait`, `hc events`, the openrpc schema). this is the area where the herdr base is ahead today.
- "keeps history" goes further than saved screens: a record of what ran, where, and what happened.
- "safe and operable in production" means permissions, audit and controls, which matches the scoped tokens item already in the plan and raises its priority.
- the team has design leads from vercel and heroku and the author of ghostty. matching their polish is a real cost, and dactyl should compete on being open, scriptable and on linux, not on out-polishing them.

## where dactyl can differ

- open source, apache 2.0 base
- linux first; the page names web, macos and ios only
- self-hosted by default
- agents can drive it today through a documented api
- the window is restylable by the user

## gaps this adds to the list

1. live session sharing with other people
2. a web client
3. durable history of a session beyond the last screen
4. an audit record of who or what did what
5. production controls (part 3; undefined by them so far)

these are added to [../plan/01-gap-analysis.md](../plan/01-gap-analysis.md) and placed in [../plan/04-sequence.md](../plan/04-sequence.md).
