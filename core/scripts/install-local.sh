#!/bin/sh
# Builds a release binary into ~/.local/bin (replacing any older one), then
# restarts the core the planned way so running terminals pick up the new build
# (never handing this shell's environment to a core it has to start).
set -eu
cd "$(dirname "$0")/.."
nice -n 10 cargo build --locked --release
bin="${DC_INSTALL_DIR:-$HOME/.local/bin}"
mkdir -p "$bin"
if [ "$(uname -s)" = Darwin ]; then
  app="target/release/Dactyl Core.app"
  rm -rf "$app"
  sh scripts/mac-bundle target/release/dactyl-core "$app"
  bash scripts/mac-sign "$app"
  "$app/Contents/MacOS/dactyl-core" --hc-install-bundle "$app/Contents/MacOS/dactyl-core" "$bin/dactyl-core"
else
  install -m 755 target/release/dactyl-core "$bin/dactyl-core.new"
  mv -f "$bin/dactyl-core.new" "$bin/dactyl-core"
fi
[ -e "$bin/dcore" ] || [ -L "$bin/dcore" ] || ln -s dactyl-core "$bin/dcore"
sh scripts/restart-core.sh "$bin/dactyl-core"
