#!/bin/sh
# notify.sh <key> <command> <json args> <notify-send args>...
# shows a desktop notification and runs the command if the person clicks it
# notify.sh --drop <key>: takes back the one still waiting for that key
# detached, because a mod's pending exec never settles once its view has closed
home=${0%/mods/dactyl-toast/notify.sh}
if [ "$1" = --drop ]; then
  f=$home/dactyl/notify/$2
  read -r old out 2>/dev/null <"$f" && grep -qa notify-send "/proc/$old/cmdline" 2>/dev/null || exit 0
  id=$(head -n 1 "$out")
  kill "$old"
  rm -f "$f"
  case $id in "" | *[!0-9]*) exit 0 ;; esac
  exec gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
    --method org.freedesktop.Notifications.CloseNotification "$id" >/dev/null 2>&1
fi
if [ "$1" != --wait ]; then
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
sh "$home/mods/dactyl-raise/raise.sh" "$app" "$DACTYL_WINDOW_PID"
"$app" do "$name" "$args"
