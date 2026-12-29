# contributing

_how to report, change and check things in dactyl_

## before you start

- bugs and ideas go in [issues](https://github.com/matmanna/dactyl/issues)
- talk about a large change in an issue before writing it
- report security problems privately, see [SECURITY.md](SECURITY.md)

## where things are

- the repo map and how to write a mod: [site/content/docs/contribute.mdx](site/content/docs/contribute.mdx)
- `core/` is a fork of herdr-core
  - read [core/UPSTREAM.md](core/UPSTREAM.md) first, and list every hand change there
  - the project rules are in [core/AGENTS.md](core/AGENTS.md)

## never test against a server you use

- the window, the setup scripts and the tests can reach a running dactyl-core or herdr-core
- point a test at its own `HOME`, `XDG_RUNTIME_DIR`, `XDG_STATE_HOME` and `DC_SESSION`
- `services/install/uninstall.sh --all` stops the server and ends its terminals

## checks

run what covers your change.

- `bash tools/check.sh`: the quick checks ci runs on pull requests, except ones that only change root `*.md` files, `brand/` or `site/img/`
- `bash tools/check.sh compat`: the rex and mcp tests, and terminals surviving a `dactyl-core` update; ci runs it when `core/`, `compat/` or `services/bridge/` changes
  - `compat-cli`, `compat-fast`, `compat-lua` and `compat-serve` each run one part of it
  - needs luajit, and builds `core/` unless `DACTYL_CORE=/path/to/dactyl-core` is set
  - the `rex` command line checks in `compat/rex-serve` are skipped unless `REX=/path/to/rex` is set
- `bash tools/check.sh core`: format, clippy and tests of `dactyl-core`; ci runs it on pull requests that change `core/`
  - runs the tests with `cargo nextest` when it is installed, as ci does, and with `cargo test` when it is not
  - needs zig and rust 1.95.0, newer clippy reports lints in upstream code
- `bash tools/check.sh window`: every mod and overlay in the real window; ci runs it on pull requests that change `clients/`, `compat/herdr-app/` or `services/install/app.lock`
  - needs Xvfb, xwd, imagemagick and a vulkan driver
  - set `DACTYL_HERDR_APP=/path/to/herdr-app` and `DACTYL_CORE=/path/to/dactyl-core`, both are copied to a scratch folder first
- the `installer` workflow runs the public installer and uninstaller once a week
- `bench` and `arm` run when their label is added to a pull request, and by hand. remove and add the label for another run
  - add `arm` before a release that changes `core/`, `services/install/` or `clients/linux/setup/`
- actions minutes cost money: run the checks here first, push once, and put related changes in one pull request
- `[skip ci]` in the last commit message skips the cloud checks, for a commit you already checked here
  - not on a pull request into `main`, and never on a release commit: it would stop the release too

one at a time:

- window mods
  - `node clients/linux/tools/test-extras.mjs`
  - `node clients/linux/tools/test-keys.mjs`
  - `node clients/linux/tools/test-palette-match.mjs`
- docs site
  - `cd site && pnpm install && pnpm types:check`
- rex cli, needs `dcore` on `PATH`, starts its own throwaway server
  - `bash compat/rex-cli/test.sh`
- rex lua, needs `dcore` and luajit; set `HOME` to an empty folder
  - `HOME="$(mktemp -d)" sh compat/rex-lua/tests/smoke.sh`
- terminals surviving an update
  - `DCORE=/path/to/dactyl-core python3 -B compat/survive/test.py`

## pull requests

- a change a person would notice goes in `clients/linux/mods/dactyl-whats-new/releases/next/notes.json` in the same pull request: [how](clients/linux/mods/dactyl-whats-new/README.md)
  - link the setting that turns it off when it changes something people already do
- branch from `main`
- keep it small, and say what you ran and what you did not
- short lowercase commit subjects with an area prefix, such as `readme: fix the install line`
- no real session names, paths or hosts in screenshots, tests or docs

## license

- your contribution is under the MIT license in [LICENSE](LICENSE)
- changes under `core/` are under Apache-2.0, see [core/LICENSE](core/LICENSE)
- do not add artwork or code you do not have the right to share; say where third-party files came from
