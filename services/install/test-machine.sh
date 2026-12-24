#!/usr/bin/env bash
# installs built release files into a scratch HOME on this machine, runs the server and the window, uninstalls
#   test-machine.sh <dist/releases built with RELEASES_URL=http://127.0.0.1:8737/releases> [screenshot folder]
# needs Xvfb, xwd and a vulkan driver. VK_DRIVER_FILES picks one
set -euo pipefail

[ $# -ge 1 ] || { echo "usage: test-machine.sh <releases folder> [screenshot folder]" >&2; exit 2; }
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIST="$(cd "$1" && pwd)"
SHOTS="${2:-}"
[ -z "$SHOTS" ] || { mkdir -p "$SHOTS"; SHOTS="$(cd "$SHOTS" && pwd)"; }
# short, for unix socket paths
D="$(mktemp -d /tmp/dsm.XXXXXX)"
H="$D/home"
SHARE="$H/.local/share/dactyl"
URL=http://127.0.0.1:8737/releases
SERVER=""
XVFB=""

# processes running a binary from the scratch folder, and nothing else
mine() {
  local p exe
  for p in /proc/[0-9]*; do
    exe="$(readlink "$p/exe" 2>/dev/null || true)"
    case "$exe" in "$D"/*) echo "${p#/proc/}" ;; esac
  done
}
stop_mine() {
  local pids
  pids="$(mine)"
  # shellcheck disable=SC2086
  [ -z "$pids" ] || kill $pids 2>/dev/null || true
  for _ in $(seq 50); do [ -z "$(mine)" ] && return 0; sleep 0.1; done
  # shellcheck disable=SC2046
  kill -9 $(mine) 2>/dev/null || true
}
finish() {
  status=$?
  [ "$status" -eq 0 ] || tail -n 40 "$H/.herdr-app-dactyl/app.log" 2>/dev/null || true
  stop_mine
  [ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null || true
  [ -z "$XVFB" ] || kill "$XVFB" 2>/dev/null || true
  rm -rf "$D"
  exit "$status"
}
trap finish EXIT

step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

mkdir -p "$D/stub" "$D/run" "$D/site" "$H/.claude"
chmod 700 "$D/run"
printf '#!/bin/sh\nexit 0\n' >"$D/stub/systemctl"
chmod +x "$D/stub/systemctl"
ln -s "$DIST" "$D/site/releases"
echo '{}' >"$H/.claude/settings.json"

# nothing from this shell reaches the install: no HOME, DC_* or XDG_* of a real user
run() {
  env -i HOME="$H" PATH="$D/stub:$H/.local/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$D/run" DC_SESSION=machine-test \
    TERM=xterm-256color SHELL="${TEST_SHELL:-/bin/sh}" DISPLAY="${TEST_DISPLAY:-}" \
    VK_DRIVER_FILES="${VK_DRIVER_FILES:-}" DACTYL_UNSIGNED=1 DACTYL_RELEASES_URL="$URL" "$@"
}
dcore() { run timeout 30 "$H/.local/bin/dactyl-core" "$@"; }

(cd "$D/site" && exec python3 -I -m http.server 8737 --bind 127.0.0.1) >"$D/http.log" 2>&1 &
SERVER=$!
for _ in $(seq 50); do curl -fs "$URL/install.sh" -o /dev/null && break; sleep 0.1; done

step "install on $(uname -m), page size $(getconf PAGESIZE)"
run sh "$DIST/install.sh"
dcore --version
run "$SHARE/app/herdr-app" --version
for f in "$H/.local/bin/dactyl-app" "$H/.local/bin/dactyl" "$SHARE/release.json" "$SHARE/dactyl-agent-resume.py" \
  "$H/.local/share/applications/dactyl.desktop" "$H/.herdr-app-dactyl/dactyl/icons/app.png"; do
  [ -e "$f" ] || fail "$f was not installed"
done
run "$H/.local/bin/dactyl" update --check

step "server: start, run, attach, restart, stop"
dcore server start
dcore run --bg 'echo marker-$((6*7)); exec sleep 600'
sleep 1
dcore read t1 | grep -q marker-42 || fail "the program's output is not on its screen"
run python3 -I - "$H/.local/bin/dactyl-core" <<'PY'
import os, pty, select, sys, time
pid, fd = pty.fork()
if pid == 0:
    os.execv(sys.argv[1], [sys.argv[1], "attach", "t1"])
seen, done, end = b"", (0, 0), time.time() + 30
sent = False
while time.time() < end and not done[0]:
    if select.select([fd], [], [], 0.2)[0]:
        try:
            seen += os.read(fd, 4096)
        except OSError:
            time.sleep(0.2)
    if not sent and b"marker-42" in seen:
        os.write(fd, b"\x1c")
        sent = True
    done = os.waitpid(pid, os.WNOHANG)
if not sent or done != (pid, 0):
    sys.exit(f"attach failed, wait {done}: {seen[-400:]!r}")
print("attached, saw the output, detached")
PY
dcore server restart
dcore ls | grep -q '"state":"live"' || fail "the terminal did not survive a restart"
dcore read t1 | grep -q marker-42 || fail "the screen did not survive a restart"
dcore server stop
for _ in $(seq 50); do [ -z "$(mine)" ] && break; sleep 0.1; done
[ -z "$(mine)" ] || fail "server stop left processes running"

step "window on Xvfb"
number="$D/display"
Xvfb -displayfd 3 -screen 0 1280x800x24 -nolisten tcp >/dev/null 2>&1 3>"$number" &
XVFB=$!
for _ in $(seq 100); do [ -s "$number" ] && break; sleep 0.1; done
TEST_DISPLAY=":$(cat "$number")"
# a shell that fills its terminal with one color, so a drawn terminal can be told from a blank window
python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import windows; open(sys.argv[2], "w").write(windows.PAINT)' "$REPO/bench" "$D/paint.sh"
chmod +x "$D/paint.sh"
TEST_SHELL="$D/paint.sh"
home="$H/.herdr-app-dactyl"
mkdir -p "$home/dactyl"
echo '{"telemetry": false}' >"$home/settings.json"
echo '{"frame.welcomed": "done"}' >"$home/shared.json"
echo '{"share": false, "chosen": true}' >"$home/dactyl/telemetry.json"
app() { run env HERDR_APP_HOME="$home" timeout 30 "$SHARE/app/herdr-app" "$@"; }
filled() {
  python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import windows; windows.DISPLAY["name"] = sys.argv[2]; print(int(windows.filled() * 100))' \
    "$REPO/bench" "$TEST_DISPLAY"
}
run timeout 90 "$H/.local/bin/dactyl-app"
for _ in $(seq 120); do app status >/dev/null 2>&1 && break; sleep 0.5; done
app status >"$D/status"
sed -n 1,12p "$D/status"
app do space.new >/dev/null
percent=0
for _ in $(seq 120); do
  percent="$(filled)"
  [ "$percent" -ge 10 ] && break
  sleep 0.5
done
[ -z "$SHOTS" ] || xwd -root -silent -display "$TEST_DISPLAY" | convert xwd:- "$SHOTS/window.png" || true
[ "$percent" -ge 10 ] || fail "the terminal was not drawn (${percent}% of the screen)"
echo "terminal drawn: ${percent}% of the screen"
stop_mine

step "uninstall"
run sh "$SHARE/uninstall.sh" --all --yes
for f in "$H/.local/bin/dactyl-core" "$H/.local/bin/dcore" "$H/.local/bin/dactyl-app" "$H/.local/bin/dactyl" \
  "$SHARE" "$home" "$H/.local/share/applications/dactyl.desktop"; do
  [ ! -e "$f" ] && [ ! -L "$f" ] || fail "$f is still there"
done
[ -z "$(mine)" ] || fail "uninstall left processes running"
echo
echo "passed"
