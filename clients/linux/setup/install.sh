#!/usr/bin/env bash
# Dactyl setup for the herdr-app distribution (Linux).
#
# SAFE BY DEFAULT: installs into a separate Dactyl app home
# (~/.herdr-app-dactyl) and never touches ~/.config/herdr-app unless
# --apply is passed. Running herdr-app with HERDR_APP_HOME=<home> gives a
# separate window that can run alongside the real Herdr window.
#
# Usage:
#   install.sh                 install into ~/.herdr-app-dactyl (safe demo home)
#   install.sh --apply         install into the real herdr-app home (~/.config/herdr-app)
#   install.sh --home PATH     install into PATH
#   install.sh --no-switch     do not switch the running layout
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPLY=0
NO_SWITCH=0
HOME_OVERRIDE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --no-switch) NO_SWITCH=1 ;;
    --home) shift; HOME_OVERRIDE="${1:-}" ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [ -n "$HOME_OVERRIDE" ]; then
  APP_HOME="$HOME_OVERRIDE"
elif [ "$APPLY" -eq 1 ]; then
  APP_HOME="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
  echo "!! --apply: installing into the REAL herdr-app home: $APP_HOME"
else
  APP_HOME="${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}"
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found in PATH." >&2
  exit 1
fi
if ! command -v herdr-app >/dev/null 2>&1; then
  echo "herdr-app not found in PATH. Install Herdr first (herdr.dev/core)." >&2
  exit 1
fi

mkdir -p "$APP_HOME"/{layouts,mods,themes}
echo "Installing Dactyl theme/layout/mods into $APP_HOME"
cp "$HERE"/theme/*.json "$APP_HOME/themes/"
python3 -I "$HERE/setup/merge.py" --layouts "$HERE/layout" "$APP_HOME/layouts"
for dir in "$HERE"/mods/*/; do
  mod="$(basename "$dir")"
  mkdir -p "$APP_HOME/mods/$mod"
  cp -R "$dir." "$APP_HOME/mods/$mod/"
  cp "$HERE"/shared/*.js "$APP_HOME/mods/$mod/"
done
install -m 755 "$HERE/../../compat/herdr-app/hc" "$APP_HOME/mods/dactyl-core-switch/hc"
python3 "$HERE/setup/rebrand.py" "$APP_HOME"
rm -rf "$APP_HOME/dactyl/icons"
mkdir -p "$APP_HOME/dactyl"
cp -R "$HERE/icons" "$APP_HOME/dactyl/icons"
python3 -I "$HERE/setup/small-icons.py" "$APP_HOME/dactyl/icons"
cp "$HERE/assets/dactyl.png" "$APP_HOME/dactyl/icons/app.png"
cp "$HERE/assets/sleep.svg" "$APP_HOME/dactyl/icons/sleep.svg"
cp "$HERE/setup/agents.py" "$APP_HOME/dactyl/agents.py"
mkdir -p "$APP_HOME/dactyl/lua"
cp "$HERE"/../../compat/rex-lua/{dactyl-lua,dactyl-block,luahost.py,luablock.py,rex.lua,ext.lua,sandbox.lua,rexlayout.py,sandbox.py,plugins.py,blockapi.py,rexplugin.py,coreconn.py} "$APP_HOME/dactyl/lua/"
chmod +x "$APP_HOME"/dactyl/lua/{dactyl-lua,dactyl-block}
mkdir -p "$APP_HOME/dactyl/rex"
cp "$HERE"/../../compat/rex-bridge/{dactyl-rex,rexlink.py,rexpane.py} "$APP_HOME/dactyl/rex/"
chmod +x "$APP_HOME/dactyl/rex/dactyl-rex"
[ -e "$APP_HOME/dactyl/sequences.json" ] || cp "$HERE/assets/sequences.json" "$APP_HOME/dactyl/sequences.json"
OWN=--own-home
[ "$APPLY" -eq 0 ] || OWN=
python3 -I "$HERE/setup/merge.py" "$HERE" "$APP_HOME" $OWN

# Only the real home touches herdr-core config (restore_screen = true, D10).
if [ "$APPLY" -eq 1 ] && command -v hc >/dev/null 2>&1; then
  CORE_CFG="${HERDR_CORE_CONFIG:-$HOME/.config/herdr-core/config.toml}"
  mkdir -p "$(dirname "$CORE_CFG")"
  touch "$CORE_CFG"
  if ! grep -q '^restore_screen' "$CORE_CFG" 2>/dev/null; then
    printf '\n# dactyl default (D10)\nrestore_screen = true\n' >> "$CORE_CFG"
    echo "Wrote restore_screen = true to $CORE_CFG"
  fi
  hc server reload-config >/dev/null 2>&1 || true
fi

if [ "$NO_SWITCH" -eq 0 ] && HERDR_APP_HOME="$APP_HOME" herdr-app status >/dev/null 2>&1; then
  HERDR_APP_HOME="$APP_HOME" herdr-app do layout.switch --name dactyl >/dev/null 2>&1 \
    && echo "Switched Dactyl window to dactyl layout" \
    || echo "Could not switch layout (run: HERDR_APP_HOME=$APP_HOME herdr-app do layout.switch --name dactyl)"
fi

python3 "$(dirname "$0")/resume.py"

# rex-compatible command line: `dactyl` always, `rex` only when no other rex is on PATH
REX_CLI="$(cd "$HERE/../../compat/rex-cli" 2>/dev/null && pwd)/dactyl"
# older installs linked to rex
is_ours() { [ "$1" -ef "$REX_CLI" ] || [ "$1" -ef "${REX_CLI%/*}/rex" ]; }
if [ -x "$REX_CLI" ] && [ -z "${DACTYL_NO_LINKS:-}" ]; then
  mkdir -p "$HOME/.local/bin"
  for name in dactyl rex; do
    link="$HOME/.local/bin/$name"
    found="$(command -v "$name" 2>/dev/null || true)"
    if [ -e "$link" ] && ! is_ours "$link"; then
      echo "Left $link alone (it is not Dactyl's)"
    elif [ "$name" = rex ] && [ -n "$found" ] && ! is_ours "$found"; then
      echo "Left rex alone ($found is already installed); use the dactyl command instead"
    else
      ln -sfn "$REX_CLI" "$link"
      echo "Linked $link -> $REX_CLI"
    fi
  done
fi

echo "Dactyl setup complete. Home: $APP_HOME"
echo "Launch a separate window: clients/linux/setup/run-dactyl.sh"
