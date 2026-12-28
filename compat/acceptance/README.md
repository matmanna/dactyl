# acceptance

_which plugins written for rex work on this checkout_

runs published rex plugins, unchanged, against a dactyl checkout and counts the ones that do what their own readme says. nobody's plugin is kept here: `plugins.json` holds each one's repo, pinned commit, licence and needs, and the sources are downloaded when you ask for them. ci does not run this.

## run it

- once, about 270 mb: `compat/acceptance/run.sh --fetch`
- every plugin in the set: `compat/acceptance/run.sh .`
- one plugin, on another checkout: `compat/acceptance/run.sh ../other-checkout rex-sessionizer`
- the names: `compat/acceptance/run.sh --list`. the ones marked `stretch` in `plugins.json` are fetched and run only when named
- look around inside: `compat/acceptance/run.sh --shell --window . rex-sessionizer`

## what it checks

- `setup`: the plugin's own install command finishes, for plugins that have one
- `loads`: `rex config check` finds nothing wrong
- `commands`: `rex actions` lists its actions
- `keys`: the window holds its keys
- `runs`: its main action works from the command line
- `window`: a person can do the main thing in the window, with its key or from the palette

a plugin works when every check it has passes. the checks are in `cases.py`, one function for each plugin.

## what it writes

- one line for each check: `plugin | check | pass/fail | detail`
- `results-BRANCH-DATE.json` and `.md`, and a folder beside them with each plugin's log and screenshots
- all of it in `~/.cache/dactyl/acceptance`. `DACTYL_ACCEPTANCE_DIR` picks another folder
- one run at a time: others wait for a lock file, `lock` in that folder or the one `DACTYL_ACCEPTANCE_LOCK` names. a long run hands it over every few minutes

## what a plugin can reach

- each one runs in its own bubblewrap sandbox, with the window, the core and a hidden display inside it
- it has no network, and it can write only to a scratch folder that is deleted afterwards
- your home, `/run` and `/tmp` are empty in there. the rest of the disk is read only
- it can open the graphics card's render node (`/dev/dri/renderD*`), which the window draws with
- the repos and folders it sees are made up

## what it needs

- linux with `bwrap`, `Xvfb`, `xdotool`, `xwd`, `convert`, `git`, `jq`, `fzf`, `nvim` and `python3` 3.12 or newer
- for `rex-sandbox`: `ssh`, `sshd`, `nc`, `openssl` and `perl`. it is tried with stand-ins for boat and onecli, from `standins`: a sandbox there is a folder on this machine with its own ssh server. it is tried three ways: with a Rex server, as a real Boat sandbox has, with dactyl-core, and with neither
  - the Rex server is `~/.local/opt/rex/1.0.1/rex` or `REX_BIN`. without one, `compat/rex-serve` answers as it
- `dactyl-core` and `herdr-app`. `DACTYL_CORE` and `DACTYL_HERDR_APP` name other copies

## the list people see

- `compat/rex-cli/tried-plugins.json` has the plugins that passed every check, for Settings > Blocks and `dactyl plugin list --tried`
- after a run of the whole set, change it by hand: the day, the commits, and which plugins are on it. `compat/rex-cli/test_plugins.py` fails when a commit differs from `plugins.json`, or when a plugin has no licence
- `about` is one line on what the plugin does, in our own words and under 60 characters
- `own_setup` marks one with no lua to load from its repository. the window leaves it out

## add or update a plugin

- read its source before you run it, and again when you change its `commit`
- add its entry to `plugins.json`. a program needs its release url and `sha256`
- add a function to `cases.py` and name it in `CASES`
- make the last step something only the plugin could have done. the palette runs its nearest match, so a wrong command can look like a right one
