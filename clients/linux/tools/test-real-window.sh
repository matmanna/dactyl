#!/usr/bin/env bash
# installs this checkout's client into a scratch home, opens the real window on a hidden display,
# checks every mod and opens every overlay
#   DACTYL_HERDR_APP=/path/to/herdr-app DACTYL_CORE=/path/to/dactyl-core test-real-window.sh [folder for a failure's log and screenshot]
# needs Xvfb, xwd, imagemagick and a vulkan driver. both binaries are copied into the scratch folder and run only there
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
[ -x "${DACTYL_HERDR_APP:-}" ] || { echo "set DACTYL_HERDR_APP to a herdr-app binary (services/install/app.lock names the version)" >&2; exit 2; }
[ -x "${DACTYL_CORE:-}" ] || { echo "set DACTYL_CORE to a dactyl-core binary" >&2; exit 2; }
for tool in Xvfb xwd convert; do
  command -v "$tool" >/dev/null || { echo "needs $tool" >&2; exit 2; }
done
OUT="${1:-}"
[ -z "$OUT" ] || { mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"; }

D="$(mktemp -d "${TMPDIR:-/tmp}/dww.XXXXXX")"
D="$(cd "$D" && pwd -P)"
H="$D/home"
A="$H/.herdr-app-dactyl"
XVFB=""
DISPLAY_NAME=""
VK="${VK_DRIVER_FILES:-}"
if [ -z "$VK" ]; then
  for f in /usr/share/vulkan/icd.d/lvp_icd*.json; do [ ! -e "$f" ] || VK="$f"; done
fi

# processes running a binary from the scratch folder, and nothing else
mine() {
  local p exe
  for p in /proc/[0-9]*; do
    exe="$(readlink "$p/exe" 2>/dev/null || true)"
    case "$exe" in "$D"/*) echo "${p#/proc/}" ;; esac
  done
}
finish() {
  status=$?
  if [ "$status" -ne 0 ]; then
    tail -n 40 "$A/app.log" 2>/dev/null || true
    if [ -n "$OUT" ]; then
      cp "$A/app.log" "$OUT/app.log" 2>/dev/null || true
      [ -z "$DISPLAY_NAME" ] || xwd -root -silent -display "$DISPLAY_NAME" 2>/dev/null | convert xwd:- "$OUT/window.png" 2>/dev/null || true
    fi
  fi
  [ ! -x "$D/bin/dactyl-core" ] || run timeout 20 dactyl-core server stop >/dev/null 2>&1 || true
  local pids
  pids="$(mine)"
  # shellcheck disable=SC2086
  [ -z "$pids" ] || kill $pids 2>/dev/null || true
  for _ in $(seq 50); do [ -z "$(mine)" ] && break; sleep 0.1; done
  pids="$(mine)"
  # shellcheck disable=SC2086
  [ -z "$pids" ] || kill -9 $pids 2>/dev/null || true
  [ -z "$XVFB" ] || kill "$XVFB" 2>/dev/null || true
  rm -rf "$D"
  exit "$status"
}
trap finish EXIT

step() { printf '== %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

# nothing from this shell reaches the window: no HOME, DC_* or XDG_* of a real user
run() {
  env -i HOME="$H" PATH="$D/stub:$D/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$D/run" TMPDIR="$D/tmp" DC_SESSION=window-test \
    LANG=C.UTF-8 SHELL=/bin/sh TERM=xterm-256color DISPLAY="$DISPLAY_NAME" VK_DRIVER_FILES="$VK" \
    HERDR_APP_HOME="$A" DACTYL_APP_HOME="$A" HERDR_APP_NO_UPDATE=1 "$@"
}
app() { run timeout 30 herdr-app "$@"; }
# status <python expression over s, the window's status>
status() { app status 2>/dev/null | python3 -I -c 'import json, sys; s = json.load(sys.stdin); print(eval(sys.argv[1]))' "$1"; }
# a view that throws while rendering is drawn as an error panel and status does not list it,
# so this looks for the panel's solid bar, in the light theme's blocked color
broken_view() {
  local found
  found="$(xwd -root -silent -display "$DISPLAY_NAME" | convert xwd:- -fill black +opaque '#C2410C' -fill white -opaque '#C2410C' \
    -morphology Erode rectangle:60x2 -format '%[fx:maxima>0]' info:)" || fail "cannot capture the hidden display"
  [ "$found" = 1 ]
}
no_errors() {
  local errors
  errors="$(status 's["errors"]')" || fail "$1: the window does not answer"
  [ "$errors" = "[]" ] || fail "$1: $errors"
  ! broken_view || fail "$1: a view could not be rendered"
  # a timer or other script task that throws is only logged
  ! grep -E 'ERROR.*herdr_(shell|app)' "$A/app.log" >"$D/logged" || fail "$1: $(cat "$D/logged")"
}
until_status() {
  for _ in $(seq 60); do
    [ "$(status "$1")" = True ] && return 0
    sleep 0.25
  done
  return 1
}

mkdir -p "$D/bin" "$D/stub" "$D/run" "$D/tmp" "$H" "$A/dactyl"
chmod 700 "$D/run"
cp "$DACTYL_HERDR_APP" "$D/bin/herdr-app"
cp "$DACTYL_CORE" "$D/bin/dactyl-core"
ln -s dactyl-core "$D/bin/dcore"
printf '#!/bin/sh\nexit 0\n' >"$D/stub/systemctl"
chmod +x "$D/stub/systemctl"
echo '{"telemetry": false, "appearance": "light"}' >"$A/settings.json"
echo '{"frame.welcomed": "done"}' >"$A/shared.json"
echo '{"share": false, "chosen": true}' >"$A/dactyl/telemetry.json"

Xvfb -displayfd 3 -screen 0 1400x900x24 -nolisten tcp >/dev/null 2>&1 3>"$D/display" &
XVFB=$!
for _ in $(seq 100); do [ -s "$D/display" ] && break; sleep 0.1; done
[ -s "$D/display" ] || fail "Xvfb did not start"
DISPLAY_NAME=":$(cat "$D/display")"

step "install and open the window"
run timeout 60 bash "$REPO/clients/linux/setup/install.sh" --home "$A" --no-switch >"$D/install.log" 2>&1 || { cat "$D/install.log"; fail "install"; }
run timeout 90 bash "$REPO/clients/linux/setup/run-dactyl.sh" >"$D/start.log" 2>&1 || { cat "$D/start.log"; fail "the window did not start"; }
until_status 's["layout"].startswith("dactyl")' || fail "the window is not on a dactyl layout"
app do space.new >/dev/null
until_status 's["focused_pane"] is not None' || fail "no terminal pane after space.new"
sleep 2
no_errors "after opening a space"

step "check each mod"
for mod in "$REPO"/clients/linux/mods/*/; do
  name="$(basename "$mod")"
  app check "$A/mods/$name" >"$D/check.log" 2>&1 || { cat "$D/check.log"; fail "herdr-app check $name"; }
  echo "ok   $name"
done
no_errors "after the mod checks"

step "open each overlay"
for mod in "$REPO"/clients/linux/mods/*/; do
  name="$(basename "$mod")"
  python3 -I -c 'import json, sys; sys.exit("overlay" not in json.load(open(sys.argv[1])))' "$mod/mod.json" || continue
  app do mod.open --name "$name" >/dev/null || fail "$name: mod.open was refused"
  # the confirm and block options dialogs close themselves when nothing asked for them, so only their errors are checked
  # dactyl-shortcuts hands over to the settings screen and closes, dactyl-raise closes once the window is forward
  [ "$name" = dactyl-confirm ] || [ "$name" = dactyl-block-form ] || [ "$name" = dactyl-shortcuts ] || [ "$name" = dactyl-raise ] || until_status "'$name' in s['overlays']" || { no_errors "$name"; fail "$name did not open"; }
  sleep 1
  no_errors "$name"
  [ "$name" != dactyl-shortcuts ] || until_status "'dactyl-settings' in s['overlays']" || fail "$name did not open settings"
  if [ "$(status "s['overlays'] != []")" = True ]; then
    app do overlay.close >/dev/null
    until_status "s['overlays'] == []" || fail "$name did not close"
  fi
  echo "ok   $name"
done
echo "passed"
