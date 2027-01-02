#!/usr/bin/env bash
# the checks ci runs: tools/check.sh [all | syntax | mods | browser | bench | install | site | compat | core | window]...
# with no name: all but compat, core and window. compat needs luajit and a dactyl-core (DACTYL_CORE=/path, or it builds core/)
# compat-cli, compat-fast, compat-lua and compat-serve are the four parts of compat
# core is dactyl-core's own format, lint and tests, and needs zig. window opens the real window and needs
# Xvfb, DACTYL_HERDR_APP=/path and DACTYL_CORE=/path. neither is part of all
set -euo pipefail
cd "$(dirname "$0")/.."

syntax() {
  for f in services/install/*.sh agents/*/*.sh bench/run.sh bench/lua/run.sh tools/zig-once.sh compat/herdr-app/hc compat/herdr-app/rex-open compat/rex-lua/tests/smoke.sh compat/rex-lua/tests/ext/run.sh compat/acceptance/run.sh core/distribution/install.sh; do
    sh -n "$f"
  done
  for f in clients/linux/setup/*.sh compat/rex-cli/test.sh clients/linux/tools/test-real-window.sh clients/linux/tools/test-setup.sh services/install/test-public.sh; do
    bash -n "$f"
  done
  for f in agents/resume/*.py bench/*.py bench/lua/*.py brand/tools/*.py clients/linux/setup/*.py clients/linux/tools/*.py clients/linux/browser/*.py clients/linux/browser/dactyl-browser \
    compat/rex-bridge/dactyl-rex compat/rex-cli/rex compat/rex-cli/dactyl compat/rex-lua/dactyl-lua compat/rex-lua/dactyl-block compat/rex-lua/*.py compat/rex-cli/rexskill.py compat/rex-cli/rexapps.py compat/rex-cli/weblinks.py compat/rex-cli/pagestart.py compat/rex-cli/rexremote.py compat/rex-cli/machinelayout.py compat/rex-cli/test_machinelayout.py compat/rex-bridge/rex*.py compat/rex-cli/appaccess.py compat/rex-cli/agentprompts.py compat/rex-cli/sendagent.py compat/rex-cli/paneapi.py compat/rex-cli/test_agent_pane.py compat/rex-cli/test_pi_omp.py compat/rex-cli/pluginmanager.py compat/rex-cli/test_plugins.py compat/rex-cli/test_cache.py compat/rex-cli/test_weblinks.py compat/rex-serve/rex compat/rex-serve/dactyl-rexd compat/survive/test.py compat/acceptance/*.py services/bridge/*.py compat/rex-cli/machinecp.py compat/rex-cli/transfers.py compat/rex-cli/test_transfers.py compat/rex-cli/sshforward.py compat/rex-cli/test_forward.py compat/rex-cli/test_fast.py services/install/test-windows.py services/install/test-windows-real.py services/install/test-macos-parts.py services/install/macos/needs.py tools/changed.py tools/test_changed.py; do
    python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f"
  done
  python3 -B tools/test_changed.py
}

mods() {
  node clients/linux/tools/test-arrange.mjs
  node clients/linux/tools/test-blocks.mjs
  node clients/linux/tools/test-blockopen.mjs
  node clients/linux/tools/test-bring.mjs
  node clients/linux/tools/test-desktop.mjs
  node clients/linux/tools/test-extras.mjs
  node clients/linux/tools/test-colors.mjs
  node clients/linux/tools/test-field.mjs
  node clients/linux/tools/test-hold.mjs
  node clients/linux/tools/test-regroup.mjs
  node clients/linux/tools/test-projects.mjs
  node clients/linux/tools/test-files.mjs
  node clients/linux/tools/test-icons.mjs
  node --experimental-strip-types site/src/components/window-layout.test.mjs
  node clients/linux/tools/test-git.mjs
  node clients/linux/tools/test-git.mjs windows
  node clients/linux/tools/test-session-folder.mjs
  node clients/linux/tools/test-on-windows.mjs
  node clients/linux/tools/test-news.mjs
  node clients/linux/tools/test-go.mjs
  node clients/linux/tools/test-keys.mjs
  node clients/linux/tools/test-layers.mjs
  node clients/linux/tools/test-menus.mjs
  node clients/linux/tools/test-motion.mjs
  node clients/linux/tools/test-slide.mjs
  node clients/linux/tools/test-names.mjs
  node clients/linux/tools/test-settings.mjs
  node clients/linux/tools/test-settings-blocks.mjs
  node clients/linux/tools/test-plugins.mjs
  node clients/linux/tools/test-shortcuts.mjs
  node clients/linux/tools/test-star.mjs
  node clients/linux/tools/test-switch.mjs
  node clients/linux/tools/test-tabclick.mjs
  node clients/linux/tools/test-tips.mjs
  node clients/linux/tools/test-start.mjs
  node clients/linux/tools/test-fit.mjs
  node clients/linux/tools/test-tabs.mjs
  node clients/linux/tools/test-winbuttons.mjs
  node clients/linux/tools/test-tabdrag.mjs
  node clients/linux/tools/test-pull.mjs
  node clients/linux/tools/test-notify.mjs
  node clients/linux/tools/test-popup-rows.mjs
  node clients/linux/tools/test-presets.mjs
  node clients/linux/tools/test-prompt.mjs
  node clients/linux/tools/test-ports-buttons.mjs
  node clients/linux/tools/test-ports-list.mjs
  node clients/linux/tools/test-repeat.mjs
  node clients/linux/tools/test-reply.mjs
  node clients/linux/tools/test-rexask.mjs
  node clients/linux/tools/test-rexkeys.mjs
  node clients/linux/tools/test-retry.mjs
  node clients/linux/tools/test-quicklook.mjs
  node clients/linux/tools/test-web.mjs
  node clients/linux/tools/test-selection.mjs
  node clients/linux/tools/test-copied.mjs
  node clients/linux/tools/test-scroll.mjs
  node clients/linux/tools/test-own-theme.mjs
  node clients/linux/tools/test-scrollbar.mjs
  node clients/linux/tools/test-palette-match.mjs
  node clients/linux/tools/test-themes.mjs
  node clients/linux/tools/test-welcome.mjs
  node clients/linux/tools/test-window.mjs
  node clients/linux/tools/test-worktrees.mjs
  python3 clients/linux/tools/test_colors.py
  python3 clients/linux/tools/test_coreconfig.py
  node clients/linux/tools/test-glass.mjs
  python3 clients/linux/tools/test-import-theme.py
  node services/install/test-worker.mjs
  node services/telemetry/test.mjs
  python3 clients/linux/tools/test_migrate.py
  python3 clients/linux/tools/test_bring_over.py
  python3 clients/linux/tools/test_remote_input.py
  python3 clients/linux/tools/test_settings_keys.py
  python3 -B agents/resume/test.py
  python3 -B compat/rex-lua/tests/macos.py
  python3 -B compat/rex-cli/test_weblinks.py
}

browser() {
  python3 -B clients/linux/browser/test.py
  python3 -B clients/linux/browser/test_config.py
  # skips itself where no chromium is installed
  python3 -B clients/linux/browser/real-test.py
  python3 -B clients/linux/browser/real-devtools-test.py
}

bench() {
  python3 bench/test_compare.py
  python3 -B bench/test_bench.py
  # answers only, one round each; an interpreter that is not installed is skipped
  python3 -B bench/lua/bench.py --quick --only luajit --only lua5.1
}

install() {
  python3 -B compat/rex-cli/test_cache.py
  python3 -B compat/rex-cli/test_machinelayout.py
  python3 -B compat/rex-cli/test_plugins.py
  bash services/install/test-update.sh
  bash services/install/test-macos.sh
  bash services/install/test-uninstall.sh
  bash clients/linux/tools/test-setup.sh
}

site() {
  cd site
  node --version
  node tools/whats-new.mjs --check
  node --test tools/i18n/test.mjs
  node tools/i18n/check.mjs
  npx --yes pnpm@11.28.5 install --frozen-lockfile
  npx --yes pnpm@11.28.5 types:check
}

# each test gets its own home and sockets, so none can reach a server in use
compat() {
  part=${1:-all}
  command -v luajit >/dev/null || { echo "compat needs luajit" >&2; exit 1; }
  core=${DACTYL_CORE:-}
  if [ -z "$core" ]; then
    (cd core && sh scripts/fetch-ghostty.sh && cargo build --locked --release -p dactyl-core)
    core=core/target/release/dactyl-core
  fi
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  mkdir -p "$dir/bin" "$dir/h"
  mkdir -m 700 "$dir/r" "$dir/s"
  command install -m 755 "$core" "$dir/bin/dactyl-core"
  ln -s dactyl-core "$dir/bin/dcore"
  scratch=(env -u DC_TERMINAL_ID -u DC_TERMINAL_SOCKET -u OSC7577_TOKEN -u REX_BLOCK -u DC_SCOPE -u DC_RUNTIME -u DC_SOCKET
    PATH="$dir/bin:$PATH" HOME="$dir/h" XDG_RUNTIME_DIR="$dir/r" XDG_STATE_HOME="$dir/s" DC_SESSION=check)
  # one that fails does not keep the others from running
  failed=
  try() { "${scratch[@]}" "$@" || failed="$failed  $*"$'\n'; }
  if [ "$part" = all ] || [ "$part" = cli ]; then
    try bash compat/rex-cli/test.sh
    try DACTYL_CLI_FAST=0 bash compat/rex-cli/test.sh
    try python3 -B compat/rex-cli/test_agent_pane.py
    try python3 -B compat/rex-cli/test_pi_omp.py
    try python3 -B compat/rex-cli/test_forward.py
    try python3 -B compat/rex-cli/test_transfers.py
  fi
  if [ "$part" = all ] || [ "$part" = fast ]; then
    try python3 -B compat/rex-cli/test_fast.py
  fi
  if [ "$part" = all ] || [ "$part" = lua ]; then
    try sh compat/rex-lua/tests/smoke.sh
    try DACTYL_CORE="$dir/bin/dactyl-core" python3 -B bench/lua/bench.py --quick --only dactyl
  fi
  if [ "$part" = all ] || [ "$part" = serve ]; then
    try python3 -B compat/rex-bridge/test.py
    try python3 -B services/bridge/test.py
    try sh compat/rex-serve/test.sh
    try DCORE="$dir/bin/dactyl-core" python3 -B compat/survive/test.py
    # skips itself where no chromium is installed
    try python3 -B clients/linux/browser/real-comeback-test.py
  fi
  [ -z "$failed" ] || { printf 'failed:\n%s' "$failed" >&2; exit 1; }
}
compat-cli() { compat cli; }
compat-fast() { compat fast; }
compat-lua() { compat lua; }
compat-serve() { compat serve; }

core() {
  cd core
  sh scripts/fetch-ghostty.sh
  cargo fmt --all -- --check
  cargo clippy --locked --all-targets -- -D warnings
  [ -n "${DC_OLD_BIN:-}" ] || echo "the update tests in tests/upgrade.rs skip themselves: set DC_OLD_BIN to the last release's dactyl-core to run them"
  scratch=(env -u DC_TERMINAL_ID -u DC_TERMINAL_SOCKET -u OSC7577_TOKEN -u REX_BLOCK -u DC_SCOPE -u DC_RUNTIME -u DC_SOCKET -u DC_SESSION)
  if command -v cargo-nextest >/dev/null; then
    # nextest runs every test but the ones in doc comments
    "${scratch[@]}" cargo test --locked --doc
    "${scratch[@]}" cargo nextest run --locked --no-fail-fast --config-file ../tools/nextest.toml
  else
    "${scratch[@]}" cargo test --locked --no-fail-fast
  fi
}

window() {
  # DACTYL_WINDOW_OUT: a folder for the log and screenshot of a failure
  bash clients/linux/tools/test-real-window.sh ${DACTYL_WINDOW_OUT:+"$DACTYL_WINDOW_OUT"}
}

[ $# -gt 0 ] || set -- syntax mods browser bench install site
[ "$*" != all ] || set -- syntax mods browser bench install site compat
for name in "$@"; do
  case $name in syntax | mods | browser | bench | install | site | compat | compat-cli | compat-fast | compat-lua | compat-serve | core | window) ;; *) echo "no check called $name" >&2; exit 2 ;; esac
done
for name in "$@"; do
  echo "== $name"
  # a plain child process, so set -e holds inside the function
  (set -e; "$name")
done
echo "passed: $*"
