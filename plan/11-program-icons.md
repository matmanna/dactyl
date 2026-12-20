# program icons: rendering, mapping and detection

_how a running command becomes an icon, and how that icon is drawn everywhere it appears_

written 2026-12-18. this is the build spec for the icon work. [10-icon-stacks.md](10-icon-stacks.md) covers how stacks and decks order themselves; this file covers what is drawn and which icon a command gets.

sources

- herdr-app's mod guide and type file in the demo home (`~/.herdr-app-dactyl/AGENTS.md`, `herdr.d.ts`), read 2026-12-18
- the icon set in `design/icons/`, built by `design/tools/build_icons.py`
- paper artboards "Program icons, full set", "Program icons, wide set", "Icon stacks"
- not read: herdr-app's rust source for program detection. everything about detection below comes from the mod guide's description of it

## the short version

- herdr-app already detects programs. every pane carries a `program` with a `key` ("claude", "nvim", "shell", "program"), a name, an icon and a tile colour
- dactyl does not write its own detector for v1. it maps herdr's program keys to dactyl tiles and adds entries through `programs.json`
- three things herdr's detection does not give a mod today, each needing more work
  - the command's arguments (so `docker compose up` and `docker build` look the same)
  - the task a command is doing (tests, a dev server, a migration)
  - every program in a pane's process tree, only the one in front

## part 1: rendering

### the tile

- shape: rounded square, corner radius 23.4 percent of the side (15 on a 64 unit tile). wide tile: 82x64 units, radius 18
- fill: the program's colour, flat
- lighting, top to bottom
  - white at 26 percent fading to nothing by the middle
  - black at 18 percent at the bottom edge
  - a soft white glow from the top left, 22 percent
  - a 1.5 unit white rim on the top edge, 55 percent, gone by 35 percent of the height
- near-black tiles (luminance under 0.08): lighting drops to 10 percent, plus a 1 unit white outline at 16 percent
- near-white tiles (luminance over 0.8): lighting drops to 10 percent, no glow, plus a 1 unit black outline at 10 percent
- mark: centred, 37.5 units on a 64 unit tile (59 percent), one colour, with a 1.1 unit drop shadow at 28 percent (12 percent on light tiles)

### sizes

| place | form | front tile |
| --- | --- | --- |
| sidebar row | stack | 22 px |
| activity row | stack | 28 px |
| tab | deck, or plain tile for one program | 22 px high |
| pane header | plain mark, no tile, in the text colour | 14 px |
| device switcher row | plain tile | 20 px |
| palette row | plain tile | 22 px |
| phone session title | stack | 32 px |

- at 16 px and under, drop the rim and the mark shadow. they turn to noise
- at 22 px the mark is 13 px. marks with fine detail (rust's gear, kubernetes' wheel) are not legible; that is accepted for now

### stacks and decks

- geometry, limits and ordering are in [10-icon-stacks.md](10-icon-stacks.md)
- every tile in a stack or deck sits on a ring 2.5 units thick in the colour of whatever is behind it
  - sidebar row plain: the sidebar colour. hovered: the hover colour. selected: the selected row colour
  - tab: the top bar colour, or the active tab fill
- slivers in a stack are flat colour with no mark and no lighting

### states drawn on the icon

- needs you: blue dot, 6 units radius on a 9 unit ring, top right of the front tile. the blocked program moves to the front
- session not focused and idle: no change. the icon does not dim; the row text does
- program exited, pane kept: the tile at 45 percent opacity
- remote machine unreachable: the tile at 45 percent opacity. the row carries the reason, not the icon
- working and done are not drawn on the icon. the row's dots and labels carry them

### in herdr-app's mod toolkit

- mods draw with `svg(path)` for one-colour marks and `image(path)` for pictures
- two ways to draw a tile, in order of preference
  1. `image()` of the finished tile svg from `design/icons/`. exact match to the mockups if the app's svg renderer handles gradients and the drop shadow filter. not verified
  2. a `div` with the tile colour and radius, the mark drawn with `svg()` in the mark colour. loses the lighting, keeps the colour and shape. this is what the demo does today
- the toolkit has no rotation in this build (`herdr-app check` rejects `.rotate`, per [09-phase-0-findings.md](09-phase-0-findings.md)), so a deck's tilt needs either pre-built deck images or a newer toolkit
  - until then: decks use offset and scale only, front tile largest

### fallbacks

- program known to herdr but with no dactyl tile: herdr's own icon as the mark, on a tile in herdr's `tile` colour, or `#3A3F4B` if it has none
- program unknown to both (`key` is "program"): the first letter of the process name, upper case, on a tile whose colour is picked from a fixed list of 8 by hashing the name. the same name always gets the same colour
- shell: the dactyl shell tile

## part 2: which icon a command gets

### order of precedence

1. the user's own entry in `programs.json`
2. what the program reports about itself (`OSC 7501` `app`, for agents)
3. the task rule, when the command line matches one (see below). needs arguments; not available to mods today
4. the foreground process, after unwrapping interpreters and runners
5. the shell tile

### process to icon

keys are herdr's program keys. "dactyl tile" is the file name in `design/icons/` without the extension. rows marked (h) keep herdr's icon as the mark until dactyl has a tile.

agents

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `claude` | claude | claude-code |
| `codex` | codex | codex |
| `opencode` | opencode | opencode |
| `pi` | pi | pi |
| `crush` | crush | crush |
| `gemini` | gemini | gemini |
| `agent`, `cursor-agent` | cursor | cursor |
| `amp` | amp | amp |
| `copilot` | copilot | copilot |
| `goose` | goose | goose |
| `kiro` | kiro | kiro |
| `grok` | grok | grok |
| `ollama` | ollama | ollama |
| `fx` | not in herdr's table | fx (vercel's fx) |
| `droid` | not in herdr's table | droid |
| `devin` | not in herdr's table | devin |
| `junie` | not in herdr's table | junie |
| hermes, kimi, omp, qoder, antigravity, prime-agent, mastracode, command-code | same name | (h) |

editors and terminal programs

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `bash`, `zsh`, `fish`, `sh`, `nu` | shell | shell |
| `nvim` | nvim | neovim |
| `vim`, `vi` | vim | vim |
| `hx` | hx | helix |
| `emacs`, `emacsclient` | emacs | emacs |
| `micro` | not in herdr's table | micro |
| `kak` | not in herdr's table | kakoune |
| `htop` | htop | htop |
| `btop` | not in herdr's table | btop |
| `k9s` | not in herdr's table | k9s |
| `yazi`, `ranger`, `lf`, `nnn` | not in herdr's table | yazi for yazi, folder for the rest |
| `bat`, `less`, `more` | less (bat not listed) | bat for bat, file for the rest |
| `delta` | not in herdr's table | delta |
| `rclone` | not in herdr's table | rclone |
| `tmux` | tmux | (h) |
| `ssh`, `mosh` | ssh | (h) |
| `nano` | nano | (h) |

languages and runtimes

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `python`, `python3`, `ipython` | python | python |
| `node` | node | node |
| `tsc`, `tsx`, `ts-node` | tsc | typescript |
| `bun` | bun | bun |
| `ruby`, `irb` | ruby | ruby |
| `go` | go | go |
| `deno` | deno | deno |
| `cargo`, `rustc` | cargo | rust |
| `swift` | swift | swift |
| `zig` | zig | zig |
| `php` | php | php |
| `iex`, `mix`, `elixir` | iex | elixir |
| `dart` | dart | dart |
| `julia` | julia | julia |
| `clang`, `gcc`, `cc` | not in herdr's table | clang |
| java, kotlin, scala, lua, perl, r, ocaml, ghci, erl, dotnet | same name | (h) |

packages, builds and version control

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `git` | git | git |
| `lazygit`, `tig`, `gitui` | lazygit | git |
| `gh` | gh | github |
| `glab` | glab | gitlab |
| `jj` | not in herdr's table | jj |
| `pnpm` | pnpm | pnpm |
| `uv`, `uvx` | uv | uv |
| `pixi` | not in herdr's table | pixi |
| `brew` | brew | homebrew |
| `nix`, `nix-shell`, `nix-build` | nix | nix |
| `mise` | not in herdr's table | mise |
| `turbo` | turbo | turborepo |
| `bazel`, `bazelisk` | not in herdr's table | bazel |
| `gradle`, `gradlew` | gradle | gradle |
| `task` | not in herdr's table | task |
| `moon` | not in herdr's table | moon |
| npm, yarn, make, cmake, mvn, poetry, composer, apt, dnf, pacman | same name | (h) |

frameworks and platforms

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `vite` | vite | vite |
| `vitest` | vitest | tests |
| `jest`, `pytest` | jest, pytest | tests |
| `expo` | expo | expo |
| `flutter` | flutter | flutter |
| `jupyter` | jupyter | jupyter |
| `stripe` | not in herdr's table | stripe |
| `shopify` | not in herdr's table | shopify |
| next, nuxt, astro, tauri, electron, webpack, esbuild, eslint, prettier, biome, ruff, prisma, django-admin, flask, fastapi | same name | (h) |

data

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `psql`, `pgcli` | psql | postgres |
| `redis-cli` | redis-cli | redis |
| `sqlite3`, `litecli` | sqlite3 | sqlite |
| `duckdb` | not in herdr's table | duckdb |
| `snowsql` | not in herdr's table | snowflake |
| `mysql`, `mycli`, `mongosh` | mysql, mongosh | database |
| `jq`, `jless` | not in herdr's table | json |
| `glow`, `mdcat` | not in herdr's table | markdown |

deployment and infrastructure

| command | herdr key | dactyl tile |
| --- | --- | --- |
| `docker`, `docker-compose` | docker | docker |
| `podman` | podman | podman |
| `orb` | not in herdr's table | orbstack |
| `kubectl`, `helm` | kubectl, helm | kubernetes |
| `tilt` | not in herdr's table | tilt |
| `terraform`, `tofu` | terraform | terraform |
| `packer`, `vagrant`, `vault`, `consul`, `nomad`, `waypoint` | not in herdr's table | same name |
| `vercel` | vercel | vercel |
| `wrangler` | wrangler | cloudflare |
| `railway`, `render`, `heroku`, `modal`, `tailscale`, `caddy` | caddy only | same name |
| `az` | not in herdr's table | azure |
| fly, netlify, gcloud, supabase, nginx, ansible | same name | (h) |

### name clashes

- `fx` is both vercel's fx and a json viewer with the same command name. the process name cannot tell them apart. dactyl maps `fx` to vercel's fx; users of the json viewer can override it in `programs.json`
- the mark for fx comes from rex-rune's glyph files. i have not confirmed the command name vercel's fx runs under; `fx` is a guess from the glyph's file name

### task rules

a task rule looks at the whole command line and can override the process icon. first match wins.

| pattern | icon | why |
| --- | --- | --- |
| `* test`, `* run test*`, `cargo nextest`, `go test`, `pytest`, `vitest`, `jest`, `rspec` | tests | the task matters more than the runner |
| `tail -f`, `journalctl -f`, `docker logs`, `docker compose logs`, `kubectl logs`, `stern` | logs | |
| `* migrate`, `* db:migrate`, `prisma migrate`, `alembic`, `sqlx migrate` | database | |
| `* install`, `* add`, `* sync` on a package manager | package | |
| `docker compose *`, `docker build`, `docker run` | docker | stays docker; listed so later rules do not claim it |
| `<package manager> run <script>` or `<package manager> <script>` | see "scripts" below | |
| `ssh <host> <command>` | the icon for `<command>` | the remote command is what is running |
| `sudo`, `env`, `time`, `nice`, `watch`, `xargs`, `doas`, `nohup` then a command | the icon for the command after it | wrappers are skipped |

scripts

- `pnpm dev`, `npm run build` and the like name a script, not a program
- resolve by reading `scripts.<name>` in the nearest `package.json` above the pane's working directory and matching its first command (`vite`, `next dev`, `tsc -b`)
- same idea for `make <target>` (no lookup, keep make), `just <recipe>` (keep the runner), `cargo run` (keep rust), `uv run <tool>` (the tool)
- when the lookup fails, keep the package manager's icon
- cache per working directory, and drop the cache when the file's modified time changes

### interpreters and runners

- herdr-app already unwraps these: per the mod guide, `node .../vite` shows as vite and `npx vitest` as vitest
- its list is extendable with `"interpreters": [...]` in `programs.json`
- dactyl adds: `uvx`, `pipx`, `bunx`, `pnpm dlx`, `yarn dlx`, `mise exec`, `nix run`, `direnv exec`, `poetry run`

## part 2b: simple icons as a fallback

simple icons (`simple-icons` on npm) is a set of brand marks, each with a slug, a title and a brand colour. checked 2026-12-18: version 16.41.0, licence CC0-1.0, 3478 icons, 16 MB unpacked. `data/simple-icons.json` lists `title`, `slug`, `hex`, `source`, `aliases` per icon; the marks are `icons/<slug>.svg` on a 24 unit box.

### where it sits

precedence becomes

1. the user's entry in `programs.json`
2. the program's own report
3. task rule (when arguments exist)
4. dactyl's hand-mapped tile (the tables above)
5. herdr's icon on a tile
6. simple icons match
7. letter tile

- it never overrides a hand-mapped tile or a herdr icon. it only replaces the letter tile
- it is also the source for missing tiles at build time: a mark and a colour for programs dactyl wants but has no glyph for (react, next.js, kotlin, tmux, google cloud)

### why not match everything at run time

matching a process name straight against 3478 slugs gives wrong answers. found by checking real slugs:

| command | simple icons slug it hits | what it is |
| --- | --- | --- |
| `make` | make | Make, the automation service |
| `less` | less | Less, the css language |
| `target` | target | the retailer |
| `x` | x | the social network |
| `apple` | apple | the company |

- some hits are right: `go`, `git`, `curl`, `htop`, `bat`, `tmux`, `task`, `helm`, `nginx`, `ansible`
- some brands are absent: no slug for openai, amazon web services, azure, visual studio code, c#, lazygit
- brand colours are often unusable as a tile: deno, bun, rust, next.js and openjdk are all `000000`; docker is `6172FF`, not the blue people expect

### how matching works

- at build time, a script produces `simple-icons-map.json`: command name -> slug, with the hex
  - input 1: a reviewed alias table kept in the repo (`kubectl` -> kubernetes, `psql` -> postgresql, `nvim` -> neovim, `tf` -> terraform, `gcloud` -> googlecloud, `next` -> nextdotjs, `java` -> openjdk)
  - input 2: exact slug matches for command names, minus a deny list
  - the deny list holds every posix and coreutils command name, shell builtins, and any slug under 4 characters unless the alias table names it
  - the script prints every automatic match so a person can review the list before it ships
- at run time, the mod looks the unwrapped process name up in that map. no fuzzy matching, no title matching, no network
- a run-time miss is a letter tile, same as today
- users can pin or block a match in `programs.json` (`"simpleicon": "slug"` or `"simpleicon": false`); this key is dactyl's own and is read by the dactyl mods, herdr-app ignores it

### rendering a match

- tile colour: the icon's `hex`
- mark colour: white, or `#111111` when the hex has luminance over 0.6
- if the hex is `000000` or luminance is under 0.08, the tile is `#1C1D21` with the usual light outline, so black brands do not all look the same hole
- the mark is scaled from its 24 unit box to the same 59 percent of the tile as other marks
- same lighting as every other tile, so a fallback tile is not visibly second class

### shipping it

- pin the version. the set removes brands between major versions when owners ask
- do not ship all 3478 files. generate only the marks named in the map (a few hundred) into the app home
- mods cannot use npm. the build script runs outside the app and writes plain svg files plus the json map
- CC0 covers the collection, not the trademarks. some entries carry their own licence or guidelines in the data file (`license`, `guidelines` fields when present); the build script should refuse entries whose licence field is not on an allow list

### task matching

- simple icons has no icons for tasks (tests, logs, migrations). task rules keep using dactyl's own marks
- a task rule still wins over a simple icons match, since it runs earlier in the precedence list

## part 3: detection

### what exists today

- herdr-core reports a pane's foreground process: `pid`, `name`, `cwd`, `signal` (per [09-phase-0-findings.md](09-phase-0-findings.md), from the core binary's strings; not read in source)
- herdr-app turns that into `program` for each pane, using its built-in table of 124 programs plus `programs.json`
- "it follows what runs in the terminal now, else what it started with" (mod guide)
- agents that send `OSC 7501` are identified by their own report, which wins over the process name
- mods read it through `panes()`, `agents()` and `spaces()`, which re-render on change. no polling

### what is missing

| gap | effect | fix | where |
| --- | --- | --- | --- |
| no arguments | task rules and script lookup cannot run | add `argv` to the foreground report, and pass it to mods as `program.command` | herdr-core, herdr-app |
| only the front process | a pane running `pnpm dev` that spawned vite and tsc shows one icon | report the foreground process group's members, capped at 8 | herdr-core |
| one program per pane | a stack counts panes, not programs | acceptable. a stack is "one entry per distinct program across the session's panes" | none |
| no history | cannot order a stack by recency | the mod keeps a per-session list in memory, updated on each render | mod |
| remote panes | detection has to run on the remote core | already does, since core runs there. confirm arguments travel too | herdr-core |

### detection steps, when arguments are available

1. read the foreground process group of the pane's terminal: leader pid, name, argv, cwd
2. skip wrappers (`sudo`, `env`, `time`, `watch`, and the rest of that row above)
3. unwrap interpreters and runners to the script or tool they run
4. if an agent in the pane reports `app`, use it and stop
5. try task rules against the unwrapped command line
6. look the process name up in the program table (`match` lists included)
7. fall back to "program" with the letter tile, or shell if the leader is the shell

### timing

- core already emits a change when the foreground process changes; the mod re-renders on it
- hold a new program for 1 second before it reorders a stack, so `ls` and `git status` do not flicker the icon. the icon of a plain single-program row may update at once
- script lookups run off the render path and update the icon when they return

### privacy and safety

- arguments can contain secrets (`--token=...`, connection strings). they are used for matching only
  - never written to logs, the audit log, session history or telemetry
  - never sent to a paired phone or a shared session; those get the resolved icon key and name
  - the tooltip shows the program name, not the command line
- reading `package.json` is a read of a file the user already has open in that directory. no other files are read for detection
- no detection step runs a command

### a stopgap without core changes

- a mod can call `exec("ps", ["-o", "args=", "-p", pid])` on the pane's machine to get arguments, if it can learn the pid. `herdr.d.ts` does not show a pid on a pane, so this likely does not work today
- the title a program sets is available (`title`). some tools put the command there. it is unreliable and is not used for icons
- so for now: process-name mapping only, task rules listed above wait for `argv`

### correction, 2026-12-18: core does report arguments

- a read-only check of a live terminal showed `hc get <terminal>` returning `"foreground":{"argv":[...],"cwd":...,"name":"ruby","pid":...}`. so herdr-core has the foreground argv; the earlier line in this file saying it reports only `pid`, `name`, `cwd`, `signal` was wrong
- what is still open is whether a mod can read that argv for a pane without running a command per render. not checked yet
- if it can, task rules and script lookup do not need an upstream change

### known miss: programs that rewrite their process title

- `bundle exec jekyll serve --port 4001` showed a letter tile
- cause, from the same check: bundler loads the target inside the ruby process and sets the process title, so the argv is one element, `/usr/sbin/jekyll serve --port 4001`. herdr-app unwraps `ruby` to that whole string, finds no entry, and reports the program as unlisted
- herdr's table already treats `ruby` and `bundle` as interpreters, so adding them in `programs.json` changes nothing
- dactyl's fix: when the program is unlisted, match on the first word of its name, and use the same first word for the letter tile and for grouping in a stack
- better fix, upstream: split a one-element argv on spaces before unwrapping, and fall back to the interpreter's own entry (ruby) when the unwrapped name is unlisted
- other tools that set their process title may hit the same thing. none confirmed yet

## part 4: what to build first

1. `programs.json` entries that map herdr keys to dactyl tile colours and marks, for every row above that has a dactyl tile
2. tiles drawn from `design/icons/` in the sidebar, tabs, device switcher and palette
3. stacks in sidebar rows and decks in tabs, with the per-session recency list kept by the mod
4. letter tile for unknown programs
5. simple icons map and tiles (part 2b)
6. ask upstream for `argv` on the foreground report, then task rules and script lookup

## open questions

- does herdr-app's svg renderer draw gradients and filters in `image()`. decides whether tiles keep their lighting
- should `vitest` show the tests tile or the vite tile. this file says tests
- is replacing a brand icon with a task icon (tests, logs) clearer or more confusing in a stack
- licence: herdr-app's bundled icons carry their own licence files (`icons/LICENSES.md` in the app home); dactyl's rex-rune marks still need replacing from each owner's brand kit before shipping
