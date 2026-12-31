#!/usr/bin/env bash
# installs, updates, runs and removes Dactyl as macos does it, in a scratch HOME from a local server
#   test-macos.sh                               on linux, with stand-ins for macos, dactyl-core and the window app
#   test-macos.sh <releases folder> [out]       on a mac, with real files from build-dist.sh. out gets a screenshot and logs
# macos has bash 3.2 and no timeout, setsid, sed -i or /proc like linux's, so this uses none of them
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
DIST=""
OUT=""
if [ $# -gt 0 ]; then
  [ "$(uname -s)" = Darwin ] || { echo "real release files need a mac" >&2; exit 2; }
  DIST="$(cd "$1" && pwd)"
  [ $# -lt 2 ] || { mkdir -p "$2"; OUT="$(cd "$2" && pwd)"; }
  # short, for unix socket paths
  D="$(mktemp -d /tmp/dsm.XXXXXX)"
else
  D="$(mktemp -d "${TMPDIR:-/tmp}/dsm.XXXXXX")"
fi
D="$(cd "$D" && pwd -P)"
SITE="$D/site/releases"
H="$D/h"
BIN="$H/.local/bin"
SHARE="$H/.local/share/dactyl"
A="$H/.herdr-app-dactyl"
WINDOW="$H/Applications/Dactyl.app"
NOTIFIER="$SHARE/notifier/Dactyl.app"
LEAST="$(sed -n 's/^mac_least=//p' "$HERE/install.sh")"
PASS=0
SERVER=""

step() { printf '\n== %s\n' "$*"; }
# with GO_ON the steps after a failed one still tell what they find
GO_ON=""
FAILED=""
fail() { echo "FAIL: $*" >&2; [ -n "$GO_ON" ] || exit 1; FAILED=1; }
eq() { if [ "$2" = "$3" ]; then PASS=$((PASS + 1)); else fail "$1: got '$2', want '$3'"; fi; }
has() { case "$2" in *"$3"*) PASS=$((PASS + 1)) ;; *) fail "$1: '$3' not in '$2'" ;; esac; }
hasnt() { case "$2" in *"$3"*) fail "$1: '$3' in '$2'" ;; *) PASS=$((PASS + 1)) ;; esac; }
there() { if [ -e "$1" ] || [ -L "$1" ]; then echo yes; else echo no; fi; }
# processes started from the scratch folder, and nothing else
mine() { ps -ax -o pid= -o args= | D="$D/h/" awk 'index($0, ENVIRON["D"]) && $2 != "awk" { print $1 }'; }
finish() {
  status=$?
  if [ -n "$OUT" ]; then
    cp "$A/app.log" "$OUT/" 2>/dev/null || true
    cp "$H"/.local/state/dactyl-core/mt/*.log "$OUT/" 2>/dev/null || true
  fi
  [ "$status" -eq 0 ] || tail -n 40 "$A/app.log" 2>/dev/null || true
  pids="$(mine)"
  # shellcheck disable=SC2086
  [ -z "$pids" ] || kill $pids 2>/dev/null || true
  [ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null || true
  sleep 1
  rm -rf "$D"
  exit "$status"
}
trap finish EXIT

mkdir -p "$H/.claude" "$D/site" "$D/tmp"
echo '{"model": "opus"}' >"$H/.claude/settings.json"
cp "$H/.claude/settings.json" "$D/claude.before"
ssh-keygen -q -t ed25519 -N '' -C '' -f "$D/key"
# a terminal filled with one color, so a drawn one can be told from a blank window
cat >"$D/paint.sh" <<'EOF'
#!/bin/bash
for word do case "$word" in -*c) exec /bin/bash "$@" ;; esac; done
while :; do printf '\033[48;2;255;0;170m\033[2J\033[H'; sleep 1; done
EOF
chmod +x "$D/paint.sh"
# how much of a png has that color, in percent
cat >"$D/pink.py" <<'EOF'
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
at, body = 8, b""
while at < len(data):
    size, kind = struct.unpack(">I4s", data[at:at + 8])
    chunk = data[at + 8:at + 8 + size]
    if kind == b"IHDR":
        width, height, depth, color = struct.unpack(">IIBB", chunk[:10])
    elif kind == b"IDAT":
        body += chunk
    at += size + 12
assert color in (2, 6), color
step = (3 if color == 2 else 4) * depth // 8
raw, line, seen = zlib.decompress(body), bytearray(width * step), 0
for y in range(height):
    start = y * (width * step + 1)
    how, new = raw[start], bytearray(raw[start + 1:start + 1 + width * step])
    for i in range(len(new)):
        a = new[i - step] if i >= step else 0
        b = line[i]
        c = line[i - step] if i >= step else 0
        near = min((a, b, c), key=lambda v: abs(a + b - c - v))
        new[i] = (new[i] + (0, a, b, (a + b) // 2, near)[how]) & 255
    line = new
    for x in range(0, len(line), step):
        r, g, b = line[x], line[x + depth // 8], line[x + 2 * (depth // 8)]
        seen += r > 180 and g < 90 and 100 < b < 220
print(seen * 100 // (width * height))
EOF

if [ -n "$DIST" ]; then
  TOOLS=/usr/bin:/bin:/usr/sbin:/sbin
else
  # only what macos has, by name. its sh is bash
  TOOLS="$D/mac"
  mkdir -p "$TOOLS" "$D/made/core/Dactyl Core.app/Contents/MacOS" "$D/made/app/Herdr.app/Contents/MacOS" "$D/made/client"
  for tool in awk base64 basename bash cat chmod cp curl cut date dirname env find getconf grep head id install kill ln ls mkdir \
    mktemp mv ps python3 readlink rm rmdir sed seq shasum sleep sort ssh-keygen stat tail touch tr wc; do
    path="$(command -v "$tool")" || { echo "needs $tool" >&2; exit 2; }
    ln -s "$path" "$TOOLS/$tool"
  done
  printf '#!/bin/bash\nexec /bin/bash --posix "$@"\n' >"$TOOLS/sh"
  # signs nothing, and tells what it was asked
  cat >"$TOOLS/codesign" <<EOF
#!/bin/bash
echo "\$*" >>"$D/signed"
if [ "\$1" = -d ]; then echo '<plist version="1.0"><dict/></plist>'; fi
EOF
  # unpacks xz without an xz command, as macos does
  tar="$(command -v bsdtar || command -v tar)"
  printf '#!/bin/bash\nPATH=/usr/bin:/bin exec %s "$@"\n' "$tar" >"$TOOLS/tar"
  cat >"$TOOLS/uname" <<'EOF'
#!/bin/bash
case "${1:-}" in -m) cat "${0%/*}/../machine" ;; *) echo Darwin ;; esac
EOF
  echo arm64 >"$D/machine"
  printf '#!/bin/bash\n[ "$*" = -productVersion ] && cat "%s/version"\n' "$D" >"$TOOLS/sw_vers"
  echo "$LEAST" >"$D/version"
  chmod +x "$TOOLS/sh" "$TOOLS/tar" "$TOOLS/uname" "$TOOLS/codesign" "$TOOLS/sw_vers"
  DIST="$D/dist"
  mkdir -p "$DIST/core" "$DIST/app" "$DIST/client"
fi

run() {
  env -i HOME="$H" USER="${USER:-}" LOGNAME="${LOGNAME:-}" PATH="$BIN:$TOOLS" TMPDIR="$D/tmp" DC_SESSION=mt LANG=en_US.UTF-8 \
    TERM=xterm-256color SHELL="$D/paint.sh" DACTYL_RELEASES_URL="$URL" "$@" 2>&1
}
dactyl() { run "$BIN/dactyl" "$@"; }
app() { run env HERDR_APP_HOME="$A" "$SHARE/app/herdr-app" "$@"; }
recorded() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$SHARE/release.json" "$1"; }

# info <app> <key>: from its Info.plist
info() { python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1] + "/Contents/Info.plist", "rb")).get(sys.argv[2], ""))' "$1" "$2"; }

# standins <core version> <app version>: release files in the form build-dist.sh gives them
standins() {
  local w="$D/made"
  cat >"$w/core/dactyl-core" <<EOF
#!/bin/bash
base=\$HOME/.local/share/dactyl-core
case "\${1:-}" in
  --version) echo "dcore $1" ;;
  --hc-install-bundle)
    echo "\$*" >>"$D/bundles"
    rm -rf "\$base"
    mkdir -p "\$base/active"
    cp -R "\${2%/Contents/*}" "\$base/active/"
    ln -s "\$base/active/Dactyl Core.app" "\$base/current"
    ln -sfn "\$base/current/Contents/MacOS/dactyl-core" "\$3"
    ln -sfn "\$base/current/Contents/MacOS/dactyl-core" "\${3%/*}/dcore" ;;
esac
EOF
  cat >"$w/app/Herdr.app/Contents/MacOS/Herdr" <<EOF
#!/bin/bash
open=\${HERDR_APP_HOME:-}/open
case "\${1:-}" in
  --version) echo "herdr-app $2" ;;
  status) [ -f "\$open" ] && echo '{"layout": "dactyl", "errors": []}' ;;
  do) [ "\$2" != app.quit ] || rm -f "\$open" ;;
  "") echo "\$\$ \$(ps -o sid= -p \$\$) \$HERDR_CORE_DIRS" >"\$open"; while [ -f "\$open" ]; do sleep 0.1; done ;;
esac
EOF
  # the texts of the real program that macapp.py changes, unless a test leaves them out
  [ -n "${NO_TEXTS:-}" ] || python3 -I - "$REPO/clients/linux/setup" "$w/names.json" >>"$w/app/Herdr.app/Contents/MacOS/Herdr" <<'EOF'
import hashlib, json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import names
body = b"exit\n"
# some texts are part of longer ones
for old, _, times in sorted(names.texts("macos-aarch64"), key=lambda t: -len(t[0])):
    body += (old + b"\n") * (times - body.count(old))
# the maker's logo is not in this repository, so a stand-in for each picture goes into the program and the table
table = names.table()
for n, entry in enumerate(table["pictures"]):
    old = (names.PNG + b"logo %d " % n).ljust(entry["size"], b".")
    entry["old"] = hashlib.sha256(old).hexdigest()
    body += old + b"\n"
with open(sys.argv[2], "w") as f:
    json.dump(table, f)
sys.stdout.buffer.write(body)
EOF
  python3 -I - "$w/app/Herdr.app/Contents" "$2" <<'EOF'
import os, plistlib, sys
contents, version = sys.argv[1:]
os.makedirs(contents + "/Resources", exist_ok=True)
for name in ("Herdr.icns", "LICENSE", "THIRD-PARTY-NOTICES"):
    open(contents + "/Resources/" + name, "w").write(name)
plistlib.dump(dict(CFBundleExecutable="Herdr", CFBundleIdentifier="dev.herdr.app", CFBundleName="Herdr", CFBundleDisplayName="Herdr", CFBundleIconFile="Herdr",
                   CFBundleShortVersionString=version, NSCameraUsageDescription="Programs in Herdr can use the camera.", LSEnvironment={}), open(contents + "/Info.plist", "wb"))
EOF
  mkdir -p "$w/notifier/Dactyl.app/Contents/MacOS"
  printf '#!/bin/bash\n# with %s\nprintf "%%s|" "$@" >>"%s/posted"\n' "$2" "$D" >"$w/notifier/Dactyl.app/Contents/MacOS/Dactyl"
  chmod +x "$w/notifier/Dactyl.app/Contents/MacOS/Dactyl"
  tar -C "$w/notifier" -czf "$DIST/app/notifier.tar.gz" Dactyl.app
  chmod +x "$w/core/dactyl-core" "$w/app/Herdr.app/Contents/MacOS/Herdr"
  cp "$w/core/dactyl-core" "$w/core/Dactyl Core.app/Contents/MacOS/"
  tar -C "$w/core" -czf "$DIST/core/core.tar.gz" dactyl-core "Dactyl Core.app"
  tar -C "$w/app" -cJf "$DIST/app/app.tar.xz" Herdr.app
  (cd "$REPO" && git ls-files -co --exclude-standard clients/linux agents compat services/bridge/dactyl-mcp.py LICENSE | tar -cf - -T -) | tar -xf - -C "$w/client"
  cp "$w/names.json" "$w/client/clients/linux/setup/names.json"
  tar -C "$w/client" -czf "$DIST/client/client.tar.gz" .
  python3 -I - "$DIST" "$@" <<'EOF'
import hashlib, json, sys
dist, core, app = sys.argv[1:]
def entry(name):
    return {"url": "http://x/releases/" + name, "sha256": hashlib.sha256(open(f"{dist}/{name}", "rb").read()).hexdigest()}
json.dump({"version": core, "targets": {"macos-aarch64": entry("core/core.tar.gz")}}, open(dist + "/core/latest.json", "w"))
json.dump({"version": app, "targets": {"macos-aarch64": entry("app/app.tar.xz")}, "shims": {"macos-aarch64": entry("app/notifier.tar.gz")}}, open(dist + "/app/beta.json", "w"))
json.dump({"version": "0", **entry("client/client.tar.gz")}, open(dist + "/client/beta.json", "w"))
EOF
  cp "$REPO/core/distribution/install.sh" "$DIST/core/"
  cp "$HERE/install.sh" "$HERE/uninstall.sh" "$DIST/"
}

sign() {
  rm -f "$SITE/SHA256SUMS" "$SITE/SHA256SUMS.sig"
  python3 -I - "$SITE" <<'EOF'
import hashlib, pathlib, sys
site = pathlib.Path(sys.argv[1])
lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(site)}\n" for f in sorted(site.rglob("*")) if f.is_file()]
(site / "SHA256SUMS").write_text("".join(lines))
EOF
  ssh-keygen -Y sign -q -f "$D/key" -n dactyl-release "$SITE/SHA256SUMS"
}
# publish <dactyl version>: serves the files as that version, signed with a key made here
publish() {
  rm -rf "$SITE"
  cp -R "$DIST" "$SITE"
  python3 -I - "$SITE" "$URL" "$1" "$(cut -d' ' -f3 "$HERE/release-key.pub")" "$(cut -d' ' -f2 "$D/key.pub")" <<'EOF'
import hashlib, io, json, pathlib, sys, tarfile
site, url, version, real, key = sys.argv[1:]
site = pathlib.Path(site)
real, key = real.encode(), key.encode()
def local(entry):
    entry["url"] = url + "/" + entry["url"].split("/releases/", 1)[1]
    return site / entry["url"][len(url) + 1:]
for name in ("core/latest.json", "app/beta.json"):
    data = json.loads((site / name).read_text())
    for entry in [*data["targets"].values(), *data.get("shims", {}).values()]:
        local(entry)
    (site / name).write_text(json.dumps(data))
client = json.loads((site / "client/beta.json").read_text())
path, made, swapped = local(client), io.BytesIO(), 0
with tarfile.open(path) as old, tarfile.open(fileobj=made, mode="w:gz") as new:
    for m in old:
        body = old.extractfile(m).read() if m.isfile() else None
        if m.name.endswith("clients/linux/setup/update.py"):
            swapped += body.count(real)
            body = body.replace(real, key)
            m.size = len(body)
        new.addfile(m, io.BytesIO(body) if body is not None else None)
path.write_bytes(made.getvalue())
client.update(version=version, sha256=hashlib.sha256(made.getvalue()).hexdigest())
(site / "client/beta.json").write_text(json.dumps(client))
script = (site / "install.sh").read_bytes()
assert swapped == 1 and script.count(real) == 1, "the release key was not found"
(site / "install.sh").write_bytes(script.replace(real, key))
EOF
  sign
}

PORT="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
URL="http://127.0.0.1:$PORT/releases"
MAC=yes
if [ "$TOOLS" = "$D/mac" ]; then MAC=; standins 0.1.23 0.1.21; fi
(cd "$D/site" && exec python3 -I -m http.server "$PORT" --bind 127.0.0.1) >"$D/http.log" 2>&1 &
SERVER=$!
publish 0.9.1
for _ in $(seq 50); do curl -fs "$URL/install.sh" -o /dev/null && break; sleep 0.1; done

step "refusals"
eq "the installer asks for what the notifier needs" "$LEAST" "$(sed -n 's/.*<key>LSMinimumSystemVersion<\/key><string>\(.*\)<\/string>/\1/p' "$HERE/macos/build-notifier.sh")"
if [ -z "$MAC" ]; then
  # refused <name> <text>: that the installer says it, asks the server for nothing and changes nothing. a variable of older versions does not help
  refused() {
    find "$H" "$D/tmp" | sort >"$D/before"
    asked="$(grep -c GET "$D/http.log")"
    has "$1 is refused" "$(run sh "$SITE/install.sh" || true)" "$2"
    has "$1 is refused with DACTYL_MACOS=1" "$(run env DACTYL_MACOS=1 sh "$SITE/install.sh" || true)" "$2"
    eq "$1: nothing is downloaded" "$(grep -c GET "$D/http.log")" "$asked"
    eq "$1: nothing is changed" "$(find "$H" "$D/tmp" | sort | cmp - "$D/before" && echo same)" same
  }
  echo x86_64 >"$D/machine"
  refused "an intel mac" "dactyl needs a mac with apple silicon, and this one reports x86_64"
  echo arm64 >"$D/machine"
  for old in 11.7.10 "$((${LEAST%.*} - 1)).9" 9.12; do
    echo "$old" >"$D/version"
    refused "macos $old" "dactyl needs macos $LEAST or newer, and this mac has $old"
  done
  echo "$LEAST" >"$D/version"
  # a program starts with this header. the linker writes the oldest macos into it
  python3 -I -c 'import struct, sys
sys.stdout.buffer.write(struct.pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, 2, 40, 0, 0) + struct.pack("<4I", 0x1b, 16, 0, 0) + struct.pack("<6I", 0x32, 24, 1, 13 << 16 | 1 << 8, 0, 0))' >"$D/program"
  has "what a program needs is read from it" "$(python3 -I "$HERE/macos/needs.py" 13.1 "$D/program")" "macos 13.1"
  has "a program for a newer macos fails a release" "$(python3 -I "$HERE/macos/needs.py" 13.0 "$D/program" 2>&1 || true)" "not all of these run on macos 13.0"
  printf '#!/bin/bash\nexit 2\n' >"$TOOLS/xcode-select"
  chmod +x "$TOOLS/xcode-select"
  # as apple's stand-in for python3 is found
  cat >"$D/nopython.sh" <<'EOF'
command() { if [ "$*" = "-v python3" ]; then echo /usr/bin/python3; else builtin command "$@"; fi; }
. "$1"
EOF
  has "a mac with no python3 is refused" "$(run bash "$D/nopython.sh" "$SITE/install.sh" || true)" "xcode-select --install"
  rm "$TOOLS/xcode-select"
fi
echo x >>"$SITE/SHA256SUMS"
has "a bad signature is refused" "$(run sh "$SITE/install.sh" || true)" "signature does not verify"
sign
echo >>"$SITE/app/beta.json"
has "a changed file is refused" "$(run sh "$SITE/install.sh" || true)" "app/beta.json does not match the signed checksum list"
eq "a refused install leaves nothing" "$(there "$SHARE/release.json")$(there "$BIN/dactyl")$(there "$BIN/dactyl-core")" nonono

step "install"
publish 0.9.1
# as the README has it, from this server
out="$(run sh -c "curl -fsSL $URL/install.sh | sh")" || { echo "$out"; fail "the install stopped"; }
echo "$out"
has "it says how to open it" "$out" "open Dactyl from the Applications folder in your home or with spotlight, or run: $BIN/dactyl-app"
hasnt "nothing about vulkan" "$out" vulkan
eq "the version is recorded" "$(recorded version)" 0.9.1
eq "no linux app menu entry" "$(there "$H/.local/share/applications")" no
eq "no systemd folder" "$(there "$H/.config/systemd")" no
eq "dactyl-core is the app bundle" "$(there "$H/.local/share/dactyl-core/active/Dactyl Core.app")" yes
has "dactyl-core runs" "$(run "$BIN/dactyl-core" --version)" "dcore "
has "and dcore" "$(run "$BIN/dcore" --version)" "dcore "
has "the window app runs" "$(app --version)" "herdr-app "
eq "it is in the person's Applications, as Dactyl" "$(there "$WINDOW")$(find "$SHARE/app" -name '*.app')" yes
if [ -n "$MAC" ]; then
  python3 -I "$HERE/macos/needs.py" "$LEAST" "$WINDOW/Contents/MacOS/Dactyl" "$NOTIFIER/Contents/MacOS/Dactyl" \
    "$H/.local/share/dactyl-core/active/Dactyl Core.app/Contents/MacOS/dactyl-core" || fail "a program needs a newer macos than $LEAST"
fi
for key in CFBundleName CFBundleDisplayName CFBundleExecutable CFBundleIconFile; do eq "$key" "$(info "$WINDOW" "$key")" Dactyl; done
eq "its identifier" "$(info "$WINDOW" CFBundleIdentifier)" dev.dactyl.app
eq "its icon is Dactyl's" "$(cmp "$WINDOW/Contents/Resources/Dactyl.icns" "$REPO/clients/linux/assets/dactyl.icns" && echo same)" same
hasnt "permission prompts do not name Herdr" "$(info "$WINDOW" NSCameraUsageDescription)" Herdr
hasnt "and neither do the menus" "$(grep -a -o -E 'Hide.{0,8}Hide Others.{10}|.{16}Send Feedback' "$WINDOW/Contents/MacOS/Dactyl")" Herdr
eq "nor do the maker's logos" "$(grep -a -c 'logo [0-9] \.\.' "$WINDOW/Contents/MacOS/Dactyl" || true)" 0
hasnt "nor the screen for a missing server" "$(grep -a -o -E 'Herdr needs herdr-core|Update herdr-core' "$WINDOW/Contents/MacOS/Dactyl" || true)" erdr
eq "the maker's licence is with it, and a note that it was changed" \
  "$(there "$WINDOW/Contents/Resources/LICENSE")$(there "$WINDOW/Contents/Resources/THIRD-PARTY-NOTICES")$(there "$WINDOW/Contents/Resources/CHANGED")" yesyesyes
has "macos starts it with Dactyl's home" "$(info "$WINDOW" LSEnvironment)" "'HERDR_APP_HOME': '$A'"
has "and with the window app's updates off" "$(info "$WINDOW" LSEnvironment)" "'HERDR_APP_NO_UPDATE': '1'"
eq "the notifier is there" "$(there "$NOTIFIER/Contents/MacOS/Dactyl")" yes
has "the dactyl command runs" "$(dactyl version)" "rex "
eq "and is linked twice" "$(readlink "$BIN/dactyl")" "$(readlink "$BIN/rex")"
has "it knows how it was installed" "$(dactyl update)" "0.9.1 is the latest"
has "claude code has its hook" "$(cat "$H/.claude/settings.json")" claude-resume-hook

if [ -n "$MAC" ]; then
  step "signatures"
  for bundle in "$WINDOW" "$NOTIFIER" "$H/.local/share/dactyl-core/active/Dactyl Core.app"; do
    codesign --verify --deep --strict "$bundle" || fail "the signature of $bundle does not verify"
    codesign -dvv "$bundle" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier|Signature)' || true
    eq "no quarantine mark on ${bundle##*/}" "$(xattr -r "$bundle" | grep -c com.apple.quarantine || true)" 0
    # only told, not checked: whether gatekeeper would open it had a browser downloaded it
    spctl --assess --type execute --verbose=2 "$bundle" 2>&1 || true
  done
  allowed="$(codesign -d --entitlements - --xml "$WINDOW" 2>/dev/null)"
  for right in cs.allow-jit device.audio-input device.camera automation.apple-events; do has "it may still ask for $right" "$allowed" "com.apple.security.$right"; done

  step "resume reporter"
  agent="$H/Library/LaunchAgents/dev.dactyl.agent-resume.plist"
  job="gui/$(id -u)/dev.dactyl.agent-resume"
  eq "launchd has its file" "$(there "$agent")" yes
  for _ in $(seq 20); do launchctl print "$job" 2>/dev/null | grep -q 'state = running' && break; sleep 0.5; done
  has "and runs it" "$(launchctl print "$job" 2>&1 || true)" "state = running"

  step "server: start, run, restart"
  dcore() { run "$BIN/dactyl-core" "$@"; }
  dcore server start
  dcore run --bg 'echo marker-$((6*7)); exec sleep 600'
  sleep 2
  has "the program's output is on its screen" "$(dcore read t1)" marker-42
  dcore server restart
  has "the terminal lives through a restart" "$(dcore ls)" '"state":"live"'
  has "and so does its screen" "$(dcore read t1)" marker-42
  dactyl --autostart=false session ls || fail "the dactyl command does not find the server"
fi

step "update"
[ -n "$MAC" ] || echo 26.1 >"$D/version"
python3 -I - "$A/keys.json" <<'EOF'
import json, sys
keys = json.load(open(sys.argv[1]))
keys["global"]["cmd-j"] = "tab.new"
keys["global"]["f2"] = "space.new"
json.dump(keys, open(sys.argv[1], "w"))
EOF
echo '# mine' >>"$H/.config/dactyl-core/config.toml"
before="$(cat "$D/bundles" 2>/dev/null || true)"
publish 0.9.2
has "--check finds it" "$(dactyl update --check)" "0.9.2 is available"
echo x >>"$SITE/install.sh"
has "a changed installer is refused" "$(dactyl update || true)" "does not match"
eq "and nothing changed" "$(recorded version)" 0.9.1
publish 0.9.2
out="$(dactyl update)" || { echo "$out"; fail "the update stopped"; }
has "it finishes" "$out" "updated from 0.9.1"
hasnt "an unchanged window app is not downloaded" "$out" "downloading the window app"
eq "and is still there" "$(info "$WINDOW" CFBundleIdentifier)$(there "$NOTIFIER")" dev.dactyl.appyes
eq "an unchanged dactyl-core is left alone" "$(cat "$D/bundles" 2>/dev/null || true)" "$before"
eq "the new version is recorded" "$(recorded version)" 0.9.2
eq "edited shortcuts are kept" "$(python3 -c 'import json, sys; k = json.load(open(sys.argv[1]))["global"]; print(k["cmd-j"], k["f2"])' "$A/keys.json")" "tab.new space.new"
eq "and dactyl-core's settings" "$(tail -n 1 "$H/.config/dactyl-core/config.toml")" "# mine"
publish 0.9.1
has "never to an older version" "$(dactyl update)" "0.9.2 is the latest"
if [ -n "$MAC" ]; then
  has "the terminal lived through the update" "$(dcore read t1)" marker-42
  has "command shortcuts are there" "$(cat "$A/keys.json")" '"cmd-c": "terminal.copy"'
  dcore server stop
else
  standins 0.1.24 0.1.22
  publish 0.9.3
  dactyl update >/dev/null
  eq "a changed dactyl-core is replaced" "$(run "$BIN/dactyl-core" --version)" "dcore 0.1.24"
  eq "and a changed window app" "$(app --version)" "herdr-app 0.1.22"
  eq "and a changed notifier" "$(grep -c '^# with 0.1.22$' "$NOTIFIER/Contents/MacOS/Dactyl")" 1
  eq "which is Dactyl again" "$(info "$WINDOW" CFBundleName) $(info "$WINDOW" CFBundleShortVersionString)" "Dactyl 0.1.22"
  rm -rf "$WINDOW"
  publish 0.9.4
  dactyl update >/dev/null
  eq "a removed app comes back" "$(app --version)" "herdr-app 0.1.22"
  mv "$WINDOW" "$D/ours.app"
  mkdir -p "$WINDOW/Contents"
  publish 0.9.5
  has "another app of that name is left alone" "$(dactyl update || true)" "is another app"
  eq "with nothing changed" "$(recorded version)$(find "$WINDOW" -type f)" 0.9.4
  # not enough to be taken for ours: the identifier, and the note of what was changed without the mark of a build
  mkdir "$WINDOW/Contents/Resources"
  echo '<plist version="1.0"><dict><key>CFBundleIdentifier</key><string>dev.dactyl.app</string></dict></plist>' >"$WINDOW/Contents/Info.plist"
  has "nor one with the same identifier" "$(dactyl update || true)" "is another app"
  touch "$WINDOW/Contents/Resources/CHANGED"
  has "nor one with half of the installer's marks" "$(dactyl update || true)" "is another app"
  eq "it is still there" "$(recorded version)$(find "$WINDOW" -type f | wc -l | tr -d ' ')" 0.9.42
  mkdir -p "$D/other/Applications"
  cp -R "$WINDOW" "$D/other/Applications/"
  run env HOME="$D/other" sh "$HERE/uninstall.sh" >/dev/null || fail "the uninstall stopped at another app"
  eq "and an uninstall leaves it too" "$(find "$D/other/Applications/Dactyl.app" -type f | wc -l | tr -d ' ')" 2
  rm -rf "$WINDOW"
  mv "$D/ours.app" "$WINDOW"

  NO_TEXTS=1 standins 0.1.24 0.1.23
  publish 0.9.6
  has "a window app without those texts is installed, and it says so" "$(dactyl update)" "keeps its maker's name and logo in a few places"
  eq "as Dactyl" "$(app --version) $(info "$WINDOW" CFBundleName) $(info "$WINDOW" CFBundleIdentifier)" "herdr-app 0.1.23 Dactyl dev.dactyl.app"
  hasnt "the note in it does not say they were changed" "$(cat "$WINDOW/Contents/Resources/CHANGED")" "Also changed"
  publish 0.9.7
  hasnt "it is not downloaded again for that" "$(dactyl update)" "downloading the window app"
  standins 0.1.24 0.1.24
  # what stops the change, for macapp.py build only
  mv "$TOOLS/python3" "$TOOLS/python3-real"
  python() { printf '#!/bin/bash\n[ "${3:-}" != build ] || %s\nexec "%s/python3-real" "$@"\n' "$1" "$TOOLS" >"$TOOLS/python3" && chmod +x "$TOOLS/python3"; }
  python 'ulimit -f 8'
  publish 0.9.8
  has "an app that cannot be written stops the update" "$(dactyl update 2>&1 || true)" "cannot make Dactyl.app"
  eq "the one before it stays" "$(recorded version) $(app --version)" "0.9.7 herdr-app 0.1.23"
  python 'rm "${2%/setup/*}/assets/dactyl-80.png"'
  has "a change that fails is said" "$(dactyl update)" "the next install or update tries again"
  eq "with the program as it came" "$(app --version) $(grep -a -c 'Herdr needs herdr-core$' "$WINDOW/Contents/MacOS/Dactyl")" "herdr-app 0.1.24 1"
  rm "$TOOLS/python3"
  mv "$TOOLS/python3-real" "$TOOLS/python3"
  publish 0.9.9
  has "the next update takes it again" "$(dactyl update)" "downloading the window app"
  eq "and changes it" "$(grep -a -c 'Herdr needs herdr-core$' "$WINDOW/Contents/MacOS/Dactyl" || true)" 0
  has "and the note says so" "$(cat "$WINDOW/Contents/Resources/CHANGED")" "Also changed"
  run sh "$A/mods/dactyl-toast/notify-mac.sh" --wait t1 t1 title body >/dev/null
  eq "a notification goes through the notifier" "$(cat "$D/posted")" "post|t1|title|body|$A|t1|"
  # the same script told that it is on macos, on a new home and then again on that home
  mkdir "$D/keys"
  for _ in 1 2; do
    run python3 -c 'import runpy, sys; sys.platform = "darwin"; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")' \
      "$REPO/clients/linux/setup/merge.py" "$REPO/clients/linux" "$D/keys" --own-home >/dev/null
  done
  eq "a mac gets command shortcuts, and Dactyl's own" "$(python3 -c 'import json, sys
k = json.load(open(sys.argv[1]))
print(k["terminal"]["cmd-c"], k["global"]["cmd-,"], k["global"]["ctrl-shift-d"], "ctrl-shift-c" in k["terminal"], k["layout:dactyl"]["cmd-w"])' "$D/keys/keys.json")" \
    "terminal.copy mod.open:dactyl-settings pane.split:right False dactyl-topbar.close"
fi

step "window"
out="$(run "$BIN/dactyl-app")" || { echo "$out"; fail "the window did not start"; }
echo "$out"
app status >"$D/status" || fail "the window does not answer"
eq "it has Dactyl's layout and no errors" "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["layout"], s["errors"])' "$D/status")" "dactyl []"
eq "a herdr-app command was not made" "$(there "$BIN/herdr-app")" no
if [ -z "$MAC" ]; then
  read -r pid sid dirs <"$A/open"
  eq "it is detached from the terminal it was opened in" "$pid" "$sid"
  eq "it looks for its core in Dactyl's files" "$(there "$dirs/hc")" yes
else
  has "a first start shows the welcome screen" "$(cat "$D/status")" dactyl-welcome
  if [ -n "$OUT" ]; then app shot "$OUT/welcome.png" >/dev/null || true; fi
  app do overlay.close >/dev/null
  app do space.new >/dev/null
  pink=0
  for _ in $(seq 20); do
    sleep 1
    app shot "$D/window.png" >/dev/null || continue
    [ -z "$OUT" ] || cp "$D/window.png" "$OUT/"
    sips -Z 320 "$D/window.png" --out "$D/small.png" >/dev/null
    pink="$(python3 -I "$D/pink.py" "$D/small.png")"
    [ "$pink" -lt 10 ] || break
  done
  [ "$pink" -ge 10 ] || fail "the terminal was not drawn (${pink}% of the window)"
  echo "terminal drawn: ${pink}% of the window"

  step "opened as macos opens an app"
  shut() { app do app.quit >/dev/null || true; for _ in $(seq 50); do app status >/dev/null || break; sleep 0.2; done; }
  shut
  # macos starts it without this shell's environment, so the scratch home has to be told
  begin() { open --env HOME="$H" --env DC_SESSION=mt --env SHELL="$D/paint.sh" "$WINDOW"; }
  begin
  for _ in $(seq 60); do app status >/dev/null && break; sleep 1; done
  app status >"$D/status" || { tail -n 40 "$A/app.log" || true; fail "the window does not answer"; }
  eq "it has Dactyl's layout and no errors" "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["layout"], s["errors"])' "$D/status")" "dactyl []"
  app do overlay.close >/dev/null || true
  # its processes, by the program they run
  open_now() { ps -ax -o pid= -o comm= | W="$WINDOW/" awk 'index($0, ENVIRON["W"]) { print $1 }'; }
  pid="$(open_now)"
  eq "it is one process" "$(echo "$pid" | wc -w | tr -d ' ')" 1
  eq "called Dactyl" "$(basename "$(ps -o comm= -p "$pid")")" Dactyl
  asn="$(lsappinfo find pid="$pid")"
  about="$(lsappinfo info -long "$asn" | grep -E '"(CFBundle(Display)?Name|CFBundleIdentifier|LSDisplayName|LSExecutableFileName)"')"
  echo "$about"
  GO_ON=1
  hasnt "launch services does not call it Herdr" "$(echo "$about" | tr '[:upper:]' '[:lower:]')" herdr
  events() { osascript -e "tell application \"System Events\" to $1"; }
  dock="$(events 'tell process "Dock" to get name of every UI element of list 1')"
  has "it is in the dock" "$dock" Dactyl
  hasnt "and not as Herdr" "$dock" Herdr
  menus="$(events "tell (first process whose unix id is $pid) to get name of every menu item of menu 1 of every menu bar item of menu bar 1" || true)
$(events "tell (first process whose unix id is $pid) to get {name of every menu bar item of menu bar 1, name of every window}" || true)"
  echo "$menus"
  has "its menus can be read" "$menus" "Hide Others"
  # the menu bar's items and the windows' titles, not what is drawn in a window
  hasnt "no menu or window title says Herdr" "$menus" Herdr
  if [ -n "$OUT" ]; then
    screencapture -x "$OUT/opened.png" || true
    for menu in Dactyl Help; do
      # an open menu holds the script that clicked it
      events "tell (first process whose unix id is $pid) to click menu bar item \"$menu\" of menu bar 1" >/dev/null 2>&1 &
      sleep 2
      screencapture -x "$OUT/menu-$menu.png" || true
      events 'key code 53' || true
      wait $! || true
    done
  fi
  begin
  sleep 3
  eq "opening it again starts no second one" "$(open_now)" "$pid"

  step "a click on a notification"
  first="$(app do space.new | python3 -c 'import json, sys; print(json.load(sys.stdin)["terminal"])')" || fail "a new space has no terminal"
  app do space.new >/dev/null || true
  focused() { app status | python3 -c 'import json, sys; print(json.load(sys.stdin)["space"])'; }
  other="$(focused)"
  front() { events 'get unix id of first process whose frontmost is true'; }
  open -a TextEdit
  sleep 3
  [ "$(front)" != "$pid" ] || echo "TextEdit did not come to the front"
  run "$NOTIFIER/Contents/MacOS/Dactyl" focus "$A" "$first" || fail "the click's handler ended with $?"
  sleep 2
  eq "the window is in front" "$(front)" "$pid"
  echo "space: $other, then $(focused)"
  eq "the terminal that sent it is focused" "$([ "$(focused)" != "$other" ] && echo yes || echo no)" yes
  eq "a terminal that is gone is an error" "$(run "$NOTIFIER/Contents/MacOS/Dactyl" focus "$A" t999 >/dev/null && echo yes || echo no)" no
  osascript -e 'tell application "TextEdit" to quit' || true
  GO_ON=""
fi

step "uninstall"
has "it stops while the window is open" "$(run sh "$SHARE/uninstall.sh" --all --yes || true)" "the Dactyl window is open"
app do app.quit >/dev/null || true
for _ in $(seq 50); do app status >/dev/null || break; sleep 0.2; done
out="$(run sh "$SHARE/uninstall.sh" --all --yes)" || { echo "$out"; fail "the uninstall stopped"; }
echo "$out"
if [ -n "$MAC" ]; then
  eq "launchd has no file or job of it" "$(there "$agent")$(launchctl print "$job" >/dev/null 2>&1 && echo yes)" no
fi
eq "claude code's settings are as before" "$(cat "$H/.claude/settings.json")" "$(cat "$D/claude.before")"
# macos keeps its own notes about an app in Library
left="$(cd "$H" && find . ! -type d ! -path './.config/dactyl-core/*' ! -path './.local/state/dactyl-core/*' ! -path './.claude/settings.json' ! -path './Library/*')"
eq "nothing else is left" "$left" ""
eq "and Applications is gone when it is empty" "$(there "$H/Applications")" no
for _ in $(seq 50); do [ -z "$(mine)" ] && break; sleep 0.2; done
eq "and nothing is running" "$(mine)" ""

[ -z "$FAILED" ] || { echo; echo "some failed, see above"; exit 1; }
echo
echo "passed $PASS"
