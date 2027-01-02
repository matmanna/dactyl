#!/bin/sh
# notify-mac.sh [--wait] <key> <terminal> <title> <body>
# shows a notification as Dactyl, whose click goes to the terminal. key and terminal may be empty
# notify-mac.sh --drop <key> <before>: takes back the notice of a key, unless it was posted after that time
# detached, because a mod's pending exec never settles once its view has closed. --wait: ends when it was shown, with 3 when
# the person turned Dactyl's notifications off and another code when it failed
home=${0%/mods/dactyl-toast/notify-mac.sh}
notifier=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl/notifier/Dactyl.app/Contents/MacOS/Dactyl
if [ "$1" = --drop ]; then
  [ -x "$notifier" ] || exit 0
  exec "$notifier" remove "$2" "$3"
fi
if [ "$1" != --wait ]; then
  nohup sh "$0" --wait "$@" </dev/null >/dev/null 2>&1 &
  exit
fi
if [ -x "$notifier" ]; then
  code=0
  "$notifier" post "$2" "$4" "$5" "$home" "$3" || code=$?
  case $code in 0 | 3) exit "$code" ;; esac
fi
exec osascript -e "on run argv" -e "display notification (item 2 of argv) with title (item 1 of argv)" -e "end run" -- "$4" "$5"
