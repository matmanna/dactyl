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
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEMO_HOME="${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}"
CORE_KIND="${DACTYL_CORE_KIND:-dactyl}"
SHIM_DIR="$(cd "$HERE/../../compat/herdr-app" && pwd)"

case "$CORE_KIND" in
  dactyl|herdr) ;;
  *) echo "DACTYL_CORE_KIND must be dactyl or herdr, got: $CORE_KIND" >&2; exit 1 ;;
esac

if ! command -v herdr-app >/dev/null 2>&1; then
  echo "herdr-app not found in PATH. Install Herdr first." >&2
  exit 1
fi

install_assets() {
  mkdir -p "$DEMO_HOME"/{layouts,mods,themes}
  cp "$HERE"/theme/*.json "$DEMO_HOME/themes/"
  python3 -I "$HERE/setup/merge.py" --layouts "$HERE/layout" "$DEMO_HOME/layouts"
  for dir in "$HERE"/mods/*/; do
    mod="$(basename "$dir")"
    mkdir -p "$DEMO_HOME/mods/$mod"
    cp -R "$dir." "$DEMO_HOME/mods/$mod/"
    cp "$HERE"/shared/*.js "$DEMO_HOME/mods/$mod/"
  done
  install -m 755 "$HERE/../../compat/herdr-app/hc" "$DEMO_HOME/mods/dactyl-core-switch/hc"
  rm -rf "$DEMO_HOME/dactyl/icons"
  mkdir -p "$DEMO_HOME/dactyl"
  cp -R "$HERE/icons" "$DEMO_HOME/dactyl/icons"
  python3 -I "$HERE/setup/small-icons.py" "$DEMO_HOME/dactyl/icons"
  cp "$HERE/assets/dactyl.png" "$DEMO_HOME/dactyl/icons/app.png"
  cp "$HERE/assets/sleep.svg" "$DEMO_HOME/dactyl/icons/sleep.svg"
  cp "$HERE/setup/agents.py" "$DEMO_HOME/dactyl/agents.py"
  mkdir -p "$DEMO_HOME"/dactyl/{lua,rex}
  cp "$HERE"/../../compat/rex-lua/{dactyl-lua,dactyl-block,luahost.py,luablock.py,rex.lua,ext.lua,sandbox.lua,rexlayout.py,sandbox.py,plugins.py,blockapi.py,rexplugin.py,coreconn.py} "$DEMO_HOME/dactyl/lua/"
  chmod +x "$DEMO_HOME"/dactyl/lua/{dactyl-lua,dactyl-block}
  cp "$HERE"/../../compat/rex-bridge/{dactyl-rex,rexlink.py,rexpane.py} "$DEMO_HOME/dactyl/rex/"
  chmod +x "$DEMO_HOME/dactyl/rex/dactyl-rex"
  [ -e "$DEMO_HOME/dactyl/sequences.json" ] || cp "$HERE/assets/sequences.json" "$DEMO_HOME/dactyl/sequences.json"
  printf '%s\n' "$HERE/setup/update.py" >"$DEMO_HOME/dactyl/updater"
  python3 -I "$HERE/setup/merge.py" "$HERE" "$DEMO_HOME" --own-home
  python3 -I "$HERE/setup/import-herdr-folders.py" "$DEMO_HOME"
}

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
    HERDR_APP_HOME="$DEMO_HOME" "${DETACH[@]}" herdr-app >"$DEMO_HOME/app.log" 2>&1 &
    return
  fi
  local core="${DACTYL_CORE:-$(command -v dactyl-core || true)}"
  if [ -z "$core" ]; then
    echo "dactyl-core not found in PATH. Install it, set DACTYL_CORE, or use DACTYL_CORE_KIND=herdr." >&2
    exit 1
  fi
  # a window started from a herdr-core terminal must not hand that terminal's marks to dactyl-core
  env -u HC_SCOPE -u HC_RUNTIME -u HC_TERMINAL_ID -u HC_TERMINAL_SOCKET -u HC_SOCKET \
      -u DC_SCOPE -u DC_RUNTIME -u DC_TERMINAL_ID -u DC_TERMINAL_SOCKET \
      HERDR_APP_HOME="$DEMO_HOME" HERDR_CORE_DIRS="$SHIM_DIR" HERDR_APP_NO_UPDATE=1 DACTYL_CORE="$core" \
      "${DETACH[@]}" herdr-app >"$DEMO_HOME/app.log" 2>&1 &
}

install_assets

# Already running? Focus/print status instead of starting a second instance.
if HERDR_APP_HOME="$DEMO_HOME" herdr-app status >/dev/null 2>&1; then
  echo "Dactyl window is already running (home: $DEMO_HOME, core: $(cat "$DEMO_HOME/dactyl/core" 2>/dev/null || echo herdr))"
  HERDR_APP_HOME="$DEMO_HOME" herdr-app status | sed -n 1,12p
  exit 0
fi

use_groups_for_core
echo "Starting Dactyl window from $DEMO_HOME on $CORE_KIND-core"
start_window
# a slow machine takes longer to answer than a fast one
for _ in $(seq 240); do
  HERDR_APP_HOME="$DEMO_HOME" herdr-app status >/dev/null 2>&1 && break
  kill -0 $! 2>/dev/null || break
  sleep 0.25
done
if ! HERDR_APP_HOME="$DEMO_HOME" herdr-app status >/dev/null 2>&1; then
  echo "the Dactyl window did not start. its log, $DEMO_HOME/app.log:" >&2
  tail -n 20 "$DEMO_HOME/app.log" >&2
  exit 1
fi
# keep a dactyl layout the person chose (glass or plain); only switch from another one
python3 "$HERE/setup/rebrand.py" "$DEMO_HOME" >/dev/null 2>&1 || true
HERDR_APP_HOME="$DEMO_HOME" herdr-app status | grep '"layout": *"dactyl' >/dev/null \
  || HERDR_APP_HOME="$DEMO_HOME" herdr-app do layout.switch --name dactyl >/dev/null 2>&1 || true
HERDR_APP_HOME="$DEMO_HOME" herdr-app status | sed -n 1,12p
