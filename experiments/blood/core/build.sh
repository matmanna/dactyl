#!/bin/sh
# builds the rust and blood programs of each piece into bin/. "./build.sh relay" builds one
# the rust side is the functions of core/crates/dactyl-core/src, unchanged, plus a driver from rust/
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../../core/crates/dactyl-core/src" && pwd)
bin="$here/bin"
: "${BLOOD:=blood}"
export BLOOD_CC="${BLOOD_CC:-clang}"
mkdir -p "$bin"
only="${1:-all}"

# the settings of core/Cargo.toml's release profile
rust() { rustc --edition 2024 -C opt-level=3 -C codegen-units=1 "$@"; }
program() { rust -C lto=fat -C strip=symbols "$@"; }
blood() { (cd "$here/src" && "$BLOOD" build "dcb.$1.main" --opt 3 --lto full -o "$bin/$2"); }
want() { [ "$only" = all ] || [ "$only" = "$1" ]; }
# everything from the first match of $2 up to the tests
part() { sed -n "/$2/,/^#\[cfg(test)\]/p" "$src/$1" | sed '/^#\[cfg(test)\]/d'; }

if want wire; then
  {
    echo '#![allow(dead_code)]'
    echo 'use std::collections::{BTreeMap, VecDeque};'
    sed -n '/^pub const HEADER/,/^\/\/\/ Reads one frame/p' "$src/wire.rs" | sed '$d'
    part wire.rs '^struct Stream {'
    cat "$here/rust/wire_cli.rs"
  } > "$bin/wire.rs"
  program -o "$bin/wire-rust" "$bin/wire.rs"
  python3 "$here/rust/slices.py" "$bin/wire.rs" "$bin/wire-slices.rs"
  program -o "$bin/wire-rust-slices" "$bin/wire-slices.rs"
  blood wire_cli wire-blood
fi

if want relay; then
  rust --crate-type rlib --crate-name ghostty_vt -o "$bin/libghostty_stub.rlib" "$here/rust/ghostty_stub.rs"
  mkdir -p "$bin/relay-rs/relay"
  cp "$here/rust/relay_main.rs" "$bin/relay-rs/main.rs"
  cp "$src/relay.rs" "$bin/relay-rs/relay.rs"
  cp "$src/relay/graphics.rs" "$bin/relay-rs/relay/graphics.rs"
  program --extern "ghostty_vt=$bin/libghostty_stub.rlib" -o "$bin/relay-rust" "$bin/relay-rs/main.rs"
  blood relay_cli relay-blood
  # the one inline hint, taken away from blood and given to rust
  sed 's/    pub(super) fn push(/    #[inline(always)]\n&/' "$src/relay/graphics.rs" > "$bin/relay-rs/relay/graphics.rs"
  program --extern "ghostty_vt=$bin/libghostty_stub.rlib" -o "$bin/relay-rust-hint" "$bin/relay-rs/main.rs"
  mkdir -p "$bin/plain"
  cp "$here"/src/*.blood "$bin/plain/"
  sed -i '/^@inline(always)$/d' "$bin/plain/relay.blood"
  (cd "$bin/plain" && "$BLOOD" build dcb.relay_cli.main --opt 3 --lto full -o "$bin/relay-blood-plain")
fi

if want gate; then
  {
    echo '#![allow(dead_code)]'
    echo 'use std::sync::{Arc, Weak};'
    echo 'use std::time::{Duration, Instant};'
    # saving a gate needs serde and the runtime, so those two functions and their struct are left out
    sed -n '/^pub const PASTE_GAP/,/^pub enum Step/p' "$src/input.rs" | sed '$d' \
      | sed '/^#\[derive(serde::Serialize/,/^}/d; /^    pub fn snapshot/,/^    \/\/\/ Submitting input also/d'
    cat "$here/rust/gate_cli.rs"
  } > "$bin/gate.rs"
  program -o "$bin/gate-rust" "$bin/gate.rs"
  blood gate_cli gate-blood
fi

if want server; then
  # libghostty-vt.a is what core/'s own build makes from vendor/ghostty. GHOSTTY_LIB names its folder
  : "${GHOSTTY_LIB:?set GHOSTTY_LIB to the folder that holds libghostty-vt.a}"
  mkdir -p "$here/server/src/lib"
  cp "$GHOSTTY_LIB/libghostty-vt.a" "$here/server/src/lib/"
  cp "$here/src/wire.blood" "$here/src/gate.blood" "$here/server/src/"
  # the same file, except that here the screen calls into c
  sed 's/^\(\(pub \)\{0,1\}fn .*Screen.*\) {$/\1 needs { G } {/' "$here/src/relay.blood" > "$here/server/src/relay.blood"
  (cd "$here/server/src" && "$BLOOD" build --opt 3 --lto full -o "$bin/dcb-core")
fi
