#!/bin/sh
# Installs Dactyl on linux: dactyl-core, the window app, and Dactyl's files for it.
#
#   curl -fsSL https://get.dactyl.fly | sh
#
# DACTYL_RELEASES_URL points at another release host. DACTYL_CHANNEL picks beta (default) or stable.
set -eu

releases=${DACTYL_RELEASES_URL:-https://get.dactyl.fly/releases}
channel=${DACTYL_CHANNEL:-beta}
share=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl
bin=$HOME/.local/bin

say() { printf '%s\n' "$*"; }
fail() { say "dactyl: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "needs $1"; }
need curl
need tar
need xz
need python3
need bash

[ "$(uname -s)" = Linux ] || fail "linux only for now"
[ "$(uname -m)" = x86_64 ] || fail "no build for $(uname -m) yet"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}
field() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2"; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# fetch <part> <archive name>: reads <part>/<channel>.json, downloads its file, checks the sha256
fetch() {
  curl -fsSL "$releases/$1/$channel.json" -o "$tmp/$1.json" || fail "no $channel release of the $1 files at $releases"
  curl -fsSL "$(field "$tmp/$1.json" url)" -o "$tmp/$2" || fail "cannot download the $1 files"
  [ "$(sha256 "$tmp/$2")" = "$(field "$tmp/$1.json" sha256)" ] || fail "the $1 download does not match its checksum"
}
# unpack <archive name> <folder>: replaces the folder only once the archive has unpacked
unpack() {
  rm -rf "$2.new"
  mkdir -p "$2.new"
  tar -xf "$tmp/$1" -C "$2.new"
  rm -rf "$2"
  mv "$2.new" "$2"
}

curl -fsSL "$releases/core/install.sh" -o "$tmp/core-install.sh" || fail "cannot download the dactyl-core installer"
DACTYL_RELEASES_URL=$releases sh "$tmp/core-install.sh"

say "downloading the window app (24 MB)"
fetch app app.tar.xz
unpack app.tar.xz "$share/app"
"$share/app/herdr-app" --version >/dev/null 2>&1 || fail "the window app does not run on this machine"

fetch client client.tar.gz
unpack client.tar.gz "$share/client"
say "dactyl $(field "$tmp/client.json" version), window app $(field "$tmp/app.json" version)"

# the window app is used from its own folder: a herdr-app already on this machine is left alone
PATH="$share/app:$bin:$PATH" bash "$share/client/clients/linux/setup/install.sh" --no-switch

mkdir -p "$bin"
cat > "$bin/dactyl-app" <<EOF
#!/bin/sh
PATH="$share/app:$bin:\$PATH" exec "$share/client/clients/linux/setup/run-dactyl.sh" "\$@"
EOF
chmod 755 "$bin/dactyl-app"

apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
if [ ! -e "$apps/dactyl.desktop" ]; then
  mkdir -p "$apps"
  cat > "$apps/dactyl.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Dactyl
GenericName=Terminal for coding agents
Exec=$bin/dactyl-app
Icon=$share/client/clients/linux/assets/dactyl.png
Terminal=false
Categories=Development;System;TerminalEmulator;
StartupWMClass=Dactyl
EOF
fi

say "installed. open Dactyl from the app menu, or run: $bin/dactyl-app"
