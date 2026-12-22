#!/bin/sh
# Assembles dist/releases from built dactyl-core archives and the repo at HEAD.
#   services/install/build-dist.sh <folder holding dactyl-core-<os>-<arch>.tar.gz>
set -eu
[ "$#" -eq 1 ] || { echo "usage: build-dist.sh <folder with dactyl-core-*.tar.gz>" >&2; exit 2; }
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$(CDPATH= cd -- "$here/.." && cd .. && pwd)
built=$(CDPATH= cd -- "$1" && pwd)
base=${RELEASES_URL:-https://get.dactyl.fly/releases}
channel=${DACTYL_CHANNEL:-beta}
version=$(tr -d ' \n' < "$root/VERSION")
core=$(sed -n 's/^version = "\(.*\)"/\1/p' "$root/core/crates/dactyl-core/Cargo.toml" | head -1)
out=$here/dist/releases

sum() { sha256sum "$1" | cut -d' ' -f1; }
pointer() { printf '{"version": "%s", "url": "%s", "sha256": "%s"}\n' "$1" "$2" "$3"; }

ls "$built"/dactyl-core-*.tar.gz >/dev/null 2>&1 || { echo "build-dist: no dactyl-core-*.tar.gz in $built" >&2; exit 1; }

# the window app is fetched before dist is cleared: its pinned url may be this folder's own published copy
app_version=$(sed -n 's/^version=//p' "$here/app.lock")
app_url=$(sed -n 's/^url=//p' "$here/app.lock")
app_sha=$(sed -n 's/^sha256=//p' "$here/app.lock")
app_name=$(basename "$app_url")
keep=$(mktemp -d "${TMPDIR:-/var/tmp}/dactyl-dist.XXXXXX")
trap 'rm -rf "$keep"' EXIT HUP INT TERM
have=$out/app/$app_version/$app_name
if [ -f "$have" ] && [ "$(sum "$have")" = "$app_sha" ]; then
    cp "$have" "$keep/$app_name"
else
    curl -fsSL --retry 3 -o "$keep/$app_name" "$app_url"
fi
[ "$(sum "$keep/$app_name")" = "$app_sha" ] || { echo "build-dist: $app_name does not match the sha256 in app.lock" >&2; exit 1; }

rm -rf "$out"
mkdir -p "$out/core/$core" "$out/client" "$out/app/$app_version"

cp "$built"/dactyl-core-*.tar.gz "$out/core/$core/"
NOTES="dactyl-core $core, dactyl $version" RELEASES_URL=$base python3 "$root/core/scripts/manifest" "$out/core/$core" > "$out/core/$core/manifest.json"
cp "$out/core/$core/manifest.json" "$out/core/latest.json"
cp "$root/core/distribution/install.sh" "$out/core/install.sh"

client=dactyl-client-$version.tar.gz
git -C "$root" archive --format=tar.gz -o "$out/client/$client" HEAD clients/linux integrations LICENSE
pointer "$version" "$base/client/$client" "$(sum "$out/client/$client")" > "$out/client/$channel.json"

cp "$keep/$app_name" "$out/app/$app_version/$app_name"
pointer "$app_version" "$base/app/$app_version/$app_name" "$app_sha" > "$out/app/$channel.json"

echo "dactyl $version, dactyl-core $core, window app $app_version -> $out"
