#!/bin/sh
# notify.sh <key> <command> <json args> <notify-send args>...
# shows a desktop notification and runs the command if the person clicks it
# detached, because a mod's pending exec never settles once its view has closed
home=${0%/mods/dactyl-toast/notify.sh}
if [ "$1" != --wait ]; then
  command -v notify-send >/dev/null || exit 127
  app=$(readlink "/proc/$PPID/exe" 2>/dev/null)
  if [ -x "$app" ] && [ "${app##*/}" = herdr-app ]; then window=$PPID; else app=herdr-app window=; fi
  DACTYL_WINDOW_PID=$window setsid -f sh "$0" --wait "$app" "$@" </dev/null >/dev/null 2>&1
  exit
fi
app=$2 f=$home/dactyl/notify/$3 name=$4 args=$5
shift 5

# libnotify before 0.8 has no actions
notify-send --help 2>/dev/null | grep -q -- --action || exec notify-send "$@"

# one waiting notify-send for each key: a newer notification takes the older one's place
mkdir -p "${f%/*}"
id=
if read -r old out 2>/dev/null <"$f" && grep -qa notify-send "/proc/$old/cmdline" 2>/dev/null; then
  id=$(head -n 1 "$out")
  kill "$old"
fi
# line buffered so the id is readable while it waits; four hours is as long as a click is waited for
stdbuf -oL timeout 14400 notify-send --print-id --action=default=Open ${id:+"--replace-id=$id"} "$@" >"$f.$$" &
echo "$! $f.$$" >"$f"
wait $!
clicked=$(sed -n 2p "$f.$$")
rm -f "$f.$$"
[ "$clicked" = default ] || exit 0
export HERDR_APP_HOME="$home"
# the window first, so opening the overlay does not take the keyboard from the pane
"$app" do mod.open --name dactyl-raise
# wayland compositors can refuse the window's own request, these three take one from outside
pid=$DACTYL_WINDOW_PID
if [ -n "$pid" ]; then
  if [ -n "$SWAYSOCK" ]; then
    swaymsg "[pid=$pid] focus"
  elif [ -n "$HYPRLAND_INSTANCE_SIGNATURE" ]; then
    hyprctl dispatch focuswindow "pid:$pid"
  elif [ -n "$NIRI_SOCKET" ]; then
    id=$(niri msg --json windows | python3 -I -c 'import json, sys; print(next((w["id"] for w in json.load(sys.stdin) if w["pid"] == int(sys.argv[1])), ""))' "$pid")
    [ -z "$id" ] || niri msg action focus-window --id "$id"
  fi >/dev/null 2>&1
fi
"$app" do "$name" "$args"
