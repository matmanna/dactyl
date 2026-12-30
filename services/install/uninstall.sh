#!/bin/sh
# Removes what the Dactyl installer put on this machine.
#
#   sh ~/.local/share/dactyl/uninstall.sh          the window app, Dactyl's files, the launcher,
#                                                  the resume service and the agent hooks
#   sh ~/.local/share/dactyl/uninstall.sh --all    also dactyl-core and the window's settings
#
# --all stops the dactyl-core server, which ends every terminal running in it, and asks first
# (--yes answers for you). Run it with DC_SESSION and XDG_RUNTIME_DIR set to scratch folders
# when testing: without them it reaches the real server.

say() { printf '%s\n' "$*"; }
gone() { if [ -e "$1" ] || [ -L "$1" ]; then rm -rf "$1"; say "removed $1"; fi; }

# called on the last line, so a download that was cut off runs nothing
main() {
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
system=${DACTYL_SYSTEM_SHARE:-/usr/share/dactyl}
if [ -f "$system/package" ] && [ ! -d "$share/client" ]; then
  owner=
  read -r owner _ <"$system/package" || true
  case $owner in
    apt) remove="apt remove dactyl dactyl-window" ;;
    dnf) remove="dnf remove dactyl dactyl-window" ;;
    *) owner=pacman remove="pacman -R dactyl-bin" ;;
  esac
  say "dactyl: $owner owns this install: remove it with sudo $remove. nothing removed" >&2
  exit 1
fi

if [ -x "$share/app/herdr-app" ] && HERDR_APP_HOME="$home" "$share/app/herdr-app" status >/dev/null 2>&1; then
  say "dactyl: the Dactyl window is open. close it, then run this again" >&2
  exit 1
fi

# processes keeping Rex servers in the window; nothing on those servers ends
if [ -d "${XDG_STATE_HOME:-$HOME/.local/state}/dactyl/rex" ] && [ -f "$home/dactyl/rex/dactyl-rex" ]; then
  python3 -B "$home/dactyl/rex/dactyl-rex" stop-all >/dev/null 2>&1 || true
fi

# rex's apps: turns the setting off and stops the bridge it started
if [ -f "${XDG_STATE_HOME:-$HOME/.local/state}/dactyl/rex-apps.json" ] && [ -f "$share/client/compat/rex-cli/rex" ]; then
  python3 -B "$share/client/compat/rex-cli/rex" rex-apps off >/dev/null 2>&1 || true
fi

# the dactyl and rex commands are links into Dactyl's files: remove only those
for name in dactyl rex; do
  link=$bin/$name
  if [ -L "$link" ]; then
    case "$(readlink "$link")" in "$share"/*) gone "$link" ;; esac
  fi
done
gone "$bin/dactyl-app"
# forget <identifier>: what macos keeps about an app
forget() {
  if command -v tccutil >/dev/null 2>&1; then tccutil reset All "$1" >/dev/null 2>&1 || true; fi
  if command -v defaults >/dev/null 2>&1; then defaults delete "$1" >/dev/null 2>&1 || true; fi
  gone "$HOME/Library/Preferences/$1.plist"
  gone "$HOME/Library/Saved Application State/$1.savedState"
  gone "$HOME/Library/Caches/$1"
  gone "$HOME/Library/HTTPStorages/$1"
}
if [ -d "$share/notifier" ]; then
  # it waits for as long as macos asks whether Dactyl may notify
  if command -v pkill >/dev/null 2>&1; then pkill -U "$(id -u)" -f "$share/notifier/Dactyl.app/Contents/MacOS/Dactyl ask" || true; fi
  forget dev.dactyl.notifier
fi
# only the app the installer made: another one may use the identifier
app=$HOME/Applications/Dactyl.app
if [ -f "$app/Contents/Resources/CHANGED" ] && grep -q '<string>dev\.dactyl\.app</string>' "$app/Contents/Info.plist" 2>/dev/null &&
  grep -q '<key>DactylBuild</key>' "$app/Contents/Info.plist"; then
  forget dev.dactyl.app
  gone "$app"
  rmdir "$HOME/Applications" 2>/dev/null || true
fi
if [ -f "$apps/dactyl.desktop" ] && grep -q "^Exec=$bin/dactyl-app" "$apps/dactyl.desktop"; then gone "$apps/dactyl.desktop"; fi

# the resume reporter and the agent hooks, as clients/linux/setup/agents.py adds them
unit=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/dactyl-agent-resume.service
run="ExecStart=/usr/bin/env python3 $share/dactyl-agent-resume.py"
if [ -f "$unit" ] && grep -qxF "$run" "$unit"; then
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now dactyl-agent-resume.service >/dev/null 2>&1 || say "could not stop dactyl-agent-resume.service"
  fi
  written=$(printf '%s\n' "[Unit]" "Description=Dactyl: report resume commands for coding agents" "" \
    "[Service]" "$run" "Restart=on-failure" "RestartSec=10" "" "[Install]" "WantedBy=default.target")
  if [ "$(cat "$unit")" = "$written" ]; then
    wanted=${unit%/*}/default.target.wants/dactyl-agent-resume.service
    if [ -L "$wanted" ]; then gone "$wanted"; fi
    gone "$unit"
    if command -v systemctl >/dev/null 2>&1; then systemctl --user daemon-reload >/dev/null 2>&1 || true; fi
  else
    say "stopped dactyl-agent-resume.service and left $unit: it was changed after the install"
  fi
fi

# the same reporter on macos, where launchd runs it
agent=$HOME/Library/LaunchAgents/dev.dactyl.agent-resume.plist
in_plist=$(printf '%s\n' "$share" | sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g')
if [ -f "$agent" ] && grep -qF "<string>$in_plist/dactyl-agent-resume.py</string>" "$agent"; then
  if command -v launchctl >/dev/null 2>&1; then
    launchctl bootout "gui/$(id -u)/dev.dactyl.agent-resume" >/dev/null 2>&1 || true
  fi
  if cmp -s "$agent" "$share/dev.dactyl.agent-resume.plist"; then
    gone "$agent"
  else
    # launchd loads what is in that folder at the next login
    if command -v launchctl >/dev/null 2>&1; then
      launchctl disable "gui/$(id -u)/dev.dactyl.agent-resume" >/dev/null 2>&1 || true
    fi
    say "stopped dev.dactyl.agent-resume, switched it off and left $agent: it was changed after the install"
  fi
fi

if command -v python3 >/dev/null 2>&1; then
  python3 -I - "$share" <<'EOF' || say "could not edit the agent settings: remove the hooks that run scripts in $share by hand"
import json, os, re, sys, tempfile
from pathlib import Path

share, home = sys.argv[1], Path.home()
agents = (
    (home / ".claude" / "settings.json", "claude-resume-hook.sh",
     (("SessionStart", "start"), ("SessionEnd", "end"))),
    (home / ".bob" / "settings" / "settings.json", "dactyl-bob-hook.sh",
     (("SessionStart", "start"), ("UserPromptSubmit", "prompt"), ("PreToolUse", "pre"),
      ("PostToolUse", "post"), ("Stop", "stop"), ("SessionEnd", "end"))),
)


def strip(data, script, events):
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for event, arg in events:
        ours = {"type": "command", "command": f"{share}/{script} {arg}"}
        entries = hooks.get(event)
        if not isinstance(entries, list):
            continue
        kept, before = [], removed
        for entry in entries:
            # an entry or hook with anything added to it was changed by hand, and stays
            if isinstance(entry, dict) and set(entry) == {"hooks"} and isinstance(entry["hooks"], list) and ours in entry["hooks"]:
                rest = [h for h in entry["hooks"] if h != ours]
                removed += len(entry["hooks"]) - len(rest)
                if rest:
                    kept.append({"hooks": rest})
            else:
                kept.append(entry)
        if removed > before:
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
    if removed and not hooks:
        del data["hooks"]
    return removed


def write(path, text):
    real = Path(os.path.realpath(path))
    fd, new = tempfile.mkstemp(dir=real.parent, prefix=".dactyl-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(new, real.stat().st_mode & 0o7777)
        os.replace(new, real)
    finally:
        if os.path.exists(new):
            os.unlink(new)


for path, script, events in agents:
    if not path.is_file():
        continue
    try:
        text = path.read_bytes().decode("utf-8")
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        print(f"left {path} alone: it cannot be read as json. remove any hook that runs {share}/{script} by hand")
        continue
    # resume.py copies the file here before adding its hooks
    backup = path.with_suffix(".json.bak-dactyl")
    try:
        before = backup.read_bytes().decode("utf-8")
        was = json.loads(before)
    except (OSError, ValueError):
        before = None
    removed = strip(data, script, events)
    same = before is not None and json.dumps(was, sort_keys=True) == json.dumps(data, sort_keys=True)
    if removed:
        if same:
            out = before
        else:
            indent = re.search(r'\n([ \t]+)"', text)
            out = json.dumps(data, indent=indent[1] if indent else 2, ensure_ascii=False)
            out += "\n" if text.endswith("\n") else ""
        write(path, out)
        print(f"removed Dactyl's hooks from {path}")
    if f"{share}/{script}" in json.dumps(data, ensure_ascii=False):
        print(f"left a changed hook in {path}: it runs {share}/{script}, which is being removed")
    if same:
        backup.unlink()
        print(f"removed {backup}")
    elif before is not None:
        print(f"left {backup}: a copy from before the install that differs from your settings now")
EOF
else
  say "python3 not found: remove the hooks that run scripts in $share from your agent settings by hand"
fi


if [ "$all" -eq 1 ]; then
  if [ -x "$bin/dactyl-core" ]; then
    "$bin/dactyl-core" server stop >/dev/null 2>&1 || true
    gone "$bin/dactyl-core"
  fi
  # on macos both are links into an app bundle that dactyl-core's installer keeps
  cores=$HOME/.local/share/dactyl-core
  if [ -L "$bin/dcore" ]; then
    case "$(readlink "$bin/dcore")" in dactyl-core | */dactyl-core/current/Contents/MacOS/dactyl-core) gone "$bin/dcore" ;; esac
  fi
  if [ -d "$cores/active/Dactyl Core.app" ]; then gone "$cores"; fi
  gone "$home"
fi
gone "$share"
# the dactyl command's compiled code
cache=${XDG_CACHE_HOME:-$HOME/.cache}/dactyl
gone "$cache/cli"
rmdir "$cache" 2>/dev/null || true

if [ "$all" -eq 1 ]; then
  say "left in place: dactyl-core's own settings and state, if any (~/.config/dactyl-core)"
else
  say "left in place: dactyl-core and its terminals, and the window's settings in $home. --all removes those too"
fi
}

main "$@"
