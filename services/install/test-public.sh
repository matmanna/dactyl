#!/usr/bin/env bash
# installs with the public installer into a scratch HOME, runs what it installed, uninstalls, checks what is left.
# it downloads and runs the released files. INSTALL_URL points at another installer
set -euo pipefail

URL="${INSTALL_URL:-https://get.dactyl.fly}"
D="$(mktemp -d "${TMPDIR:-/tmp}/dpt.XXXXXX")"
D="$(cd "$D" && pwd -P)"
H="$D/home"

. "$(dirname "${BASH_SOURCE[0]}")/test-lib.sh"
finish() {
  status=$?
  stop_mine
  rm -rf "$D"
  exit "$status"
}
trap finish EXIT

mkdir -p "$D/stub" "$D/run" "$H/.claude"
chmod 700 "$D/run"
printf '#!/bin/sh\nexit 0\n' >"$D/stub/systemctl"
chmod +x "$D/stub/systemctl"
echo '{}' >"$H/.claude/settings.json"

# nothing from this shell reaches the install: no HOME, DC_* or XDG_* of a real user
run() {
  env -i HOME="$H" PATH="$D/stub:$H/.local/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$D/run" DC_SESSION=public-test \
    TERM=xterm-256color SHELL=/bin/sh LANG=C.UTF-8 "$@"
}

step "install from $URL"
curl -fsSL "$URL" -o "$D/install.sh"
run timeout 300 sh "$D/install.sh"

step "run"
run timeout 30 dactyl-core --version | grep -q '^dcore [0-9]' || fail "dactyl-core --version"
run timeout 60 dactyl version || fail "dactyl version"
run timeout 60 dactyl update --check || fail "dactyl update --check"

step "uninstall"
run timeout 120 sh "$H/.local/share/dactyl/uninstall.sh" --all --yes
[ -z "$(mine)" ] || fail "uninstall left processes running"
# empty folders may stay, and dactyl-core's own settings and state, which uninstall.sh says it leaves
left="$(cd "$H" && find . ! -type d ! -path './.config/dactyl-core/*' ! -path './.local/state/dactyl-core/*' ! -path './.claude/settings.json')"
[ -z "$left" ] || fail "uninstall left:
$left"
[ "$(cat "$H/.claude/settings.json")" = '{}' ] || fail "the agent settings were not put back"
echo "passed"
