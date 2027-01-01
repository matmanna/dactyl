#!/bin/sh
# Installs Dactyl on linux and macos: dactyl-core, the window app, and Dactyl's files for it.
#
#   curl -fsSL https://get.dactyl.fly | sh
#
# DACTYL_RELEASES_URL points at another release host. DACTYL_CHANNEL picks beta (default) or stable.
# DACTYL_UNSIGNED=1 skips the signature check, for a release host of your own.
# DACTYL_ALLOW_OLDER=1 installs a release that is older than the installed one.

# the oldest macos that every program of a release runs on. build-dist.sh checks it
mac_least=12.0

say() { printf '%s\n' "$*"; }
# octal, so this file stays ascii
star() { case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in *[Uu][Tt][Ff]-8*|*[Uu][Tt][Ff]8*) printf '\342\255\220 ' ;; esac; }
fail() { say "dactyl: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "needs $1"; }
sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}
# field <json file> <key>...: one value, by path
field() { python3 -I -c 'import json,sys
v = json.load(open(sys.argv[1]))
for k in sys.argv[2:]: v = v[k]
print(v)' "$@"; }
# get <path> <file name>: downloads releases/<path>, and checks it when a checksum list is in use
get() {
  curl -fsSL "$releases/$1" -o "$tmp/$2" || fail "cannot download $releases/$1"
  [ -f "$tmp/SHA256SUMS" ] || return 0
  want=$(awk -v p="$1" '$2 == p { print $1 }' "$tmp/SHA256SUMS")
  [ -n "$want" ] && [ "$(sha256 "$tmp/$2")" = "$want" ] || fail "$1 does not match the signed checksum list"
}
# macapp <arguments of macapp.py>...
macapp() { python3 -I "$share/client.new/clients/linux/setup/macapp.py" "$@"; }
# mac_made <arguments of macapp.py>...: with the environment that macos starts Dactyl.app with. it passes on nothing of a shell
mac_made() {
  set -- "$@" "HERDR_APP_HOME=${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}" "HERDR_CORE_DIRS=$share/client/compat/herdr-app" \
    HERDR_APP_NO_UPDATE=1 "DACTYL_CORE=${DC_INSTALL_DIR:-$bin}/dactyl-core" \
    "PATH=$share/app:$bin:$(dirname "$(command -v python3)"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
  [ "${XDG_DATA_HOME:-$HOME/.local/share}" = "$HOME/.local/share" ] || set -- "$@" "XDG_DATA_HOME=$XDG_DATA_HOME"
  [ "${XDG_STATE_HOME:-$HOME/.local/state}" = "$HOME/.local/state" ] || set -- "$@" "XDG_STATE_HOME=$XDG_STATE_HOME"
  [ "${XDG_CONFIG_HOME:-$HOME/.config}" = "$HOME/.config" ] || set -- "$@" "XDG_CONFIG_HOME=$XDG_CONFIG_HOME"
  macapp "$@"
}
# stage <archive name> <folder>: unpacks beside the folder
stage() {
  rm -rf "$2.new"
  mkdir -p "$2.new"
  tar -xf "$tmp/$1" -C "$2.new"
}
swap() {
  rm -rf "$1"
  mv "$1.new" "$1"
}
# recorded <key>: what the last install wrote down, or nothing
recorded() { field "$share/release.json" "$1" 2>/dev/null || true; }
# is_older <version> <version>: whether the first comes before the second, false when either cannot be read
is_older() { python3 -I -c 'import re, sys
def order(version):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?", version) or sys.exit(1)
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in m[4].split(".")] if m[4] else []
    return [int(m[i]) for i in (1, 2, 3)], not m[4], parts
sys.exit(not order(sys.argv[1]) < order(sys.argv[2]))' "$1" "$2"; }

# reaches <version> <version>: whether a macos version is at least the second
reaches() { awk -v have="$1" -v least="$2" 'BEGIN { split(have, h, "."); split(least, l, "."); exit !(h[1] + 0 > l[1] + 0 || (h[1] + 0 == l[1] + 0 && h[2] + 0 >= l[2] + 0)) }'; }

# called on the last line, so a download that was cut off runs nothing
main() {
set -eu

releases=${DACTYL_RELEASES_URL:-https://get.dactyl.fly/releases}
releases=${releases%/}
channel=${DACTYL_CHANNEL:-beta}
share=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl
bin=$HOME/.local/bin
mac_window=$HOME/Applications/Dactyl.app
signer='dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc'

os=linux
case "$(uname -s)" in
  Linux) ;;
  Darwin)
    os=macos
    [ "$(uname -m)" = arm64 ] || fail "dactyl needs a mac with apple silicon, and this one reports $(uname -m). if it has apple silicon, use a terminal that does not run under rosetta"
    mac=$(sw_vers -productVersion) || fail "cannot read the version of macos"
    reaches "$mac" "$mac_least" || fail "dactyl needs macos $mac_least or newer, and this mac has $mac"
    ;;
  *) fail "no build for $(uname -s): this script installs on linux and macos" ;;
esac
need curl
need tar
[ "$os" = macos ] || need xz
need python3
need bash
# apple's python3 is a stand-in that opens a dialog until the command line tools are there
if [ "$os" = macos ] && [ "$(command -v python3)" = /usr/bin/python3 ]; then
  xcode-select -p >/dev/null 2>&1 || fail "needs python3: install apple's command line tools with xcode-select --install"
fi
case "$(uname -m)" in
  x86_64 | amd64) target=linux-x86_64 ;;
  aarch64 | arm64) target=$os-aarch64 ;;
  arm*) fail "no build for 32-bit arm ($(uname -m)): dactyl needs 64-bit arm (aarch64)" ;;
  *) fail "no build for $(uname -m) yet" ;;
esac
# a 32-bit system on a 64-bit kernel reports the kernel's machine
[ "$(getconf LONG_BIT 2>/dev/null)" != 32 ] || fail "this is a 32-bit system on a 64-bit kernel: dactyl needs a 64-bit system"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# every file below is checked against SHA256SUMS, and SHA256SUMS against the release key
if [ "${DACTYL_UNSIGNED:-}" = 1 ]; then
  say "signature check skipped (DACTYL_UNSIGNED=1)"
else
  command -v ssh-keygen >/dev/null 2>&1 || fail "needs ssh-keygen (openssh) to check the release signature. DACTYL_UNSIGNED=1 installs without the check"
  # dactyl update passes on the list it already checked, so both work from the same one
  if [ -n "${DACTYL_SUMS_DIR:-}" ]; then
    cp "$DACTYL_SUMS_DIR/SHA256SUMS" "$DACTYL_SUMS_DIR/SHA256SUMS.sig" "$tmp/" || fail "cannot read the checksum list in $DACTYL_SUMS_DIR"
  else
    curl -fsSL "$releases/SHA256SUMS" -o "$tmp/SHA256SUMS" || fail "cannot download the checksum list from $releases"
    curl -fsSL "$releases/SHA256SUMS.sig" -o "$tmp/SHA256SUMS.sig" || fail "this release is not signed"
  fi
  say "$signer" > "$tmp/signers"
  ssh-keygen -Y verify -q -f "$tmp/signers" -I dactyl-release -n dactyl-release -s "$tmp/SHA256SUMS.sig" < "$tmp/SHA256SUMS" \
    || fail "the release signature does not verify"
fi
had=$(recorded version)

# everything is downloaded and checked before anything installed is replaced
get "client/$channel.json" client.json
version=$(field "$tmp/client.json" version)
if [ "${DACTYL_ALLOW_OLDER:-}" != 1 ] && is_older "$version" "$had"; then
  fail "dactyl $had is installed and this release is $version, which is older. nothing was changed. DACTYL_ALLOW_OLDER=1 installs it anyway"
fi
get core/latest.json core.json
field "$tmp/core.json" targets "$target" url >/dev/null 2>&1 || fail "no dactyl-core build for $target in this release"
get core/install.sh core-install.sh

curl -fsSL "$(field "$tmp/client.json" url)" -o "$tmp/client.tar.gz" || fail "cannot download Dactyl's files"
[ "$(sha256 "$tmp/client.tar.gz")" = "$(field "$tmp/client.json" sha256)" ] || fail "the download of Dactyl's files does not match its checksum"
stage client.tar.gz "$share/client"

get "app/$channel.json" app.json
field "$tmp/app.json" targets "$target" url >/dev/null 2>&1 || fail "no window app for $target in this release"
app_sum=$(field "$tmp/app.json" targets "$target" sha256)
new_app=1
if [ "$(recorded app_sha256)" = "$app_sum" ] && "$share/app/herdr-app" --version >/dev/null 2>&1; then new_app=; fi
# the maker's name and logo are taken out of the program, and a new table of them needs the program as it was
names=$share/client.new/clients/linux/setup/names
names_sum=
if [ "$os" = linux ]; then
  names_sum=$(sha256 "$names.json")
  [ "$(recorded names_sha256)" = "$names_sum" ] || new_app=1
else
  mac_mark=$(mac_made mark "$app_sum")
  if [ -e "$mac_window" ] && ! macapp has "$mac_window"; then fail "$mac_window is another app. move it away, then run this again"; fi
  macapp has "$mac_window" "$mac_mark" || new_app=1
fi
if [ -n "$new_app" ]; then
  say "downloading the window app (24 MB)"
  [ -n "$had" ] || say "$(star)Maybe leave a star on github.com/matmanna/dactyl?"
  curl -fsSL "$(field "$tmp/app.json" targets "$target" url)" -o "$tmp/app.tar.xz" || fail "cannot download the window app"
  [ "$(sha256 "$tmp/app.tar.xz")" = "$app_sum" ] || fail "the window app download does not match its checksum"
  stage app.tar.xz "$share/app"
  runs=$share/app.new/herdr-app
  named=0
  if [ "$os" = linux ]; then
    python3 -I "$names.py" apply "$target" "$share/app.new/herdr-app" "$share/app.new/CHANGED" 2>"$tmp/names.log" || named=$?
  else
    mac_made build "$share/app.new/Herdr.app" "$share/app.new/Dactyl.app" "$mac_mark" 2>"$tmp/names.log" || named=$?
    case $named in 0 | 3 | 4) ;; *) cat "$tmp/names.log" >&2; fail "cannot make Dactyl.app" ;; esac
    printf '#!/bin/sh\nexec "%s/Contents/MacOS/Dactyl" "$@"\n' "$mac_window" > "$share/app.new/herdr-app"
    chmod 755 "$share/app.new/herdr-app"
    runs=$share/app.new/Dactyl.app/Contents/MacOS/Dactyl
  fi
  case $named in
    0) ;;
    3) say "this window app keeps its maker's name and logo in a few places: they are not where they were" ;;
    *)
      # not recorded, so the next run of this script takes the program again
      names_sum=
      say "this window app keeps its maker's name and logo for now, the next install or update tries again: $(tail -n 1 "$tmp/names.log")" ;;
  esac
  "$runs" --version >/dev/null 2>&1 || fail "the window app does not run on this machine"
fi
new_notifier=
if [ "$os" = macos ] && notifier_sum=$(field "$tmp/app.json" shims "$target" sha256 2>/dev/null); then
  curl -fsSL "$(field "$tmp/app.json" shims "$target" url)" -o "$tmp/notifier.tar.gz" || fail "cannot download the app that shows notifications"
  [ "$(sha256 "$tmp/notifier.tar.gz")" = "$notifier_sum" ] || fail "the download of the app that shows notifications does not match its checksum"
  stage notifier.tar.gz "$share/notifier"
  new_notifier=1
fi

# the core installer restarts a running core, so an unchanged core is left alone. it refuses an older one
core_sum=$(field "$tmp/core.json" targets "$target" sha256)
core_have=$("${DC_INSTALL_DIR:-$bin}/dactyl-core" --version 2>/dev/null || true)
core_version=$(field "$tmp/core.json" version)
if is_older "$core_version" "${core_have#dcore }"; then
  say "kept $core_have: this release has $core_version, which is older"
elif [ "$(recorded core_sha256)" != "$core_sum" ] || [ "$core_have" != "dcore $core_version" ]; then
  DACTYL_RELEASES_URL=$releases DC_MANIFEST=$tmp/core.json sh "$tmp/core-install.sh"
fi
if [ -n "$new_app" ] && [ "$os" = macos ]; then
  mkdir -p "$HOME/Applications"
  rm -rf "$mac_window"
  mv "$share/app.new/Dactyl.app" "$mac_window"
fi
[ -z "$new_app" ] || swap "$share/app"
[ -z "$new_notifier" ] || swap "$share/notifier"
# launch services finds new apps by itself, but later
lsregister=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
if [ "$os" = macos ] && [ -x "$lsregister" ]; then
  for app in "$mac_window" "$share/notifier/Dactyl.app"; do [ ! -d "$app" ] || "$lsregister" -f "$app" >/dev/null 2>&1 || true; done
fi
swap "$share/client"
say "dactyl $version, window app $(field "$tmp/app.json" version)"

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
entry() {
  cat <<EOF
[Desktop Entry]
Type=Application
Name=Dactyl
GenericName=Terminal for coding agents
Exec=$bin/dactyl-app %f
Icon=$share/client/clients/linux/assets/dactyl.png
Terminal=false
Categories=Development;System;TerminalEmulator;
StartupWMClass=Dactyl
Actions=new-session;settings;

[Desktop Action new-session]
Name=New session
Exec=$bin/dactyl-app --new-session

[Desktop Action settings]
Name=Settings
Exec=$bin/dactyl-app --settings
EOF
}
if [ "$os" = linux ]; then
  # one from before it had actions is brought up to date, unless the person changed it
  first=$(entry | sed -e 's/ %f$//' -e '/^Actions=/,$d')
  if [ ! -e "$apps/dactyl.desktop" ] || [ "$(cat "$apps/dactyl.desktop")" = "$first" ]; then
    mkdir -p "$apps"
    entry > "$apps/dactyl.desktop"
  fi
fi

# the window app draws with vulkan and has no other renderer
found=
for icd in /usr/share/vulkan/icd.d/*.json /etc/vulkan/icd.d/*.json; do [ -e "$icd" ] && found=1; done
[ -n "$found" ] || [ "$os" = macos ] || say "no vulkan driver found on this machine: the window may not start until one is installed (mesa's vulkan drivers, or your gpu vendor's)"

# written last: an install that stopped halfway still counts as the old version
python3 -I - "$share/release.json" "$version" "$channel" "$releases" "$core_sum" "$app_sum" "$names_sum" <<'EOF'
import json, os, sys
path, *values = sys.argv[1:]
with open(path + ".new", "w") as f:
    json.dump(dict(zip(("version", "channel", "releases", "core_sha256", "app_sha256", "names_sha256"), values)), f, indent=2)
os.replace(path + ".new", path)
EOF

if [ -n "$had" ]; then
  say "updated from $had. close the Dactyl window and open it again to use the new one: terminals keep running"
else
  if [ "$os" = macos ]; then say "installed. open Dactyl from the Applications folder in your home or with spotlight, or run: $bin/dactyl-app"
  else say "installed. open Dactyl from the app menu, or run: $bin/dactyl-app"; fi
  say "to update it: $bin/dactyl update"
  say "to remove it: sh $share/uninstall.sh"
fi
}

main "$@"
