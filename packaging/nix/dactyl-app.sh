#!/bin/sh
# Opens Dactyl from the nix store, setting up this user's app home first.
#   dactyl-app           open the window
#   dactyl-app --setup   only set up
set -eu
prefix=@out@
client=$prefix/share/dactyl/client
export PATH="$prefix/lib/dactyl:$PATH:@tools@"
# a terminal opened before an upgrade still names the old store path
case "${DACTYL_CORE:-}" in '' | /nix/store/*-dactyl-*/bin/dactyl-core) DACTYL_CORE=$prefix/bin/dactyl-core ;; esac
export DACTYL_CORE
home=${DACTYL_APP_HOME:-$HOME/.herdr-app-dactyl}
installed=$(cat "$prefix/share/dactyl/package")
stamp=$home/dactyl/package

if [ "${1:-}" = --setup ] || [ "$(cat "$stamp" 2>/dev/null || true)" != "$installed" ]; then
  data=${XDG_DATA_HOME:-$HOME/.local/share}/dactyl
  unset DACTYL_PYTHON
  # a garbage collection root, so the agent reporter's service keeps its python
  if command -v nix-store >/dev/null 2>&1 && mkdir -p "$data" \
    && nix-store --realise @python@ --add-root "$data/nix-python" >/dev/null 2>&1; then
    export DACTYL_PYTHON="$data/nix-python/bin/python3"
  fi
  DACTYL_NO_LINKS=1 bash "$client/clients/linux/setup/install.sh" --no-switch
  printf '%s\n' "$installed" >"$stamp"
fi
[ "${1:-}" != --setup ] || exit 0
exec bash "$client/clients/linux/setup/run-dactyl.sh" "$@"
