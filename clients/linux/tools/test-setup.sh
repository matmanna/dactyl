#!/usr/bin/env bash
# sets up app homes in a scratch folder with install.sh and with run-dactyl.sh, using a stand-in herdr-app
set -euo pipefail

SETUP="$(cd "$(dirname "${BASH_SOURCE[0]}")/../setup" && pwd)"
D="$(mktemp -d)"
trap 'rm -rf "$D"' EXIT
FAIL=0
check() { if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1"; FAIL=1; fi; }

mkdir -p "$D/stubs" "$D/run" "$D/h/.claude"
for name in herdr-app systemctl; do printf '#!/bin/sh\nexit 0\n' >"$D/stubs/$name"; done
chmod +x "$D"/stubs/*
run() {
  env -i HOME="$D/h" PATH="$D/stubs:/usr/bin:/bin" TMPDIR="${TMPDIR:-/tmp}" DC_SESSION=setup-test \
    XDG_RUNTIME_DIR="$D/run" XDG_STATE_HOME="$D/h/state" "$@"
}

: >"$D/h/.claude/settings.json"
code=0
run bash "$SETUP/install.sh" --home "$D/a" --no-switch >"$D/install.log" 2>&1 || code=$?
check "setup finishes with an empty claude settings file" "$code"
[ "$code" = 0 ] || cat "$D/install.log"
code=0; [ -L "$D/h/.local/bin/dactyl" ] || code=1
check "and links the dactyl command" "$code"
code=0; [ -f "$D/h/.claude/settings.json" ] && [ ! -s "$D/h/.claude/settings.json" ] || code=1
check "and leaves that file as it was" "$code"

# herdr-app status answers, so this only refreshes the files
code=0
run env DACTYL_APP_HOME="$D/b" bash "$SETUP/run-dactyl.sh" >"$D/run.log" 2>&1 || code=$?
check "run-dactyl.sh runs on a new home" "$code"
code=0
diff -r -x updater "$D/a" "$D/b" >"$D/diff" || code=1
check "and gives it the same files as install.sh" "$code"
[ "$code" = 0 ] || cat "$D/diff"
echo old >"$D/b/dactyl/lua/luahost.py"
run env DACTYL_APP_HOME="$D/b" bash "$SETUP/run-dactyl.sh" >"$D/run.log" 2>&1
code=0; cmp -s "$D/a/dactyl/lua/luahost.py" "$D/b/dactyl/lua/luahost.py" || code=1
check "an old lua file is replaced at the next launch" "$code"
exit "$FAIL"
