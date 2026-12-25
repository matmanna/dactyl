#!/bin/sh
# Builds a previous release (a git ref) and checks that updating from it to
# this tree keeps every terminal and machine running: tests/upgrade.rs.
# Usage: scripts/upgrade-test.sh <ref>   (the last release tag)
set -eu
ref=${1:?usage: scripts/upgrade-test.sh <git ref of the previous release>}
core=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
sha=$(git -C "$core" rev-parse --short "$ref^{commit}")
# private: the cached binary is run by the tests
cache=${XDG_CACHE_HOME:-$HOME/.cache}/dcore-upgrade
mkdir -p "$cache"
chmod 700 "$cache"
bin=$cache/$sha/dactyl-core
if [ ! -x "$bin" ]; then
    src=$cache/$sha-src
    cleanup() { git -C "$core" worktree remove --force "$src" 2>/dev/null || true; }
    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM
    cleanup
    git -C "$core" worktree add --detach "$src" "$ref"
    # Ghostty: this checkout's when the ref pins the same commit, else fetched.
    pin() { sed -n 's/^commit=//p' "$1/scripts/fetch-ghostty.sh"; }
    if [ -f "$core/vendor/ghostty/build.zig" ] && [ "$(pin "$core")" = "$(pin "$src/core")" ]; then
        mkdir -p "$src/core/vendor"
        ln -s "$core/vendor/ghostty" "$src/core/vendor/ghostty"
    else
        sh "$src/core/scripts/fetch-ghostty.sh"
    fi
    (cd "$src/core" && CARGO_TARGET_DIR="$cache/target" cargo build --locked -q --bin dactyl-core)
    mkdir -p "$cache/$sha"
    cp "$cache/target/debug/dactyl-core" "$bin.new"
    mv "$bin.new" "$bin"
fi
cd "$core"
DC_OLD_BIN="$bin" cargo test --locked -q --test upgrade -- --nocapture
