#!/bin/sh
# builds bin/stitch-blood, bin/stitch-rust and bin/dcget
# the rust program is lines 10-203 and 606-613 of core's stitch.rs, unchanged, plus stitch-rs/driver.rs
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
bin="$here/../bin"
: "${BLOOD:=blood}"
export BLOOD_CC="${BLOOD_CC:-clang}"
mkdir -p "$bin"
src="$root/core/crates/dactyl-core/src/stitch.rs"
sed -n '10p' "$src" | grep -q '^/// Of the rows two screens' || { echo "stitch.rs moved: fix the line numbers here" >&2; exit 1; }
sed -n '606p' "$src" | grep -q '^/// Rows as text' || { echo "stitch.rs moved: fix the line numbers here" >&2; exit 1; }
{
  echo '#![allow(dead_code)]'
  echo 'use std::collections::HashMap;'
  sed -n '10,203p;606,613p' "$src"
  cat "$here/stitch-rs/driver.rs"
} > "$bin/stitch-rust.rs"
rustc --edition 2024 -C opt-level=3 -C lto=fat -C codegen-units=1 -C strip=symbols -o "$bin/stitch-rust" "$bin/stitch-rust.rs"
(cd "$here/stitch" && "$BLOOD" build --opt 3 --lto full -o "$bin/stitch-blood")
(cd "$here/get" && "$BLOOD" build --opt 3 --lto full -o "$bin/dcget")
