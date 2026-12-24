#!/bin/sh
# Installs dactyl-core (dcore), or updates it:
#
#   DACTYL_RELEASES_URL=... sh install.sh
#
# Into ~/.local/bin/dactyl-core, with `dcore` beside it only if no `dcore` exists
# (some window managers ship one). A dcore that is already there is swapped
# the planned way (dcore update --from): running terminals keep running. One
# from a package manager is left to it. DC_VERSION=0.2.0 picks a version;
# DACTYL_RELEASES_URL points elsewhere (tests).
set -eu

# Dactyl's own release host: this must never fetch herdr-core.
releases=${DACTYL_RELEASES_URL:-https://get.dactyl.fly/releases}
releases=${releases%/}
bin=${DC_INSTALL_DIR:-$HOME/.local/bin}

say() { printf '%s\n' "$*"; }
fail() { say "dcore: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "needs $1"; }
need curl
need tar

case "$(uname -s)" in
  Linux) os=linux ;;
  Darwin) os=macos ;;
  *) fail "dcore runs on Linux and macOS for now" ;;
esac
case "$(uname -m)" in
  x86_64 | amd64) arch=x86_64 ;;
  arm64 | aarch64) arch=aarch64 ;;
  *) fail "no build for $(uname -m)" ;;
esac
target="$os-$arch"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp" "$bin/dactyl-core.staged"' EXIT

manifest="$releases/core/latest.json"
[ -n "${DC_VERSION:-}" ] && manifest="$releases/core/$DC_VERSION/manifest.json"
# Dactyl's installer hands over the list it checked against the release signature
if [ -n "${DC_MANIFEST:-}" ]; then
  manifest=$DC_MANIFEST
  cp "$manifest" "$tmp/manifest.json" || fail "cannot read $manifest"
  unset DC_MANIFEST
else
  curl -fsSL "$manifest" -o "$tmp/manifest.json" || fail "cannot reach $manifest"
fi
# Read without jq: the manifest is flat enough for sed once spaces are gone.
flat=$(tr -d '\n ' < "$tmp/manifest.json")
entry=$(printf '%s' "$flat" | sed -n "s/.*\"$target\":{\([^}]*\)}.*/\1/p")
url=$(printf '%s' "$entry" | sed -n 's/.*"url":"\([^"]*\)".*/\1/p')
want=$(printf '%s' "$entry" | sed -n 's/.*"sha256":"\([^"]*\)".*/\1/p')
version=$(printf '%s' "$flat" | sed -n 's/^{"version":"\([^"]*\)".*/\1/p')
[ -n "$url" ] && [ -n "$want" ] || fail "no build for $target in $manifest"

# Tells the release server's download counter a new install from an update;
# the file is the same either way. Only plain URLs on the release server in
# use are marked: one with a query or fragment (a mirror's signed URL) is
# fetched exactly as the manifest gives it.
src=install
if [ -x "$bin/dactyl-core" ]; then src=update; fi
case $url in
  *[?#]*) download=$url ;;
  "$releases"/*) download="$url?src=$src" ;;
  *) download=$url ;;
esac
curl -fsSL "$download" -o "$tmp/dcore.tar.gz" || fail "download failed: $url"
[ "$(sha256 "$tmp/dcore.tar.gz")" = "$want" ] || fail "the download is damaged (checksum mismatch); try again"
tar -xzf "$tmp/dcore.tar.gz" -C "$tmp"
core=$tmp/dactyl-core
if ! "$core" --version >/dev/null 2>&1; then
  # A noexec mount under the temp dir fails the check with EACCES, which is
  # not "cannot run here": stage on the destination filesystem and re-check.
  mkdir -p "$bin"
  core=$bin/dactyl-core.staged
  cp "$tmp/dactyl-core" "$core" && chmod 755 "$core" || fail "cannot stage dcore in $bin"
  "$core" --version >/dev/null 2>&1 || fail "the downloaded dcore does not run on this machine"
fi
# App completion must converge even before the first bundled release exists.
if [ "${DC_BUNDLE_ONLY:-0}" = 1 ] && [ ! -x "$tmp/Dactyl Core.app/Contents/MacOS/dactyl-core" ]; then
  exit 0
fi
mkdir -p "$bin"

bundle=0
if [ "$os" = macos ] && [ "$(id -u)" != 0 ]; then
  case "$bin" in "$HOME"/*) bundle=1 ;; esac
fi
if [ "$bundle" = 1 ] && [ -x "$tmp/Dactyl Core.app/Contents/MacOS/dactyl-core" ]; then
  action=installed
  [ ! -x "$bin/dactyl-core" ] || action=updated
  bundled="$tmp/Dactyl Core.app/Contents/MacOS/dactyl-core"
  if [ "$action" = updated ]; then
    installed=$("$bin/dactyl-core" --version)
    candidate=$("$bundled" --version)
    awk -v old="$installed" -v new="$candidate" 'BEGIN {
      sub(/^dcore /, "", old); sub(/^dcore /, "", new)
      split(old, a, /[.-]/); split(new, b, /[.-]/)
      for (i=1; i<=3; i++) { if (a[i]+0 > b[i]+0) exit 1; if (a[i]+0 < b[i]+0) exit 0 }
    }' || fail "$candidate is older than $installed; use dcore update --from with --force to downgrade"
  fi
  case "$releases" in
    https://releases.herdr.dev | https://releases.herdr.dev/)
      /usr/bin/codesign --verify --strict -R '=identifier "dev.dactyl.core" and anchor apple generic and certificate leaf[subject.OU] = "2W9652Q7QR"' "$tmp/Dactyl Core.app" || fail "not a signed Herdr release" ;;
  esac
  "$bundled" --hc-install-bundle "$bundled" "$bin/dactyl-core" || fail "installing Dactyl Core.app failed"
  # A fresh install must not start a core (especially not a system/root core).
  if [ "$action" = updated ]; then
    "$bin/dactyl-core" server restart >/dev/null || fail "restarting the core failed"
  fi
  say "dcore $version $action as Dactyl Core.app. Recreate pre-update terminals if macOS privacy access is broken; running terminals were kept."
elif [ -x "$bin/dactyl-core" ]; then
  # Swapped the planned way, so its terminals keep running.
  "$bin/dactyl-core" update --from "$core" >/dev/null || fail "updating $bin/dactyl-core failed (see above)"
  say "dcore updated to $version."
else
  cp "$core" "$bin/dactyl-core.new"
  chmod 755 "$bin/dactyl-core.new"
  mv -f "$bin/dactyl-core.new" "$bin/dactyl-core"
  say "dcore $version installed into $bin/dactyl-core."
fi
if ! command -v dcore >/dev/null 2>&1 && [ ! -e "$bin/dcore" ]; then
  ln -s dactyl-core "$bin/dcore"
fi

case ":$PATH:" in
  *":$bin:"*) ;;
  *) say "Add $bin to your PATH to use dcore." ;;
esac
say "Agents: dcore --skill. People: dcore --help."
