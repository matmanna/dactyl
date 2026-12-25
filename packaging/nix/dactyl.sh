#!/bin/sh
# The dactyl command from the nix store: the window app and dcore are not on PATH.
prefix=@out@
export PATH="$prefix/lib/dactyl:$PATH:@tools@"
case "${DACTYL_CORE:-}" in '' | /nix/store/*-dactyl-*/bin/dactyl-core) DACTYL_CORE=$prefix/bin/dactyl-core ;; esac
case "${REX_APP:-}" in '' | /nix/store/*-dactyl-*/bin/dactyl-app) REX_APP=$prefix/bin/dactyl-app ;; esac
export DACTYL_CORE REX_APP
cli=$prefix/share/dactyl/client/compat/rex-cli
# releases up to beta.7 have no dactyl file there
[ -f "$cli/dactyl" ] || exec @python@/bin/python3 "$cli/rex" "$@"
read -r first <"$cli/dactyl"
# beta.8's is only python
[ "$first" = '#!/bin/sh' ] || exec @python@/bin/python3 "$cli/dactyl" "$@"
DACTYL_CLI_PYTHON=@python@/bin/python3
export DACTYL_CLI_PYTHON
exec /bin/sh "$cli/dactyl" "$@"
