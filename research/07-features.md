# planned features

_what dactyl is meant to do, where each idea came from, and its state on 2026-12-17_

state values: drawn (a mockup exists in paper), planned (agreed in discussion), idea (raised, not agreed). nothing is built yet.

## sessions and layout

- studio sidebar: machines, projects, sessions (from rex) - drawn
- panes with split and close, tabs per workspace (both) - drawn
- device switcher with filter, per-machine sessions and shortcuts (from rex) - drawn
- session survives closing the window (both) - planned
- command palette for everything not in the main window - drawn

## status

- six states: working, blocked, done, failed, resuming, offline - drawn in the style guide
- activity view grouped blocked, working, done (from rex) - drawn
- status from osc sequences where programs send them, with a fallback matcher per agent - planned
- deploys as a sidebar group with their own status (from rex) - drawn

## resume

- restore layout, folders and scrollback after a server restart (both) - planned
- screen history on by default (herdr has it off) - planned
- agent resume by session id (herdr does this today) - planned, inherited if built on `herdr-core`
- resume rules for any program (from rex; herdr lacks this) - drawn as a settings page
  - `npm run dev`: relaunch in the same folder
  - `claude`: resume the last conversation
  - `nvim`: relaunch with the same files
  - `ssh *`: reconnect
  - `psql`: leave closed
- ask before relaunching on a remote machine - drawn
- a divider in the pane marking where a program resumed - drawn
- support for `OSC 7577` so programs can report their own resume command - idea

## machines

- remote machines over the user's ssh config - planned
- add remote host from the palette or the switcher - drawn as menu entries only

## phone

- activity, studio and terminal screens - drawn
- answer an agent's permission request with yes and no buttons - drawn
- key row for esc, tab, ctrl and arrows - drawn
- pairing by qr code - planned
- machines tab - planned, not drawn

## extensions

- out-of-process extensions with declared permissions - planned
- extension commands in the palette - drawn as entries
- a browser for extensions - planned, not drawn
- compatibility with existing herdr plugins - planned if built on `herdr-core`
- reference extension: git changes panel - idea

## appearance

- native look per platform, see [05-platforms.md](05-platforms.md) - planned
- user theme file for terminal colors and font - planned
- settings pages other than resume (general, appearance, agents, machines, phone, extensions, keyboard) - listed, not drawn

## not planned

- a web or android client
- a qt shell for kde
- a brand row or logo inside the window
