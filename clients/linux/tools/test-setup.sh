#!/usr/bin/env bash
# sets up app homes in a scratch folder with install.sh and with run-dactyl.sh, using a stand-in herdr-app
set -euo pipefail

SETUP="$(cd "$(dirname "${BASH_SOURCE[0]}")/../setup" && pwd)"
D="$(mktemp -d)"
trap 'rm -rf "$D"' EXIT
FAIL=0
check() { if [ "$2" = 0 ]; then echo "ok   $1"; else echo "FAIL $1"; FAIL=1; fi; }

mkdir -p "$D/stubs" "$D/run" "$D/h/.claude"
for name in herdr-app systemctl; do printf '#!/bin/sh\nexit 0\n' >"$D/stubs/$name"; done
chmod +x "$D"/stubs/*
run() {
  env -i HOME="$D/h" PATH="$D/stubs:/usr/bin:/bin" TMPDIR="${TMPDIR:-/tmp}" DC_SESSION=setup-test \
    XDG_RUNTIME_DIR="$D/run" XDG_STATE_HOME="$D/h/state" "$@"
}

: >"$D/h/.claude/settings.json"
code=0
run bash "$SETUP/install.sh" --home "$D/a" --no-switch >"$D/install.log" 2>&1 || code=$?
check "setup finishes with an empty claude settings file" "$code"
[ "$code" = 0 ] || cat "$D/install.log"
code=0; [ -L "$D/h/.local/bin/dactyl" ] || code=1
check "and links the dactyl command" "$code"
code=0; [ -f "$D/h/.claude/settings.json" ] && [ ! -s "$D/h/.claude/settings.json" ] || code=1
check "and leaves that file as it was" "$code"

# herdr-app status answers, so this only refreshes the files
launch() { run env DACTYL_APP_HOME="$D/b" DACTYL_CORE_KIND="${2:-dactyl}" bash "$1/clients/linux/setup/run-dactyl.sh" >"$D/run.log" 2>&1; }
same() { diff -r -x 'installed-files*' -x start.lock "$1" "$2" >"$D/diff" || { head -n 20 "$D/diff"; return 1; }; }
# changes when a file is written again, even with the same bytes
written() { python3 -I -c 'import os, sys; s = os.stat(sys.argv[1]); print(s.st_ino, s.st_ctime_ns)' "$1"; }
REPO="$(cd "$SETUP/../../.." && pwd)"
code=0; launch "$REPO" || code=$?
check "run-dactyl.sh runs on a new home" "$code"
code=0; same "$D/a" "$D/b" || code=1
check "and gives it the same files as install.sh" "$code"
echo old >"$D/b/dactyl/lua/luahost.py"
launch "$REPO"
code=0; cmp -s "$D/a/dactyl/lua/luahost.py" "$D/b/dactyl/lua/luahost.py" || code=1
check "an old lua file is replaced at the next launch" "$code"

# a checkout that can be edited
C="$D/c1"
mkdir -p "$C/clients"
cp -R "$REPO/clients/linux" "$C/clients/linux"
cp -R "$REPO/compat" "$REPO/agents" "$C/"
icon=dactyl/icons/small/16/tiles/claude-code.svg
# sources changed under 2 s ago are not recorded as installed
settle() { sleep 2.1; }
# launches <what changed> [core kind]: the files are written again, equal a new install, and are then left alone.
launches() {
  local before after
  before="$(written "$D/b/$icon" 2>/dev/null || echo none)"
  code=0; launch "$C" "${2:-dactyl}" || code=1
  after="$(written "$D/b/$icon")"
  [ "$before" != "$after" ] || code=1
  rm -rf "$D/fresh"
  run env DACTYL_NO_LINKS=1 bash "$C/clients/linux/setup/install.sh" --home "$D/fresh" --no-switch >"$D/install.log" 2>&1 || code=1
  same "$D/fresh" "$D/b" || code=1
  check "$1: everything is installed" "$code"
  code=0; launch "$C" "${2:-dactyl}" || code=1
  [ "$after" = "$(written "$D/b/$icon")" ] || code=1
  check "$1: the launch after that copies nothing" "$code"
}
settle
launches "another copy of dactyl"
theme="$C/clients/linux/theme/dactyl.json"
touch -r "$theme" "$D/time"
tr a b <"$theme" >"$D/edited" && cat "$D/edited" >"$theme"
touch -r "$D/time" "$theme"
settle
launches "an edit with the same size and date"
echo '// new' >"$C/clients/linux/mods/dactyl-toast/new.js"
settle
launches "a new file in a mod"
echo '# new' >>"$C/clients/linux/setup/small-icons.py"
settle
launches "a changed icon script"
cp -R "$C" "$D/c2"
rm -rf "$C"
mv "$D/c2" "$C"
settle
launches "an update in the same place"
rm -rf "$D/b"
launches "a deleted home"
rm "$D/b/$icon"
launches "a missing copy"
: >"$D/b/$icon"
launches "an emptied copy"
rm "$D/b/dactyl/installed-files"
rm -rf "$D/b/mods/dactyl-topbar" "$D/b/dactyl/icons/si"
launches "an install that stopped halfway"
launches "a switch to herdr-core" herdr
launches "a switch back"

# a file changed just now could change again without a new time, so that install is not trusted yet
printf ' ' >>"$theme"
launch "$C"
code=0; [ ! -e "$D/b/dactyl/installed-files" ] || code=1
check "a file edited moments ago is installed again at the next launch" "$code"
settle
launch "$C"

# what belongs to the person or to herdr-app is merged at every launch, copied files or not
before="$(written "$D/b/$icon")"
python3 -I - "$D/b" <<'EOF'
import json, os, sys
home = sys.argv[1]
def edit(name, change):
    path = os.path.join(home, name)
    with open(path) as f:
        data = json.load(f)
    change(data)
    with open(path, "w") as f:
        json.dump(data, f)
edit("layouts/dactyl.json", lambda d: d.update(theme={"dark": "dactyl-night", "light": "dactyl-light"}, extra=1))
edit("keys.json", lambda d: d["global"].update({"ctrl+alt+f12": "mine"}))
os.unlink(os.path.join(home, "settings.json"))
EOF
code=0; launch "$C" || code=1
python3 -I - "$D/b" <<'EOF' || code=1
import json, os, sys
load = lambda name: json.load(open(os.path.join(sys.argv[1], name)))
layout = load("layouts/dactyl.json")
assert layout["theme"]["dark"] == "dactyl-night" and "extra" not in layout
assert load("keys.json")["global"]["ctrl+alt+f12"] == "mine"
assert load("settings.json")["telemetry"] is False
EOF
[ "$before" = "$(written "$D/b/$icon")" ] || code=1
check "a picked theme, an own shortcut and first-run settings survive a launch that copies nothing" "$code"

# herdr-app was updated: its own notice stays away, and what it showed before is kept
printf '#!/bin/sh\n[ "${1:-}" != --version ] || echo "herdr-app 9.9.9"\n' >"$D/stubs/herdr-app"
echo '{"last_run": "0.0.1", "presented": ["0.0.1"]}' >"$D/b/update-notes.json"
code=0; launch "$C" || code=1
python3 -I -c 'import json, sys; assert json.load(open(sys.argv[1])) == {"last_run": "9.9.9", "presented": ["0.0.1"]}' "$D/b/update-notes.json" || code=1
check "one notice after an update: herdr-app does not add its own" "$code"
code=0; for f in $(cd "$SETUP/../mods/dactyl-whats-new" && find releases -type f); do cmp -s "$SETUP/../mods/dactyl-whats-new/$f" "$D/b/mods/dactyl-whats-new/$f" || code=1; done
[ -n "$(ls "$D/b/mods/dactyl-whats-new/releases")" ] || code=1
check "release notes and their pictures are installed" "$code"

# a window that is not open yet: it answers after a second, or ends at once
cat >"$D/stubs/herdr-app" <<'EOF'
#!/bin/sh
case "${1:-}" in
  status) [ -e "$HERDR_APP_HOME/up" ] || exit 2; echo '{'; echo '  "layout": "dactyl-glass"'; echo '}' ;;
  do) echo "$*" >>"$HERDR_APP_HOME/asked" ;;
  '') cp "$HERDR_APP_HOME/shared.json" "$HERDR_APP_HOME/at-start"
      [ ! -e "$HERDR_APP_HOME/broken" ] || { echo "no display"; exit 1; }
      echo start >>"$HERDR_APP_HOME/starts"; sleep 1; : >"$HERDR_APP_HOME/up"; sleep 1 ;;
esac
EOF
ln -s /bin/true "$D/stubs/dactyl-core"
echo '{"list": ["dactyl"]}' >"$D/b/dactyl/groups.json"
echo '{"list": ["herdr"]}' >"$D/b/dactyl/groups.herdr-core.json"
echo dactyl >"$D/b/dactyl/core"
echo '{"layout": "main", "other": 1}' >"$D/b/shared.json"
code=0; launch "$C" herdr || code=1
grep -q dactyl-glass "$D/run.log" && [ ! -e "$D/b/asked" ] || code=1
check "a slow window is waited for, and keeps the layout the person chose" "$code"
code=0; grep -q herdr "$D/b/dactyl/groups.json" && grep -q dactyl "$D/b/dactyl/groups.dactyl-core.json" || code=1
check "and each core has its own groups" "$code"
at_start() { python3 -I -c 'import json, sys; assert json.load(open(sys.argv[1])) == json.loads(sys.argv[2])' "$D/b/at-start" "$1"; }
code=0; at_start '{"layout": "dactyl", "other": 1}' || code=1
check "a window last left in another layout starts in Dactyl's" "$code"
# left <text>: what a start makes of a shared.json with this text
left() {
  rm -f "$D/b/up"
  printf '%s' "$1" >"$D/b/shared.json"
  launch "$C" && ! grep -q Traceback "$D/run.log" && cat "$D/b/at-start"
}
code=0; [ "$(left '{"layout": ')" = '{"layout": ' ] && [ "$(left '[1]')" = '[1]' ] || code=1
check "a shared.json that can not be read is left as it is" "$code"
mv "$D/b/shared.json" "$D/b/kept.json"; ln -s kept.json "$D/b/shared.json"; chmod 600 "$D/b/kept.json"
code=0; left '{"layout": "main"}' | grep -q dactyl && [ -L "$D/b/shared.json" ] && [ "$(find "$D/b/kept.json" -perm 600)" ] || code=1
check "one that is a link stays one, with its permissions" "$code"
rm "$D/b/up" "$D/b/shared.json"
echo '{"layout": "dactyl-glass"}' >"$D/b/shared.json"
# a second start brings the window forward, and opens what it was asked for
again() {
  : >"$D/b/asked"; code=0
  (cd "$D" && run env CDPATH="${CDPATH:-}" DACTYL_APP_HOME="$D/b" bash "$C/clients/linux/setup/run-dactyl.sh" "$@") >"$D/run.log" 2>&1 || code=$?
}
asks() { [ "$(cat "$D/b/asked")" = "$(printf '%s\n' "$@")" ] || code=1; }
raise="do mod.open --name dactyl-raise"
again; asks "$raise"
check "a second start brings the window forward" "$code"
mkdir -p "$D/my shop"
again "my shop"; asks "$raise" "do space.new --folder $D/my shop"
check "with a folder it opens there" "$code"
line="$D/two
lines
"
mkdir -p "$line"
again "$line"; asks "$raise" "do space.new --folder $line"
[ "$(tail -c 2 "$D/b/asked" | wc -l)" = 2 ] || code=1
check "a folder's name can end with a new line" "$code"
mkdir -p "$D/else/my shop"
CDPATH="$D/else" again "my shop"; asks "$raise" "do space.new --folder $D/my shop"
check "and is looked for only here" "$code"
again --new-session; asks "$raise" "do space.new"
check "the launcher's new session" "$code"
again --settings; asks "$raise" "do mod.open --name dactyl-settings"
check "the launcher's settings" "$code"
again "$D/none"; [ "$code" = 1 ] && [ ! -s "$D/b/asked" ] && grep -q "not a folder: $D/none" "$D/run.log" && code=0 || code=1
check "a folder that is not there is an error" "$code"
rm "$D/b/up"
again "$D/my shop"; asks "do space.new --folder $D/my shop"
check "a first start opens the folder too" "$code"
rm "$D/b/up" "$D/b/starts"
again "$D/my shop" & other=$!
again --new-session
wait "$other" || true
[ "$(cat "$D/b/starts")" = start ] || code=1
check "two starts at once open one window" "$code"
code=0
if command -v desktop-file-validate >/dev/null 2>&1; then desktop-file-validate "$REPO/packaging/aur/dactyl.desktop" "$REPO/clients/linux/setup/dactyl.desktop" >"$D/run.log" || { code=1; cat "$D/run.log"; }; fi
check "the launcher entries are valid" "$code"
rm "$D/b/up"
: >"$D/b/broken"
code=1; launch "$C" || code=0
at_start '{"layout": "dactyl-glass"}' && grep -q "no display" "$D/run.log" || code=1
check "a window that ends at once is reported with its log" "$code"
exit "$FAIL"
