#!/bin/sh
# Removes what the Dactyl installer put on this machine.
#
#   sh ~/.local/share/dactyl/uninstall.sh          the window app, Dactyl's files, the launcher
#   sh ~/.local/share/dactyl/uninstall.sh --all    also dactyl-core and the window's settings
#
# --all stops the dactyl-core server, which ends every terminal running in it, and asks first
# (--yes answers for you). Run it with DC_SESSION and XDG_RUNTIME_DIR set to scratch folders
# when testing: without them it reaches the real server.
set -eu

all=0
yes=0
for arg do
  case $arg in
    --all) all=1 ;;
    --yes) yes=1 ;;
    *) printf '%s\n' "usage: uninstall.sh [--all [--yes]]" >&2; exit 2 ;;
  esac
done

if [ "$all" -eq 1 ] && [ "$yes" -eq 0 ]; then
  printf '%s' "--all stops the dactyl-core server and ends every terminal in it. continue? [y/N] "
  read -r reply </dev/tty 2>/dev/null || reply=n
  case $reply in y | Y | yes) ;; *) echo "nothing removed"; exit 1 ;; esac
fi

share=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
bin=$HOME/.local/bin
home=${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}
say() { printf '%s\n' "$*"; }
system=${DACTYL_SYSTEM_SHARE:-/usr/share/dactyl}
if [ -f "$system/package" ] && [ ! -d "$share/client" ]; then
  say "dactyl: pacman owns this install: remove it with sudo pacman -R dactyl-bin. nothing removed" >&2
  exit 1
fi
gone() { if [ -e "$1" ] || [ -L "$1" ]; then rm -rf "$1"; say "removed $1"; fi; }

if [ -x "$share/app/herdr-app" ] && HERDR_APP_HOME="$home" "$share/app/herdr-app" status >/dev/null 2>&1; then
  say "dactyl: the Dactyl window is open. close it, then run this again" >&2
  exit 1
fi

# processes keeping Rex servers in the window; nothing on those servers ends
if [ -d "${XDG_STATE_HOME:-$HOME/.local/state}/dactyl/rex" ] && [ -f "$home/dactyl/rex/dactyl-rex" ]; then
  python3 -B "$home/dactyl/rex/dactyl-rex" stop-all >/dev/null 2>&1 || true
fi

# the dactyl and rex commands are links into Dactyl's files: remove only those
for name in dactyl rex; do
  link=$bin/$name
  if [ -L "$link" ]; then
    case "$(readlink "$link")" in "$share"/*) gone "$link" ;; esac
  fi
done
gone "$bin/dactyl-app"
if [ -f "$apps/dactyl.desktop" ] && grep -q "^Exec=$bin/dactyl-app" "$apps/dactyl.desktop"; then gone "$apps/dactyl.desktop"; fi

if [ "$all" -eq 1 ]; then
  if [ -x "$bin/dactyl-core" ]; then
    "$bin/dactyl-core" server stop >/dev/null 2>&1 || true
    gone "$bin/dactyl-core"
  fi
  if [ -L "$bin/dcore" ] && [ "$(readlink "$bin/dcore")" = dactyl-core ]; then gone "$bin/dcore"; fi
  gone "$home"
fi
gone "$share"

if [ "$all" -eq 1 ]; then
  say "left in place: dactyl-core's own settings and state, if any (~/.config/dactyl-core)"
else
  say "left in place: dactyl-core and its terminals, and the window's settings in $home. --all removes those too"
fi
