#!/bin/sh
# Points the PKGBUILD at a published release, then rewrites .SRCINFO.
#   gh release download v<version> -p 'SHA256SUMS*' -D <folder>
#   sh update.sh v<version> <folder>
# DACTYL_RELEASE_KEY_FILE and DACTYL_REF: another public key and git ref, for test builds.
set -eu
[ "$#" -eq 2 ] || { echo "usage: update.sh <tag> <folder with SHA256SUMS and SHA256SUMS.sig>" >&2; exit 2; }
tag=$1
dir=$(CDPATH= cd -- "$2" && pwd)
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo=$here/../..
key=${DACTYL_RELEASE_KEY_FILE:-$repo/services/install/release-key.pub}
fail() { echo "update: $*" >&2; exit 1; }

ssh-keygen -Y verify -q -f "$key" -I dactyl-release -n dactyl-release -s "$dir/SHA256SUMS.sig" <"$dir/SHA256SUMS" \
  || fail "the release signature does not verify"

# sum <file name>: the one checksum listed for it
sum() {
  found=$(awk -v n="$1" '{ p = $2; sub(/.*\//, "", p) } p == n { print $1 }' "$dir/SHA256SUMS")
  [ "${#found}" -eq 64 ] || fail "SHA256SUMS does not list $1 exactly once"
  printf '%s' "$found"
}
# app.lock as the release had it, since it picks the herdr-app that release was tested with
lock=$(git -C "$repo" show "${DACTYL_REF:-$tag}:services/install/app.lock") || fail "no tag $tag in this checkout"
locked() { printf '%s\n' "$lock" | sed -n "s/^$1=//p"; }

version=${tag#v}
pkgver=$(printf '%s' "$version" | sed 's/-\([a-z]*\)\.\{0,1\}/\1/')
client=$(sum "dactyl-client-$version.tar.gz")
core_x86=$(sum dactyl-core-linux-x86_64.tar.gz)
core_arm=$(sum dactyl-core-linux-aarch64.tar.gz)
own() { sha256sum "$here/$1" | cut -d' ' -f1; }
rel=1
[ "$(sed -n 's/^_tag=//p' "$here/PKGBUILD")" != "$tag" ] || rel=$(sed -n 's/^pkgrel=//p' "$here/PKGBUILD")

python3 -I - "$here/PKGBUILD" "$pkgver" "$rel" "$tag" "$(locked version)" \
  "$client $(own dactyl-app) $(own dactyl) $(own dactyl.desktop)" \
  "$core_x86 $(locked linux-x86_64)" "$core_arm $(locked linux-aarch64)" <<'PY'
import re, sys
path, pkgver, rel, tag, appver, common, x86, arm = sys.argv[1:]
text = open(path).read()
for name, value in (("pkgver", pkgver), ("pkgrel", rel), ("_tag", tag), ("_appver", appver)):
    text = re.sub(rf"(?m)^{name}=.*$", lambda m: f"{name}={value}", text)
for name, sums in (("sha256sums", common), ("sha256sums_x86_64", x86), ("sha256sums_aarch64", arm)):
    pad = "\n" + " " * (len(name) + 2)
    block = name + "=(" + pad.join(f"'{s}'" for s in sums.split()) + ")"
    text = re.sub(rf"(?m)^{name}=\([^)]*\)", lambda m: block, text)
open(path, "w").write(text)
PY
(cd "$here" && makepkg --printsrcinfo >.SRCINFO)
echo "PKGBUILD and .SRCINFO are at $tag (pkgver $pkgver-$rel)"
