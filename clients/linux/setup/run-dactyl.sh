#!/usr/bin/env bash
# Run Dactyl as a separate, isolated herdr-app window.
# Uses its own app home (~/.herdr-app-dactyl by default) so it never touches
# the person's real ~/.config/herdr-app. A separate socket means both windows
# can run at the same time.
#
# Terminals run in dactyl-core by default, so they are separate from Herdr's.
# DACTYL_CORE_KIND=herdr starts the window on herdr-core instead, sharing its
# terminals with the Herdr window. Each core has its own spaces, so the sidebar
# groups are kept per core in <home>/dactyl/groups.<kind>-core.json.
#
# run-dactyl.sh [FOLDER | --new-session | --settings]
# opens the window, or brings the open one forward. FOLDER opens as a session.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEMO_HOME="${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}"
CORE_KIND="${DACTYL_CORE_KIND:-dactyl}"
SHIM_DIR="$(cd "$HERE/../../compat/herdr-app" && pwd)"

action="" folder=""
case "${1:-}" in
  '') ;;
  --new-session|--settings) action="${1#--}" ;;
  -*) echo "usage: run-dactyl.sh [FOLDER | --new-session | --settings]" >&2; exit 2 ;;
  *)
    # the slash keeps a newline at the end of the name
    folder="$(CDPATH= cd -- "$1" 2>/dev/null && printf '%s/' "$PWD")" || { echo "not a folder: $1" >&2; exit 1; }
    folder="${folder%/}"
    action=folder ;;
esac

case "$CORE_KIND" in
  dactyl|herdr) ;;
  *) echo "DACTYL_CORE_KIND must be dactyl or herdr, got: $CORE_KIND" >&2; exit 1 ;;
esac

if ! command -v herdr-app >/dev/null 2>&1; then
  echo "herdr-app not found in PATH. Install Herdr first." >&2
  exit 1
fi

# groups.json maps space ids to groups, and space ids belong to one core
use_groups_for_core() {
  local dir="$DEMO_HOME/dactyl" last
  last="$(cat "$dir/core" 2>/dev/null || echo herdr)"
  if [ "$last" != "$CORE_KIND" ]; then
    [ -f "$dir/groups.json" ] && cp "$dir/groups.json" "$dir/groups.$last-core.json"
    [ -f "$dir/groups.$CORE_KIND-core.json" ] && cp "$dir/groups.$CORE_KIND-core.json" "$dir/groups.json"
  fi
  echo "$CORE_KIND" >"$dir/core"
}

# macos has no setsid command
DETACH=(setsid)
command -v setsid >/dev/null 2>&1 || DETACH=(python3 -I -c 'import os, sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])')

start_window() {
  if [ "$CORE_KIND" = herdr ]; then
    HERDR_APP_HOME="$DEMO_HOME" HERDR_APP_ID=Dactyl "${DETACH[@]}" herdr-app >"$DEMO_HOME/app.log" 2>&1 9>&- &
    return
  fi
  local core="${DACTYL_CORE:-$(command -v dactyl-core || true)}"
  if [ -z "$core" ]; then
    echo "dactyl-core not found in PATH. Install it, set DACTYL_CORE, or use DACTYL_CORE_KIND=herdr." >&2
    exit 1
  fi
  # a window started from a herdr-core terminal must not hand that terminal's marks to dactyl-core
  env -u HC_SCOPE -u HC_RUNTIME -u HC_TERMINAL_ID -u HC_TERMINAL_SOCKET -u HC_SOCKET \
      -u DC_SCOPE -u DC_RUNTIME -u DC_TERMINAL_ID -u DC_TERMINAL_SOCKET -u REX_BLOCK \
      HERDR_APP_HOME="$DEMO_HOME" HERDR_CORE_DIRS="$SHIM_DIR" HERDR_APP_NO_UPDATE=1 HERDR_APP_ID=Dactyl DACTYL_CORE="$core" \
      "${DETACH[@]}" herdr-app >"$DEMO_HOME/app.log" 2>&1 9>&- &
}

ask() { HERDR_APP_HOME="$DEMO_HOME" herdr-app do "$@" >/dev/null; }

act() {
  case "$action" in
    folder) ask space.new --folder "$folder" ;;
    new-session) ask space.new ;;
    settings) ask mod.open --name dactyl-settings ;;
  esac
}

window_pid() {
  local p
  for p in $(pgrep -u "$(id -u)" -x herdr-app 2>/dev/null || true); do
    if tr '\0' '\n' 2>/dev/null <"/proc/$p/environ" | grep -xF "HERDR_APP_HOME=$DEMO_HOME" >/dev/null; then echo "$p"; return; fi
  done
}

python3 -I "$HERE/setup/assets.py" "$DEMO_HOME" --own-home --if-changed
if [ ! -e "$DEMO_HOME/dactyl/groups.json" ] && [ -e "$HOME/.config/herdr-space-folders.json" ]; then
  python3 -I "$HERE/setup/import-herdr-folders.py" "$DEMO_HOME"
fi

# of two starts at once, the second waits and finds the first one's window. macos has no flock command
exec 9>"$DEMO_HOME/dactyl/start.lock"
python3 -I -c 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX)' || true

# Already running? Bring it forward instead of starting a second instance.
if state="$(HERDR_APP_HOME="$DEMO_HOME" herdr-app status 2>/dev/null)"; then
  echo "Dactyl window is already running (home: $DEMO_HOME, core: $(cat "$DEMO_HOME/dactyl/core" 2>/dev/null || echo herdr))"
  exec 9>&-
  HERDR_APP_HOME="$DEMO_HOME" sh "$HERE/mods/dactyl-raise/raise.sh" herdr-app "$(window_pid)" >/dev/null 2>&1 || true
  act
  sed -n 1,12p <<<"$state"
  exit 0
fi

# the window reads its layout from here at start. one switched to later shows the old one first
start_in_dactyl() {
  local file="$DEMO_HOME/shared.json"
  [ -s "$file" ] && [ -w "$file" ] && ! grep -q '"layout": *"dactyl' "$file" || return 0
  python3 -I - "$file" <<'EOF' || true
import json, os, shutil, sys
path = os.path.realpath(sys.argv[1])
try:
    with open(path) as f:
        data = json.load(f)
    data["layout"] = "dactyl"
except (ValueError, TypeError):
    sys.exit()
# two starts at once must not write the same file
new = f"{path}.{os.getpid()}"
with open(new, "w") as f:
    json.dump(data, f)
shutil.copymode(path, new)
os.replace(new, path)
EOF
}

use_groups_for_core
start_in_dactyl
echo "Starting Dactyl window from $DEMO_HOME on $CORE_KIND-core"
start_window
# a slow machine takes longer to answer than a fast one
SECONDS=0
until state="$(HERDR_APP_HOME="$DEMO_HOME" herdr-app status 2>/dev/null)"; do
  if ! kill -0 $! 2>/dev/null || [ "$SECONDS" -ge 120 ]; then
    echo "the Dactyl window did not start. its log, $DEMO_HOME/app.log:" >&2
    tail -n 20 "$DEMO_HOME/app.log" >&2
    exit 1
  fi
  sleep 0.05
done
# keep a dactyl layout the person chose (glass or plain); only switch from another one
if ! grep -q '"layout": *"dactyl' <<<"$state"; then
  HERDR_APP_HOME="$DEMO_HOME" herdr-app do layout.switch --name dactyl >/dev/null 2>&1 || true
  state="$(HERDR_APP_HOME="$DEMO_HOME" herdr-app status)"
fi
exec 9>&-
act
sed -n 1,12p <<<"$state"
