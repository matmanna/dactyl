#!/bin/sh
# Puts the pinned Ghostty source in vendor/ghostty without git (upstream uses a
# submodule; this tree is not always a git checkout). The commit is the one
# upstream herdr-core pins: see UPSTREAM.md.
set -eu
commit=1e5cdb865807abc990181efb8ebfa9122955cce2
cd "$(dirname "$0")/.."
[ -f vendor/ghostty/build.zig ] && { echo "vendor/ghostty is already there"; exit 0; }
mkdir -p vendor/ghostty
curl -fsSL "https://codeload.github.com/ghostty-org/ghostty/tar.gz/$commit" | tar -xz --strip-components=1 -C vendor/ghostty
echo "vendor/ghostty at $commit"
