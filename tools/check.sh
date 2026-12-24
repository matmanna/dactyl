#!/usr/bin/env bash
# the checks ci runs on a pull request: tools/check.sh [all | syntax | mods | bench | install | site | compat]...
# with no name: all but compat, which needs luajit and a dactyl-core (DACTYL_CORE=/path, or it builds core/)
set -euo pipefail
cd "$(dirname "$0")/.."

syntax() {
  for f in services/install/*.sh agents/*/*.sh bench/run.sh compat/herdr-app/hc compat/rex-lua/tests/smoke.sh core/distribution/install.sh; do
    sh -n "$f"
  done
  for f in clients/linux/setup/*.sh compat/rex-cli/test.sh; do
    bash -n "$f"
  done
  for f in agents/resume/*.py bench/*.py brand/tools/*.py clients/linux/setup/*.py clients/linux/tools/*.py \
    compat/rex-bridge/dactyl-rex compat/rex-cli/rex compat/rex-lua/dactyl-lua compat/rex-lua/dactyl-block compat/rex-lua/rexlayout.py compat/rex-cli/rexskill.py services/bridge/*.py; do
    python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f"
  done
}

mods() {
  node clients/linux/tools/test-arrange.mjs
  node clients/linux/tools/test-extras.mjs
  node clients/linux/tools/test-hold.mjs
  node --experimental-strip-types site/src/components/window-layout.test.mjs
  node clients/linux/tools/test-keys.mjs
  node clients/linux/tools/test-motion.mjs
  node clients/linux/tools/test-settings.mjs
  node clients/linux/tools/test-switch.mjs
  node clients/linux/tools/test-notify.mjs
  node clients/linux/tools/test-popup-rows.mjs
  node clients/linux/tools/test-ports-buttons.mjs
  node clients/linux/tools/test-quicklook.mjs
  node clients/linux/tools/test-scroll.mjs
  node clients/linux/tools/test-palette-match.mjs
  node clients/linux/tools/test-themes.mjs
  node clients/linux/tools/test-window.mjs
  node clients/linux/tools/test-glass.mjs
  python3 clients/linux/tools/test-import-theme.py
  node --check services/install/worker.js
  node services/telemetry/test.mjs
  python3 clients/linux/tools/test_migrate.py
  python3 clients/linux/tools/test_remote_input.py
  python3 clients/linux/tools/test_settings_keys.py
}

bench() {
  python3 bench/test_compare.py
}

install() {
  bash services/install/test-update.sh
  bash services/install/test-uninstall.sh
}

site() {
  cd site
  node --version
  npx --yes pnpm@11.28.5 install --frozen-lockfile
  npx --yes pnpm@11.28.5 types:check
}

# each test gets its own home and sockets, so none can reach a server in use
compat() {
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
  scratch=(env -u DC_TERMINAL_ID -u DC_TERMINAL_SOCKET -u DC_SCOPE -u DC_RUNTIME -u DC_SOCKET
    PATH="$dir/bin:$PATH" HOME="$dir/h" XDG_RUNTIME_DIR="$dir/r" XDG_STATE_HOME="$dir/s" DC_SESSION=check)
  "${scratch[@]}" python3 -B compat/rex-bridge/test.py
  "${scratch[@]}" python3 -B services/bridge/test.py
  "${scratch[@]}" bash compat/rex-cli/test.sh
  "${scratch[@]}" sh compat/rex-lua/tests/smoke.sh
}

[ $# -gt 0 ] || set -- syntax mods bench install site
[ "$*" != all ] || set -- syntax mods bench install site compat
for name in "$@"; do
  case $name in syntax | mods | bench | install | site | compat) ;; *) echo "no check called $name" >&2; exit 2 ;; esac
done
for name in "$@"; do
  echo "== $name"
  # a plain child process, so set -e holds inside the function
  (set -e; "$name")
done
echo "passed: $*"
