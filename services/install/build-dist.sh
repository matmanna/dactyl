#!/bin/sh
# Assembles dist/releases from built dactyl-core archives and the repo at HEAD.
#   services/install/build-dist.sh <folder holding dactyl-core-<os>-<arch>.tar.gz and .zip>
# PACKAGE_REPOSITORY=1: also make the apt and dnf repositories, unsigned.
# RELEASE_SIGNING_KEY_FILE, RELEASE_GPG_KEY_FILE: with either, sign-dist.sh signs the result. A gpg key also makes the repositories.
# PACKAGE_XZ_LEVEL: 0 to 9, for test builds: see packaging/linux/build.sh.
# DACTYL_APP_CACHE: a folder of already downloaded window app archives.
set -eu
[ "$#" -eq 1 ] || { echo "usage: build-dist.sh <folder with dactyl-core archives>" >&2; exit 2; }
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
built=$(CDPATH= cd -- "$1" && pwd)
base=${RELEASES_URL:-https://get.dactyl.fly/releases}
channel=${DACTYL_CHANNEL:-beta}
version=$(tr -d ' \n' < "$root/VERSION")
core=$(sed -n 's/^version = "\(.*\)"/\1/p' "$root/core/crates/dactyl-core/Cargo.toml" | head -1)
out=$here/dist/releases
# worker assets refuse a larger file
cap=26214400

fail() { echo "build-dist: $*" >&2; exit 1; }
sum() { sha256sum "$1" | cut -d' ' -f1; }
least=$(sed -n 's/^mac_least=//p' "$here/install.sh")
lock() { sed -n "s/^$1=//p" "$here/app.lock"; }

ls "$built"/dactyl-core-*.tar.gz >/dev/null 2>&1 || fail "no dactyl-core-*.tar.gz in $built"

work=$(mktemp -d "${TMPDIR:-/var/tmp}/dactyl-dist.XXXXXX")
trap 'rm -rf "$work"' EXIT HUP INT TERM

rm -rf "$out"
mkdir -p "$out/core/$core" "$out/client"

cp "$built"/dactyl-core-*.tar.gz "$out/core/$core/"
for zip in "$built"/dactyl-core-*.zip; do [ -f "$zip" ] && cp "$zip" "$out/core/$core/"; done
NOTES="dactyl-core $core, dactyl $version" RELEASES_URL=$base python3 "$root/core/scripts/manifest" "$out/core/$core" > "$out/core/$core/manifest.json"
cp "$out/core/$core/manifest.json" "$out/core/latest.json"
cp "$root/core/distribution/install.sh" "$root/core/distribution/install.ps1" "$out/core/"

client=dactyl-client-$version.tar.gz
git -C "$root" archive --format=tar.gz -o "$out/client/$client" HEAD $(cat "$here/client.files")
printf '{"version": "%s", "url": "%s", "sha256": "%s"}\n' "$version" "$base/client/$client" "$(sum "$out/client/$client")" > "$out/client/$channel.json"

# the app that shows notifications on macos: macos/build-notifier.sh makes it
notifier=dactyl-notifier-macos-aarch64.tar.gz

# the window app comes from herdr's release host, checked against app.lock. linux archives are
# repacked as xz with no top folder: herdr's gzip ones are over the asset size cap
app=$(lock version)
source=$(lock source)
mkdir -p "$out/app/$app"
targets=
for target in linux-x86_64 linux-aarch64 macos-aarch64 windows-x86_64; do
    want=$(lock "$target")
    [ -n "$want" ] || continue
    # no window app is offered for a platform whose dactyl-core did not build
    [ -f "$built/dactyl-core-$target.tar.gz" ] || [ -f "$built/dactyl-core-$target.zip" ] || continue
    name=herdr-app-$target.tar.gz
    got=$work/$name
    if [ -n "${DACTYL_APP_CACHE:-}" ] && [ -f "$DACTYL_APP_CACHE/$name" ]; then
        cp "$DACTYL_APP_CACHE/$name" "$got"
    else
        curl -fsSL --retry 3 -o "$got" "$source/$app/$name" || fail "cannot download $source/$app/$name"
    fi
    [ "$(sum "$got")" = "$want" ] || fail "$name does not match the sha256 in app.lock"
    case $target in
        linux-*)
            file=herdr-app-$target.tar.xz
            mkdir "$work/$target"
            tar -xzf "$got" -C "$work/$target"
            # the installer changes these texts and pictures, so they have to be there
            python3 -I "$root/clients/linux/setup/names.py" check "$target" "$work/$target/herdr-app/herdr-app" || fail "clients/linux/setup/names.json does not fit this window app"
            tar -C "$work/$target/herdr-app" -cf - herdr-app herdr-app.svg LICENSE THIRD-PARTY-NOTICES | xz -6 > "$out/app/$app/$file" ;;
        macos-*)
            # the same tar, so the app keeps its maker's signature
            file=herdr-app-$target.tar.xz
            gzip -dc "$got" | xz -6 > "$out/app/$app/$file"
            # the installer changes the program's menu texts, so they have to be there
            mkdir "$work/$target"
            tar -xzf "$got" -C "$work/$target"
            python3 -I "$root/clients/linux/setup/macapp.py" check "$work/$target/Herdr.app/Contents/MacOS/Herdr" || fail "macapp.py does not fit this window app"
            tar -xzf "$built/dactyl-core-$target.tar.gz" -C "$work/$target"
            [ ! -f "$built/$notifier" ] || tar -xzf "$built/$notifier" -C "$work/$target"
            set -- "$work/$target"/*.app/Contents/MacOS/*
            python3 -I "$here/macos/needs.py" "$least" "$@" >&2 || fail "raise mac_least in install.sh" ;;
        *)
            file=$name
            cp "$got" "$out/app/$app/$file" ;;
    esac
    targets="$targets $target=$file"
done
# herdr-app on windows runs hc.exe, so dactyl-core gets one beside it: a small shim built from
# compat/herdr-app/hc.c with zig
shims=
case $targets in
    *windows-x86_64*)
        if command -v zig >/dev/null 2>&1; then zigcc="zig cc"; elif python3 -c 'import ziglang' 2>/dev/null; then zigcc="python3 -m ziglang cc"; else fail "building the windows hc shim needs zig (pip install ziglang)"; fi
        $zigcc -target x86_64-windows-gnu -O2 -municode -o "$out/app/$app/hc-windows-x86_64.exe" "$root/compat/herdr-app/hc.c" || fail "cannot build hc.exe"
        rm -f "$out/app/$app"/*.pdb
        shims=windows-x86_64=hc-windows-x86_64.exe ;;
esac
case $targets in
    *macos-aarch64*)
        if [ -f "$built/$notifier" ]; then
            cp "$built/$notifier" "$out/app/$app/"
            shims="$shims macos-aarch64=$notifier"
        else
            echo "build-dist: no $notifier, so notifications on macos go through osascript" >&2
        fi ;;
esac
SHIMS=$shims python3 - "$app" "$base/app/$app" "$out/app/$app" $targets > "$out/app/$channel.json" <<'PY'
import hashlib, json, os, pathlib, sys
version, base, folder = sys.argv[1:4]
def entry(name):
    return {"url": f"{base}/{name}", "sha256": hashlib.sha256((pathlib.Path(folder) / name).read_bytes()).hexdigest()}
targets = {}
for pair in sys.argv[4:]:
    target, name = pair.split("=", 1)
    targets[target] = entry(name)
shims = {}
for pair in os.environ.get("SHIMS", "").split():
    target, name = pair.split("=", 1)
    shims[target] = entry(name)
print(json.dumps({"version": version, "targets": targets, "shims": shims}, indent=2))
PY

cp "$here/install.sh" "$here/uninstall.sh" "$here/install.ps1" "$here/uninstall.ps1" "$here/update.ps1" "$out/"

# deb and rpm packages. sign-dist.sh signs them, not build.sh
gpg_key=${RELEASE_GPG_KEY_FILE:-}
unset RELEASE_GPG_KEY_FILE
[ -z "$gpg_key" ] || export PACKAGE_REPOSITORY=1
if ! ls "$out"/core/*/dactyl-core-linux-* >/dev/null 2>&1; then
    echo "build-dist: no linux dactyl-core, so no deb and rpm packages" >&2
    gpg_key=
elif command -v dpkg-deb >/dev/null 2>&1 && command -v rpmbuild >/dev/null 2>&1; then
    RELEASES_URL=$base sh "$root/packaging/linux/build.sh" "$out"
else
    echo "build-dist: no dpkg-deb or rpmbuild, so no deb and rpm packages" >&2
    gpg_key=
fi

for f in $(find "$out" -type f); do
    case ${PACKAGE_XZ_LEVEL:-9}:$f in [0-8]:"$out"/apt/* | [0-8]:"$out"/rpm/*) continue ;; esac
    [ "$(wc -c < "$f")" -le "$cap" ] || fail "$f is over the 25 MiB asset cap"
done

(cd "$out" && find . -type f ! -name 'SHA256SUMS*' | sed 's#^\./##' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS)
if [ -n "${RELEASE_SIGNING_KEY_FILE:-}$gpg_key" ]; then
    RELEASES_URL=$base RELEASE_GPG_KEY_FILE=$gpg_key sh "$here/sign-dist.sh" "$built"
    signed=signed
else
    signed="not signed"
fi

echo "dactyl $version, dactyl-core $core, window app $app, $signed -> $out"
