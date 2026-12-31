#!/bin/sh
# raise.sh <herdr-app> <pid of its window>, with HERDR_APP_HOME set
"$1" do mod.open --name dactyl-raise
# wayland compositors can refuse the window's own request, these three take one from outside
[ -n "$2" ] || exit 0
if [ -n "$SWAYSOCK" ]; then
  swaymsg "[pid=$2] focus"
elif [ -n "$HYPRLAND_INSTANCE_SIGNATURE" ]; then
  hyprctl dispatch focuswindow "pid:$2"
elif [ -n "$NIRI_SOCKET" ]; then
  id=$(niri msg --json windows | python3 -I -c 'import json, sys; print(next((w["id"] for w in json.load(sys.stdin) if w["pid"] == int(sys.argv[1])), ""))' "$2")
  [ -z "$id" ] || niri msg action focus-window --id "$id"
fi >/dev/null 2>&1
exit 0
