#!/bin/sh
# builds bin/dactyl-lua-blood (lua in a child process) and bin/dactyl-lua-blood-embed (luajit in the host)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
: "${BLOOD:=blood}"
export BLOOD_CC="${BLOOD_CC:-clang}"
mkdir -p "$here/bin"
(cd "$here/host" && "$BLOOD" build -o "$here/bin/dactyl-lua-blood")
for f in sys json conn world host ops block main; do cp "$here/host/$f.blood" "$here/host-embed/$f.blood"; done
(cd "$here/host-embed" && "$BLOOD" build -o "$here/bin/dactyl-lua-blood-embed")
