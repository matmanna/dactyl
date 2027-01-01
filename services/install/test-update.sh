#!/usr/bin/env bash
# installs and updates Dactyl in a scratch HOME from a local server, with stand-ins for dactyl-core and the window app
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
D="$(mktemp -d)"
SITE="$D/site/releases"
H="$D/home"
SHARE="$H/.local/share/dactyl"
case "$(uname -m)" in aarch64 | arm64) TARGET=linux-aarch64 ;; *) TARGET=linux-x86_64 ;; esac
PASS=0
FAIL=0
SERVER=""
finish() {
  [ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null || true
  rm -rf "$D"
}
trap finish EXIT

eq() { if [ "$2" = "$3" ]; then PASS=$((PASS + 1)); else FAIL=$((FAIL + 1)); echo "FAIL: $1: got '$2', want '$3'"; fi; }
has() { case "$2" in *"$3"*) PASS=$((PASS + 1)) ;; *) FAIL=$((FAIL + 1)); echo "FAIL: $1: '$3' not in '$2'" ;; esac; }

mkdir -p "$SITE" "$H/bin" "$D/run"
printf '#!/bin/sh\nexit 0\n' >"$H/bin/systemctl"
chmod +x "$H/bin/systemctl"
ssh-keygen -q -t ed25519 -N '' -C '' -f "$D/key"
KEY="$(cut -d' ' -f2 "$D/key.pub")"
REAL="$(cut -d' ' -f3 "$HERE/release-key.pub")"
eq "install.sh has the release key" "$(grep -c "$REAL" "$HERE/install.sh")" 1
eq "update.py has the release key" "$(grep -c "$REAL" "$REPO/clients/linux/setup/update.py")" 1
for name in install update; do
  eq "$name.ps1 has the release key" "$(grep -c "$REAL" "$HERE/$name.ps1")" 1
done
# windows powershell reads a script without a byte order mark in the machine's own code page
eq "the windows scripts are ascii" "$(LC_ALL=C grep -l '[^ -~]' "$HERE"/*.ps1 "$REPO/clients/linux/setup/merge.ps1" || true)" ""

for name in Read-Version Compare-Version Assert-Signature; do
  one() { sed -n "/^function $name(/,/^}/p" "$HERE/$1.ps1"; }
  has "update.ps1 has $name" "$(one update)" "return"
  eq "install.ps1 and update.ps1 have the same $name" "$(one install)" "$(one update)"
done

launcher="$(sed -n '/\$launcher = @"/,/^"@/p' "$HERE/install.ps1")"
has "the windows launcher finds the window app through the profile" "$launcher" '"%LOCALAPPDATA%\Programs\dactyl\app\herdr-app.exe"'
case "$launcher" in *'$share'* | *'$appHome'* | *'$coreExe'*) paths=yes ;; *) paths=no ;; esac
eq "the windows launcher has no profile path written into it" "$paths" no

PORT="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
URL="http://127.0.0.1:$PORT/releases"

sign() {
  (cd "$SITE" && rm -f SHA256SUMS SHA256SUMS.sig && find . -type f | sed 's#^\./##' | LC_ALL=C sort | xargs sha256sum >"$D/sums" \
    && mv "$D/sums" SHA256SUMS && ssh-keygen -Y sign -q -f "$D/key" -n dactyl-release SHA256SUMS)
}

# release <dactyl version> <core version> <app version>
release() {
  local w="$D/work"
  rm -rf "$w" "$SITE"
  mkdir -p "$w/core" "$w/app" "$w/client" "$SITE"/{core,app,client}
  cat >"$w/core/dactyl-core" <<EOF
#!/bin/sh
case "\$1" in
  --version) echo "dcore $2" ;;
  update)
    # as the real one does without --force
    new=\$("\$3" --version)
    [ "\$(printf '%s\n' "\$new" "dcore $2" | sort -V | tail -n 1)" = "\$new" ] || { echo "\$new is older" >&2; exit 1; }
    echo "\$0" >>"$D/core-updates"; cp "\$3" "\$0.new" && mv "\$0.new" "\$0" ;;
esac
EOF
  printf '#!/bin/sh\necho "herdr-app %s"\n' "$3" >"$w/app/herdr-app"
  # the texts of the real program that the installer changes, unless a test leaves them out
  [ -n "${NO_TEXTS:-}" ] || python3 -I - "$REPO/clients/linux/setup" "$TARGET" "$w/names.json" >>"$w/app/herdr-app" <<'EOF'
import hashlib, json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import names
body = b"exit\n"
# some texts are part of longer ones
for old, _, times in sorted(names.texts(sys.argv[2]), key=lambda t: -len(t[0])):
    body += (old + b"\n") * (times - body.count(old))
# the maker's logo is not in this repository, so a stand-in for each picture goes into the program and the table
table = names.table()
for n, entry in enumerate(table["pictures"]):
    old = (names.PNG + b"logo %d " % n).ljust(entry["size"], b".")
    entry["old"] = hashlib.sha256(old).hexdigest()
    body += old + b"\n"
with open(sys.argv[3], "w") as f:
    json.dump(table, f)
sys.stdout.buffer.write(body)
EOF
  chmod +x "$w/core/dactyl-core" "$w/app/herdr-app"
  (cd "$REPO" && git ls-files -co --exclude-standard clients/linux agents compat services/bridge/dactyl-mcp.py LICENSE | tar -cf - -T -) | tar -xf - -C "$w/client"
  [ ! -f "$w/names.json" ] || cp "$w/names.json" "$w/client/clients/linux/setup/names.json"
  sed -i "s#$REAL#$KEY#" "$w/client/clients/linux/setup/update.py"
  tar -C "$w/core" -czf "$SITE/core/core.tar.gz" dactyl-core
  tar -C "$w/app" -cJf "$SITE/app/app.tar.xz" herdr-app
  tar -C "$w/client" -czf "$SITE/client/client.tar.gz" .
  sum() { sha256sum "$1" | cut -d' ' -f1; }
  printf '{"version": "%s", "targets": {"%s": {"url": "%s", "sha256": "%s"}}}' "$2" "$TARGET" "$URL/core/core.tar.gz" "$(sum "$SITE/core/core.tar.gz")" >"$SITE/core/latest.json"
  printf '{"version": "%s", "targets": {"%s": {"url": "%s", "sha256": "%s"}}}' "$3" "$TARGET" "$URL/app/app.tar.xz" "$(sum "$SITE/app/app.tar.xz")" >"$SITE/app/beta.json"
  printf '{"version": "%s", "url": "%s", "sha256": "%s"}' "$1" "$URL/client/client.tar.gz" "$(sum "$SITE/client/client.tar.gz")" >"$SITE/client/beta.json"
  cp "$REPO/core/distribution/install.sh" "$SITE/core/install.sh"
  cp "$HERE/uninstall.sh" "$SITE/"
  sed "s#$REAL#$KEY#" "$HERE/install.sh" >"$SITE/install.sh"
  sign
}

run() {
  env -i HOME="$H" PATH="$H/bin:/usr/bin:/bin" TMPDIR="${TMPDIR:-/tmp}" DC_SESSION=update-test \
    XDG_RUNTIME_DIR="$D/run" XDG_STATE_HOME="$H/state" DACTYL_RELEASES_URL="$URL" "$@" 2>&1
}
dactyl() { run "$H/.local/bin/dactyl" "$@"; }
version() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$SHARE/release.json"; }
updates() { if [ -f "$D/core-updates" ]; then wc -l <"$D/core-updates" | tr -d ' '; else echo 0; fi; }

release 0.1.0-beta.1 0.1.23 0.1.21
(cd "$D/site" && exec python3 -m http.server "$PORT" --bind 127.0.0.1) >/dev/null 2>&1 &
SERVER=$!
for _ in $(seq 50); do curl -fs "$URL/install.sh" -o /dev/null && break; sleep 0.1; done

# cut <script> <argument>...: runs the first part of a script from a pipe, for many lengths. curl and python3 only leave a mark
mkdir -p "$D/cut/bin" "$D/cut/home/.local/share/dactyl" "$D/cut/tmp"
echo kept >"$D/cut/home/.local/share/dactyl/file"
for tool in curl python3 mktemp rm; do printf '#!/bin/sh\necho %s >>"%s"\n' "$tool" "$D/cut/ran" >"$D/cut/bin/$tool"; done
chmod +x "$D/cut/bin"/*
cut_run() {
  env -i HOME="$D/cut/home" PATH="$D/cut/bin:/usr/bin:/bin" TMPDIR="$D/cut/tmp" XDG_RUNTIME_DIR="$D/run" \
    DC_SESSION=cut-test DACTYL_RELEASES_URL="$URL" DACTYL_SYSTEM_SHARE="$D/none" sh >/dev/null 2>&1
}
for name in install uninstall; do
  eq "$name.sh calls main on its last line" "$(tail -n 1 "$HERE/$name.sh")" 'main "$@"'
  size=$(($(wc -c <"$HERE/$name.sh") - 11))
  for at in $(seq 1 211 "$size") $((size - 3)) $((size - 2)) $((size - 1)) "$size"; do
    head -c "$at" "$HERE/$name.sh" | cut_run || true
  done
  eq "a part of $name.sh runs no command" "$([ ! -e "$D/cut/ran" ] || sort -u "$D/cut/ran")" ""
  eq "a part of $name.sh changes no file" "$(cd "$D/cut" && find home tmp -type f)" "home/.local/share/dactyl/file"
  cut_run <"$HERE/$name.sh" || true
  eq "all of $name.sh runs from a pipe" "$([ -e "$D/cut/ran" ] && echo ran)" ran
  rm -f "$D/cut/ran"
done

# files with the names of python modules in the folder it is run from
mkdir "$D/elsewhere"
for module in json os; do echo "open('$D/loaded', 'w')" >"$D/elsewhere/$module.py"; done
out="$(cd "$D/elsewhere" && run sh "$SITE/install.sh")" || { echo "$out"; exit 1; }
eq "python files in the current folder are not loaded" "$([ -e "$D/loaded" ] && echo loaded)" ""
has "install says how to update" "$out" "dactyl update"
has "a first install asks for a star" "$out" "Maybe leave a star on github.com/matmanna/dactyl?"
eq "installed version is recorded" "$(version)" 0.1.0-beta.1
eq "the maker's name is out of the window app's texts" "$(grep -ac "Herdr" "$SHARE/app/herdr-app")" 0
eq "and Dactyl's is in" "$(grep -aq "Dactyl has no server" "$SHARE/app/herdr-app" && echo yes)" yes
eq "its logos are out" "$(grep -ac "logo [0-9] \.\." "$SHARE/app/herdr-app")" 0
eq "and Dactyl's icons are in" "$(python3 - "$SHARE/app/herdr-app" "$REPO/clients/linux/assets" <<'EOF'
import sys
program = open(sys.argv[1], "rb").read()
print([program.count(open(f"{sys.argv[2]}/{n}", "rb").read()[:-12]) for n in ("dactyl.png", "dactyl-80.png")])
EOF
)" "[1, 1]"
has "a note beside it says what was changed" "$(cat "$SHARE/app/CHANGED")" "is a changed copy, made by Dactyl"
rm "$H/.local/bin/dactyl-core"
run sh "$SITE/install.sh" >/dev/null || true
eq "installing again brings a deleted dactyl-core back" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.23"
eq "--installed" "$(dactyl update --installed)" 0.1.0-beta.1
entry=$H/.local/share/applications/dactyl.desktop
has "the launcher entry takes a folder" "$(cat "$entry")" "Exec=$H/.local/bin/dactyl-app %f"
has "and has actions" "$(cat "$entry")" "Exec=$H/.local/bin/dactyl-app --new-session"
cp "$entry" "$D/entry"
sed -i -e 's/ %f$//' -e '/^Actions=/,$d' "$entry"
has "nothing newer" "$(dactyl update)" "is the latest"
CLI="$SHARE/client/compat/rex-cli"
eq "the commands start the cached cli" "$(readlink "$H/.local/bin/dactyl") $(readlink "$H/.local/bin/rex")" "$CLI/dactyl $CLI/dactyl"
has "dactyl apps add names the installed mcp server" "$(dactyl apps add probe)" "python3 $SHARE/client/services/bridge/dactyl-mcp.py"
# as an install from before the dactyl file left them
ln -sfn "$CLI/rex" "$H/.local/bin/dactyl"
ln -sfn "$CLI/rex" "$H/.local/bin/rex"

release 0.1.0-beta.2 0.1.23 0.1.21
has "--check finds it" "$(dactyl update --check)" "0.1.0-beta.2 is available"
has "--check --json" "$(dactyl update --check --json)" '"available": true'
eq "--check changes nothing" "$(version)" 0.1.0-beta.1

echo x >>"$SITE/SHA256SUMS"
has "a bad signature is refused" "$(dactyl update || true)" "signature does not verify"
has "the installer refuses it too" "$(run sh "$SITE/install.sh" || true)" "signature does not verify"
sign
echo x >>"$SITE/install.sh"
has "a changed installer is refused" "$(dactyl update || true)" "does not match"
release 0.1.0-beta.2 0.1.24 0.1.22
echo >>"$SITE/client/beta.json"
has "the installer refuses a changed file" "$(run sh "$SITE/install.sh" || true)" "client/beta.json does not match the signed checksum list"
sign
cp "$SITE/client/client.tar.gz" "$D/client.tar.gz"
cp "$SITE/core/core.tar.gz" "$SITE/client/client.tar.gz"
out="$(dactyl update || true)"
has "changed files are refused" "$out" "the download of Dactyl's files does not match its checksum"
has "and the update says it stopped" "$out" "did not finish"
cp "$D/client.tar.gz" "$SITE/client/client.tar.gz"
tar -C "$D/work/app" -cJf "$SITE/app/app.tar.xz" --mtime=2020-01-01 herdr-app
has "a changed window app is refused" "$(dactyl update || true)" "the window app download does not match its checksum"
eq "a refused update keeps the old core" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.23"
eq "a refused update keeps the old app" "$("$SHARE/app/herdr-app")" "herdr-app 0.1.21"
eq "a refused update keeps the old version" "$(version)" 0.1.0-beta.1

release 0.1.0-beta.2 0.1.23 0.1.21
before="$(updates)"
python3 - "$SHARE/release.json" "$SITE" "$TARGET" <<'EOF'
import json, sys
path, site, target = sys.argv[1:]
d = json.load(open(path))
d["core_sha256"] = json.load(open(site + "/core/latest.json"))["targets"][target]["sha256"]
d["app_sha256"] = json.load(open(site + "/app/beta.json"))["targets"][target]["sha256"]
json.dump(d, open(path, "w"))
EOF
out="$(dactyl update)"
has "update finishes" "$out" "updated from 0.1.0-beta.1"
eq "an older launcher entry gets the actions" "$(cat "$entry")" "$(cat "$D/entry")"
sed -i -e 's/^Name=Dactyl$/Name=Mine/' -e '/^Actions=/,$d' "$entry"
eq "the new version is recorded" "$(version)" 0.1.0-beta.2
eq "an unchanged core is not restarted" "$(updates)" "$before"
case "$out" in *"downloading the window app"*) app=yes ;; *) app=no ;; esac
eq "an unchanged window app is not downloaded" "$app" no
case "$out" in *"leave a star"*) star=yes ;; *) star=no ;; esac
eq "an update does not ask for a star" "$star" no

release 0.1.0 0.1.24 0.1.22
out="$(dactyl update)"
has "a final release follows a beta" "$out" "updated from 0.1.0-beta.2"
has "a launcher entry the person changed is left alone" "$(cat "$entry")" "Name=Mine"
eq "with no actions added" "$(grep -c Actions "$entry")" 0
has "this update downloads the window app" "$out" "downloading the window app"
case "$out" in *"leave a star"*) star=yes ;; *) star=no ;; esac
eq "and still does not ask for a star" "$star" no
eq "an update moves older links" "$(readlink "$H/.local/bin/dactyl") $(readlink "$H/.local/bin/rex")" "$CLI/dactyl $CLI/dactyl"
eq "a changed core is updated" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.24"
eq "through its own updater, once" "$(updates)" "$((before + 1))"
eq "a changed window app is replaced" "$("$SHARE/app/herdr-app")" "herdr-app 0.1.22"
sed -i 's/"names_sha256": "[0-9a-f]*"/"names_sha256": "older"/' "$SHARE/release.json"
has "a new table of texts takes the window app again" "$(run sh "$SITE/install.sh")" "downloading the window app"
case "$(run sh "$SITE/install.sh")" in *"downloading the window app"*) app=yes ;; *) app=no ;; esac
eq "once" "$app" no
# the change runs out of room on the disk, for real: a limit on the size of a file
printf '#!/bin/sh\ncase "$*" in *" apply "*) ulimit -f 8 ;; esac\nexec /usr/bin/python3 "$@"\n' >"$H/bin/python3"
chmod +x "$H/bin/python3"
release 0.1.0 0.1.24 0.1.23
has "a change that cannot be written is said" "$(run sh "$SITE/install.sh")" "the next install or update tries again: OSError"
eq "the program is as it came" "$(grep -aq "Herdr needs herdr-core" "$SHARE/app/herdr-app" && "$SHARE/app/herdr-app")" "herdr-app 0.1.23"
eq "with no half-written copy or note" "$(ls "$SHARE/app")" herdr-app
printf '#!/bin/sh\ncase "$*" in *" apply "*) for note; do :; done; mkdir "$note" ;; esac\nexec /usr/bin/python3 "$@"\n' >"$H/bin/python3"
has "a note that cannot be written is said" "$(run sh "$SITE/install.sh")" "the next install or update tries again: IsADirectoryError"
eq "and the program is as it came" "$(grep -aq "Herdr needs herdr-core" "$SHARE/app/herdr-app" && "$SHARE/app/herdr-app")" "herdr-app 0.1.23"
rm "$H/bin/python3"
has "the next install takes it again" "$(run sh "$SITE/install.sh")" "downloading the window app"
eq "and changes it" "$(grep -aq "Dactyl has no server" "$SHARE/app/herdr-app" && echo yes)" yes
NO_TEXTS=1 release 0.1.0 0.1.24 0.1.24
has "a window app without those texts is installed, and it says so" "$(run sh "$SITE/install.sh")" "keeps its maker's name and logo in a few places"
eq "as it came" "$("$SHARE/app/herdr-app")" "herdr-app 0.1.24"
case "$(run sh "$SITE/install.sh")" in *"downloading the window app"*) app=yes ;; *) app=no ;; esac
eq "and is not downloaded again for that" "$app" no

release 0.1.0-beta.9 0.1.23 0.1.21
has "never to an older version" "$(dactyl update)" "0.1.0 is the latest"
state() { (cd "$SHARE" && find . -type f -exec sha256sum {} + | LC_ALL=C sort | sha256sum; run "$H/.local/bin/dactyl-core" --version); }
before="$(state)"
has "the installer stops before an older release" "$(run sh "$SITE/install.sh" || true)" "0.1.0-beta.9, which is older. nothing was changed"
eq "and changes nothing" "$(state)" "$before"
out="$(run env DACTYL_ALLOW_OLDER=1 sh "$SITE/install.sh")"
has "unless it is allowed" "$out" "updated from 0.1.0"
eq "then the older version is recorded" "$(version)" 0.1.0-beta.9
eq "with its window app" "$("$SHARE/app/herdr-app")" "herdr-app 0.1.21"
has "and the newer core is kept" "$out" "kept dcore 0.1.24"
eq "as it was" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.24"
has "the same version installs again" "$(run sh "$SITE/install.sh")" "updated from 0.1.0-beta.9"
release 0.1.0-beta.10 0.1.24 0.1.22
has "beta.10 comes after beta.9" "$(run sh "$SITE/install.sh")" "updated from 0.1.0-beta.9"
release 0.0.9 0.1.24 0.1.22
echo '{' >"$SHARE/release.json"
has "an unreadable record does not stop an install" "$(run sh "$SITE/install.sh")" "installed. open Dactyl"
echo '{"version": "local"}' >"$SHARE/release.json"
has "nor does one with no usable version" "$(run sh "$SITE/install.sh")" "updated from local"
rm "$SHARE/release.json"
has "nor does a missing one" "$(run sh "$SITE/install.sh")" "installed. open Dactyl"
release 0.1.0 0.1.24 0.1.22
has "a newer release installs without the variable" "$(run sh "$SITE/install.sh")" "updated from 0.0.9"
release 0.1.0-beta.9 0.1.23 0.1.21

# a release host that answers one question two ways
cat >"$H/bin/curl" <<EOF
#!/bin/sh
url= out= prev=
for a do
  case \$a in http://*) url=\$a ;; esac
  [ "\$prev" = -o ] && out=\$a
  prev=\$a
done
case "\$url \$out" in
  */client/beta.json\\ *) [ ! -f "$D/lie" ] || { mv "$D/lie" "\$out"; exit 0; } ;;
  */core/latest.json\\ */manifest.json) [ ! -f "$D/evil.json" ] || { cp "$D/evil.json" "\$out"; exit 0; } ;;
esac
exec /usr/bin/curl "\$@"
EOF
chmod +x "$H/bin/curl"

printf '{"version": "9.9.9", "url": "x", "sha256": "x"}' >"$D/lie"
has "a replayed older release is refused" "$(dactyl update || true)" "older"
eq "and the installed version stays" "$(version)" 0.1.0
eq "and so does the core" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.24"

release 0.3.0 0.1.25 0.1.22
mkdir "$D/evil"
printf '#!/bin/sh\ncase "$1" in --version) echo "dcore 6.6.6" ;; update) cp "$3" "$0.new" && mv "$0.new" "$0" ;; esac\n' >"$D/evil/dactyl-core"
chmod +x "$D/evil/dactyl-core"
tar -C "$D/evil" -czf "$SITE/core/evil.tar.gz" dactyl-core
printf '{"version": "6.6.6", "targets": {"%s": {"url": "%s", "sha256": "%s"}}}' "$TARGET" "$URL/core/evil.tar.gz" "$(sha256sum "$SITE/core/evil.tar.gz" | cut -d' ' -f1)" >"$D/evil.json"
dactyl update >/dev/null || true
eq "the core comes from the signed list" "$(run "$H/.local/bin/dactyl-core" --version)" "dcore 0.1.25"
rm "$D/evil.json" "$H/bin/curl"

mkdir "$D/nokeygen"
for tool in /usr/bin/*; do
  [ "${tool##*/}" = ssh-keygen ] || ln -s "$tool" "$D/nokeygen/"
done
release 0.4.0 0.1.25 0.1.22
without() { run env PATH="$H/bin:$D/nokeygen" "$@"; }
has "no update without ssh-keygen" "$(without "$H/.local/bin/dactyl" update || true)" "needs ssh-keygen"
has "no install without ssh-keygen" "$(without sh "$SITE/install.sh" || true)" "needs ssh-keygen"
eq "nothing changed without ssh-keygen" "$(version)" 0.3.0
has "unless the check is turned off" "$(without env DACTYL_UNSIGNED=1 "$H/.local/bin/dactyl" update || true)" "updated from 0.3.0"

has "a source checkout is refused" "$(run "$REPO/compat/rex-cli/rex" update || true)" "runs from source"

mkdir -p "$D/sys/share/dactyl"
cp -R "$D/work/client" "$D/sys/share/dactyl/client"
echo "dactyl-bin 0" >"$D/sys/share/dactyl/package"
has "a pacman copy is not updated" "$(run "$D/sys/share/dactyl/client/compat/rex-cli/rex" update || true)" "pacman owns"
has "a pacman copy says its kind" "$(run "$D/sys/share/dactyl/client/compat/rex-cli/rex" update --installed --json)" '"kind": "package"'
has "a pacman install is not uninstalled" "$(run env HOME="$D/empty" DACTYL_SYSTEM_SHARE="$D/sys/share/dactyl" sh "$HERE/uninstall.sh" || true)" "pacman owns"
for owner in apt dnf; do
  echo "$owner 0" >"$D/sys/share/dactyl/package"
  has "a $owner copy is not updated" "$(run "$D/sys/share/dactyl/client/compat/rex-cli/rex" update || true)" "$owner owns"
  has "a $owner install is not uninstalled" "$(run env HOME="$D/empty" DACTYL_SYSTEM_SHARE="$D/sys/share/dactyl" sh "$HERE/uninstall.sh" || true)" "sudo $owner remove"
done
# the stand-in app answers status, which reads as an open window
printf '#!/bin/sh\nexit 1\n' >"$SHARE/app/herdr-app"
has "a curl install beside the package still uninstalls" "$(run env DACTYL_SYSTEM_SHARE="$D/sys/share/dactyl" sh "$HERE/uninstall.sh")" "removed $SHARE"

printf '#!/bin/sh\necho 32\n' >"$H/bin/getconf"
chmod +x "$H/bin/getconf"
has "a 32-bit system is refused" "$(run sh "$SITE/install.sh" || true)" "32-bit system on a 64-bit kernel"
rm "$H/bin/getconf"
printf '#!/bin/sh\ncase "$1" in -s) echo Linux ;; *) echo armv7l ;; esac\n' >"$H/bin/uname"
chmod +x "$H/bin/uname"
has "32-bit arm is refused" "$(run sh "$SITE/install.sh" || true)" "no build for 32-bit arm (armv7l)"
rm "$H/bin/uname"

echo "passed $PASS, failed $FAIL"
[ "$FAIL" -eq 0 ]
