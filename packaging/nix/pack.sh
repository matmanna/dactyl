#!/bin/sh
# Makes the flake tarball for the release in a folder. The same commit and folder give the same bytes.
#   sh pack.sh <release folder> <out.tar.gz>
# The environment of update.sh applies. DACTYL_REF defaults to HEAD, as build-dist.sh builds from it.
set -eu
[ "$#" -eq 2 ] || { echo "usage: pack.sh <release folder> <out.tar.gz>" >&2; exit 2; }
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo=$here/../..
dir=$(CDPATH= cd -- "$1" && pwd)
out=$2
version=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$dir/client/${DACTYL_CHANNEL:-beta}.json")

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
top=$work/dactyl-nix
mkdir "$top"
for f in flake.nix flake.lock package.nix check.nix dactyl.sh dactyl-app.sh; do
  cp "$here/$f" "$top/$f"
done
cp "$repo/LICENSE" "$top/LICENSE"
DACTYL_REF=${DACTYL_REF:-HEAD} DACTYL_NIX_RELEASE=$top/release.json sh "$here/update.sh" "v$version" "$dir"

tar -C "$work" --format=gnu --sort=name --owner=0 --group=0 --numeric-owner --mode=u+rw,go=rX \
  --mtime="@$(git -C "$repo" log -1 --format=%ct)" -cf "$work/flake.tar" dactyl-nix
gzip -n -9 <"$work/flake.tar" >"$out"
echo "$out is dactyl $version"
