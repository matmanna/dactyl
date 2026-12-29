#!/usr/bin/env bash
# adds the hooks and the resume service in a scratch HOME, uninstalls, and compares with what was there before
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
D="$(mktemp -d)"
trap 'rm -rf "$D"' EXIT
PASS=0
FAIL=0

eq() { if [ "$2" = "$3" ]; then PASS=$((PASS + 1)); else FAIL=$((FAIL + 1)); echo "FAIL: $1: got '$2', want '$3'"; fi; }
has() { case "$2" in *"$3"*) PASS=$((PASS + 1)) ;; *) FAIL=$((FAIL + 1)); echo "FAIL: $1: '$3' not in '$2'" ;; esac; }

mkdir -p "$D/stubs" "$D/run"
printf '#!/bin/sh\necho "$*" >>"%s/systemctl.log"\n' "$D" >"$D/stubs/systemctl"
chmod +x "$D/stubs/systemctl"

fresh() {
  H="$D/$1"
  SHARE="$H/.local/share/dactyl"
  CLAUDE="$H/.claude/settings.json"
  BOB="$H/.bob/settings/settings.json"
  UNIT="$H/.config/systemd/user/dactyl-agent-resume.service"
  mkdir -p "$H/.claude" "$H/.bob/settings"
  : >"$D/systemctl.log"
}
run() {
  env -i HOME="$H" PATH="$D/stubs:/usr/bin:/bin" TMPDIR="${TMPDIR:-/tmp}" DC_SESSION=uninstall-test \
    XDG_RUNTIME_DIR="$D/run" XDG_STATE_HOME="$H/state" "$@" 2>&1
}
add() { run python3 "$REPO/clients/linux/setup/resume.py" >/dev/null; }
remove() { run sh "$HERE/uninstall.sh"; }
mode() { stat -c %a "$1"; }
there() { if [ -e "$1" ] || [ -L "$1" ]; then echo yes; else echo no; fi; }
edit() { python3 -c 'import json, sys
p = sys.argv[1]
d = json.load(open(p))
exec(sys.argv[2])
open(p, "w").write(json.dumps(d, indent=2) + "\n")' "$@"; }

fresh kept
cat >"$CLAUDE" <<'JSON'
{
  "model": "opus",
  "note": "café",
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "my-own-hook start"
          }
        ]
      }
    ],
    "Stop": []
  }
}
JSON
printf '{\n    "theme": "dark",\n    "hooks": {\n        "PreToolUse": [\n            {\n                "matcher": "Bash",\n                "hooks": [\n                    {\n                        "type": "command",\n                        "command": "check-bash"\n                    }\n                ]\n            }\n        ]\n    }\n}\n' >"$BOB"
chmod 600 "$CLAUDE"
chmod 640 "$BOB"
cp "$CLAUDE" "$D/claude.before"
cp "$BOB" "$D/bob.before"
add
eq "the install adds hooks" "$(grep -c claude-resume-hook "$CLAUDE")" 2
eq "and the service" "$(there "$UNIT")" yes
eq "the backups have the mode of the settings" "$(mode "$CLAUDE.bak-dactyl") $(mode "$BOB.bak-dactyl")" "600 640"
eq "a backup is private while it is written" "$(cd "$D" && echo '{}' >one.json && echo old >one.json.bak-dactyl &&
  chmod 600 one.json && chmod 644 one.json.bak-dactyl && python3 -B - "$REPO/clients/linux/setup" <<'EOF'
import os, pathlib, shutil, sys
sys.path.insert(0, sys.argv[1])
import agents
copy, modes = shutil.copyfileobj, []
def watched(f, to):
    copy(f, to)
    modes.append(oct(os.fstat(to.fileno()).st_mode & 0o777))
shutil.copyfileobj = watched
backup = pathlib.Path("one.json.bak-dactyl")
agents.back_up(pathlib.Path("one.json"), backup)
print(*modes, oct(backup.stat().st_mode & 0o777), backup.read_text().strip())
EOF
)" "0o600 0o600 {}"
: >"$D/systemctl.log"
out="$(remove)"
eq "claude settings are as before" "$(diff "$D/claude.before" "$CLAUDE" || true)" ""
eq "bob settings are as before" "$(diff "$D/bob.before" "$BOB" || true)" ""
eq "claude settings keep their mode" "$(mode "$CLAUDE")" 600
eq "bob settings keep their mode" "$(mode "$BOB")" 640
eq "the service file is gone" "$(there "$UNIT")" no
has "the service is stopped" "$(cat "$D/systemctl.log")" "disable --now dactyl-agent-resume.service"
eq "nothing else is stopped" "$(grep -c -v -e dactyl-agent-resume -e daemon-reload "$D/systemctl.log" || true)" 0
eq "a spare backup is removed" "$(there "$H/.claude/settings.json.bak-dactyl")" no
eq "no temporary file is left" "$(find "$H" -name '.dactyl-*' | wc -l | tr -d ' ')" 0

# settings switches one agent off and on, and a later install leaves it off
fresh switched
printf '{\n  "model": "opus"\n}\n' >"$CLAUDE"
cp "$CLAUDE" "$D/claude.before"
add
agents() { run python3 -I "$REPO/clients/linux/setup/agents.py" "$@"; }
has "status says on" "$(agents status)" '"claude": {"present": true, "ready": true, "readable": true, "on": true'
agents off claude >/dev/null
eq "off puts claude settings back" "$(diff "$D/claude.before" "$CLAUDE" || true)" ""
eq "off leaves bob" "$(there "$H/.bob/settings/settings.json")" yes
add
eq "an install leaves it off" "$(grep -c claude-resume-hook "$CLAUDE" || true)" 0
agents on claude >/dev/null
eq "on adds the hooks again" "$(grep -c claude-resume-hook "$CLAUDE")" 2
: >"$D/systemctl.log"
agents off reporter >/dev/null
has "the reporter is disabled" "$(cat "$D/systemctl.log")" "disable --now dactyl-agent-resume.service"
: >"$D/systemctl.log"
add
eq "an install does not start it again" "$(grep -c -e enable -e restart "$D/systemctl.log" || true)" 0
printf 'not json' >"$CLAUDE"
has "a file that is not json is not changed" "$(agents off claude || true)" "still has a hook"
eq "and stays as it was" "$(cat "$CLAUDE")" "not json"
remove >/dev/null

# as on a mac, with stand-ins for launchctl and python's platform
fresh launchd
echo '{}' >"$CLAUDE"
AGENT="$H/Library/LaunchAgents/dev.dactyl.agent-resume.plist"
printf '#!/bin/sh\necho "$*" >>"%s/launchctl.log"\ncase $1 in bootstrap) : >"%s/loaded" ;; bootout) rm -f "%s/loaded" ;; print) [ -e "%s/loaded" ] ;; esac\n' "$D" "$D" "$D" "$D" >"$D/stubs/launchctl"
chmod +x "$D/stubs/launchctl"
: >"$D/launchctl.log"
: >"$D/systemctl.log"
onmac() { run python3 -B -c 'import os, runpy, sys
sys.platform = "darwin"
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")' "$REPO/clients/linux/setup/$@"; }
has "a mac's reporter is started by launchd" "$(onmac resume.py)" "started dev.dactyl.agent-resume.plist"
has "in the person's own session" "$(cat "$D/launchctl.log")" "bootstrap gui/$(id -u) $AGENT"
eq "its file runs the reporter" "$(python3 -c 'import plistlib, sys
p = plistlib.load(open(sys.argv[1], "rb"))
print(p["Label"], p["ProgramArguments"][-1], p["RunAtLoad"], p["KeepAlive"])' "$AGENT")" \
  "dev.dactyl.agent-resume $H/.local/share/dactyl/dactyl-agent-resume.py True {'SuccessfulExit': False}"
eq "what it reads processes with is beside it" "$(there "$H/.local/share/dactyl/macproc.py")" yes
eq "no systemd file is made" "$(there "$UNIT")$(cat "$D/systemctl.log")" no
has "status says on" "$(onmac agents.py status)" '"reporter": {"ready": true, "on": true}'
onmac agents.py off reporter
has "off stops it" "$(onmac agents.py status)" '"reporter": {"ready": true, "on": false}'
has "and keeps it off at the next login" "$(cat "$D/launchctl.log")" "disable gui/$(id -u)/dev.dactyl.agent-resume"
has "an install leaves it off" "$(onmac resume.py)" "is switched off, not started"
onmac agents.py on reporter
has "on starts it again" "$(onmac agents.py status)" '"reporter": {"ready": true, "on": true}'
cp "$AGENT" "$D/agent.plist"
out="$(remove)"
eq "the uninstall stops it" "$(there "$D/loaded")" no
eq "and removes its file" "$(there "$AGENT")" no
mkdir -p "$H/.claude" && onmac resume.py >/dev/null
echo '<!-- mine -->' >>"$AGENT"
: >"$D/launchctl.log"
has "a changed file stays" "$(remove)" "left $AGENT"
eq "but is stopped" "$(there "$D/loaded")" no
has "and is not started at the next login" "$(cat "$D/launchctl.log")" "disable gui/$(id -u)/dev.dactyl.agent-resume"
has "an install turns it on again" "$(onmac resume.py; tail -n 2 "$D/launchctl.log")" "enable gui/$(id -u)/dev.dactyl.agent-resume"
fresh "a & <b>"
AGENT="$H/Library/LaunchAgents/dev.dactyl.agent-resume.plist"
onmac resume.py >/dev/null
has "a path with characters that xml writes in another way" "$(onmac agents.py status)" '"reporter": {"ready": true, "on": true}'
remove >/dev/null
eq "is uninstalled too" "$(there "$AGENT")$(there "$D/loaded")" nono
rm "$D/stubs/launchctl"

fresh later
printf '{\n    "model": "opus"\n}\n' >"$CLAUDE"
add
edit "$CLAUDE" 'd["added"] = True'
remove >/dev/null
eq "a setting made after the install stays" "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])))' "$CLAUDE")" "{'model': 'opus', 'added': True}"
eq "and so does the differing backup" "$(there "$H/.claude/settings.json.bak-dactyl")" yes

fresh changed
echo '{}' >"$CLAUDE"
echo '{}' >"$BOB"
add
edit "$CLAUDE" 'd["hooks"]["SessionStart"][0]["hooks"][0]["timeout"] = 5
d["hooks"]["SessionEnd"][0]["hooks"].append({"type": "command", "command": "mine"})'
edit "$BOB" 'd["hooks"]["Stop"][0]["matcher"] = "x"'
echo "# mine" >>"$UNIT"
out="$(remove)"
eq "a changed hook stays" "$(grep -c 'claude-resume-hook.sh start' "$CLAUDE")" 1
eq "a hook beside ours stays" "$(grep -c '"mine"' "$CLAUDE")" 1
eq "ours beside it is removed" "$(grep -c 'claude-resume-hook.sh end' "$CLAUDE" || true)" 0
eq "a hook given a matcher stays" "$(grep -c 'dactyl-bob-hook.sh stop' "$BOB")" 1
eq "the other bob hooks are removed" "$(grep -c dactyl-bob-hook "$BOB")" 1
has "and it says so" "$out" "left a changed hook"
eq "a changed service file stays" "$(there "$UNIT")" yes
has "but is stopped" "$(cat "$D/systemctl.log")" "disable --now"

fresh broken
echo '{}' >"$CLAUDE"
echo '{}' >"$BOB"
add
printf '// a comment\n{"hooks": {}}\n' >"$CLAUDE"
cp "$CLAUDE" "$D/claude.before"
out="$(remove)"
eq "a file that does not parse is not touched" "$(diff "$D/claude.before" "$CLAUDE" || true)" ""
has "and it says so" "$out" "cannot be read as json"
eq "the other file is still cleaned" "$(grep -c dactyl-bob-hook "$BOB" || true)" 0

fresh linked
echo '{"a": 1}' >"$D/dotfiles.json"
ln -s "$D/dotfiles.json" "$CLAUDE"
add
remove >/dev/null
eq "a linked settings file stays a link" "$([ -L "$CLAUDE" ] && echo yes || echo no)" yes
eq "and is cleaned" "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])))' "$D/dotfiles.json")" "{'a': 1}"

# a settings file that cannot be used does not stop the install, and is left as it is
broken() {
  fresh "broken-$1"
  printf '%s' "$2" >"$CLAUDE"
  echo '{}' >"$BOB"
  [ "$1" != readonly ] || chmod 444 "$CLAUDE"
  status=0
  out="$(run python3 "$REPO/clients/linux/setup/resume.py")" || status=$?
  eq "$1: the install goes on" "$status" 0
  has "$1: and says so" "$out" "left $CLAUDE alone"
  eq "$1: the file is as it was" "$(cat "$CLAUDE")" "$2"
  eq "$1: the other agent gets its hook" "$(grep -c dactyl-bob-hook "$BOB")" 6
}
broken empty ""
broken comment '{ "model": "opus", } // mine'
broken null '{"hooks": null}'
broken list '[]'
[ "$(id -u)" = 0 ] || broken readonly '{"model": "opus"}'

fresh none
rmdir "$H/.claude" "$H/.bob/settings" "$H/.bob"
mkdir -p "$SHARE"
out="$(remove)"
eq "no settings are made" "$(there "$H/.claude")$(there "$H/.bob")" nono
eq "no service is touched without one" "$(cat "$D/systemctl.log")" ""

fresh apps
mkdir -p "$SHARE/client/compat"
cp -R "$REPO/compat/rex-cli" "$REPO/compat/rex-lua" "$REPO/compat/rex-serve" "$SHARE/client/compat/"
run python3 -B "$SHARE/client/compat/rex-cli/rex" rex-apps on >/dev/null
run "$SHARE/client/compat/rex-cli/dactyl" version >/dev/null
eq "the command keeps its compiled code" "$(ls "$H/.cache/dactyl/cli" | grep -c -- '-rexcpython')" 1
eq "rex's apps are let in" "$(there "$H/state/dactyl/rex-apps.json")$(there "$H/.local/bin/rex")" yesyes
remove >/dev/null
eq "and uninstall ends that" "$(there "$H/state/dactyl/rex-apps.json")$(there "$H/.local/bin/rex")" nono
eq "and the compiled code goes" "$(there "$H/.cache/dactyl")" no

echo "passed $PASS, failed $FAIL"
[ "$FAIL" -eq 0 ]
