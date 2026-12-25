#!/bin/sh
# builds ../bin/dactyl-blood and ../bin/dactyl-block-blood; shared sources come from ../host (blood does not load symlinked files)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
: "${BLOOD:=blood}"
export BLOOD_CC="${BLOOD_CC:-clang}"
mkdir -p "$here/../bin"
for f in sys json; do cp "$here/../host/$f.blood" "$here/app/$f.blood"; done
(cd "$here/app" && "$BLOOD" build --opt 3 --lto full -o "$here/../bin/dactyl-blood")
for f in sys json conn world host ops block lua; do cp "$here/../host/$f.blood" "$here/block/$f.blood"; done
sed '/^pub fn main()/,/^}/d' "$here/../host/main.blood" > "$here/block/main.blood"
(cd "$here/block" && "$BLOOD" build --opt 3 --lto full -o "$here/../bin/dactyl-block-blood")
