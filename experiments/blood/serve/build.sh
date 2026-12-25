#!/bin/sh
# builds bin/dactyl-rexd-blood and bin/rexlink-blood; sys.blood and json.blood are the lua host's
set -eu
here=$(cd "$(dirname "$0")" && pwd)
: "${BLOOD:=blood}"
export BLOOD_CC="${BLOOD_CC:-clang}"
mkdir -p "$here/bin"
for f in sys json; do cp "$here/../host/$f.blood" "$here/src/$f.blood"; done
cp "$here/../host/json.blood" "$here/link/src/json.blood"
(cd "$here/src" && "$BLOOD" build -o "$here/bin/dactyl-rexd-blood")
(cd "$here/link/src" && "$BLOOD" build -o "$here/bin/rexlink-blood")
