#!/bin/sh
# Installs Dactyl on linux: dactyl-core, the window app, and Dactyl's files for it.
#
#   curl -fsSL https://get.dactyl.fly | sh
#
# DACTYL_RELEASES_URL points at another release host. DACTYL_CHANNEL picks beta (default) or stable.
# DACTYL_UNSIGNED=1 skips the signature check, for a release host of your own.
set -eu

releases=${DACTYL_RELEASES_URL:-https://get.dactyl.fly/releases}
releases=${releases%/}
channel=${DACTYL_CHANNEL:-beta}
share=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl
bin=$HOME/.local/bin
signer='dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc'

say() { printf '%s\n' "$*"; }
fail() { say "dactyl: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "needs $1"; }
need curl
need tar
need xz
need python3
need bash

[ "$(uname -s)" = Linux ] || fail "linux only for now"
case "$(uname -m)" in
  x86_64 | amd64) target=linux-x86_64 ;;
  aarch64 | arm64) target=linux-aarch64 ;;
  *) fail "no build for $(uname -m) yet" ;;
esac

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}
# field <json file> <key>...: one value, by path
field() { python3 -c 'import json,sys
v = json.load(open(sys.argv[1]))
for k in sys.argv[2:]: v = v[k]
print(v)' "$@"; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# every file below is checked against SHA256SUMS, and SHA256SUMS against the release key
if [ "${DACTYL_UNSIGNED:-}" = 1 ]; then
  say "signature check skipped (DACTYL_UNSIGNED=1)"
else
  curl -fsSL "$releases/SHA256SUMS" -o "$tmp/SHA256SUMS" || fail "cannot download the checksum list from $releases"
  curl -fsSL "$releases/SHA256SUMS.sig" -o "$tmp/SHA256SUMS.sig" || fail "this release is not signed"
  if command -v ssh-keygen >/dev/null 2>&1; then
    say "$signer" > "$tmp/signers"
    ssh-keygen -Y verify -q -f "$tmp/signers" -I dactyl-release -n dactyl-release -s "$tmp/SHA256SUMS.sig" < "$tmp/SHA256SUMS" \
      || fail "the release signature does not verify"
  else
    say "ssh-keygen not found: the release signature was not checked"
  fi
fi
# get <path> <file name>: downloads releases/<path>, and checks it when a checksum list is in use
get() {
  curl -fsSL "$releases/$1" -o "$tmp/$2" || fail "cannot download $releases/$1"
  [ -f "$tmp/SHA256SUMS" ] || return 0
  want=$(awk -v p="$1" '$2 == p { print $1 }' "$tmp/SHA256SUMS")
  [ -n "$want" ] && [ "$(sha256 "$tmp/$2")" = "$want" ] || fail "$1 does not match the signed checksum list"
}
# unpack <archive name> <folder>: replaces the folder only once the archive has unpacked
unpack() {
  rm -rf "$2.new"
  mkdir -p "$2.new"
  tar -xf "$tmp/$1" -C "$2.new"
  rm -rf "$2"
  mv "$2.new" "$2"
}

get core/latest.json core.json
field "$tmp/core.json" targets "$target" url >/dev/null 2>&1 || fail "no dactyl-core build for $target in this release"
get core/install.sh core-install.sh
DACTYL_RELEASES_URL=$releases sh "$tmp/core-install.sh"

get "app/$channel.json" app.json
field "$tmp/app.json" targets "$target" url >/dev/null 2>&1 || fail "no window app for $target in this release"
say "downloading the window app (24 MB)"
curl -fsSL "$(field "$tmp/app.json" targets "$target" url)" -o "$tmp/app.tar.xz" || fail "cannot download the window app"
[ "$(sha256 "$tmp/app.tar.xz")" = "$(field "$tmp/app.json" targets "$target" sha256)" ] || fail "the window app download does not match its checksum"
unpack app.tar.xz "$share/app"
"$share/app/herdr-app" --version >/dev/null 2>&1 || fail "the window app does not run on this machine"

get "client/$channel.json" client.json
curl -fsSL "$(field "$tmp/client.json" url)" -o "$tmp/client.tar.gz" || fail "cannot download Dactyl's files"
[ "$(sha256 "$tmp/client.tar.gz")" = "$(field "$tmp/client.json" sha256)" ] || fail "the download of Dactyl's files does not match its checksum"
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

get uninstall.sh uninstall.sh
cp "$tmp/uninstall.sh" "$share/uninstall.sh"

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

# the window app draws with vulkan and has no other renderer
found=
for icd in /usr/share/vulkan/icd.d/*.json /etc/vulkan/icd.d/*.json; do [ -e "$icd" ] && found=1; done
[ -n "$found" ] || say "no vulkan driver found on this machine: the window may not start until one is installed (mesa's vulkan drivers, or your gpu vendor's)"

say "installed. open Dactyl from the app menu, or run: $bin/dactyl-app"
say "to remove it: sh $share/uninstall.sh"
