#!/bin/sh
# ext.lua under luajit and lua5.1, then against lua5.4's own libraries when it is installed
set -eu
here=$(cd "$(dirname "$0")" && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
ran=0
for lua in luajit lua5.1; do
  command -v "$lua" >/dev/null || { echo "skip $lua is not installed"; continue; }
  ran=1
  echo "== $lua"
  for f in utf8 pack table bit buffer helpers; do "$lua" "$here/$f.lua"; done
  if command -v lua5.4 >/dev/null; then
    lua5.4 "$here/cross.lua" > "$dir/real"
    "$lua" "$here/cross.lua" > "$dir/ext"
    if ! diff "$dir/real" "$dir/ext" > "$dir/diff"; then
      head -20 "$dir/diff"
      echo "FAIL ext.lua and lua5.4 differ"
      exit 1
    fi
    echo "ok   the same as lua5.4 on $(wc -l < "$dir/real") results"
  else
    echo "skip no lua5.4 to compare with"
  fi
done
if command -v luajit >/dev/null && command -v lua5.1 >/dev/null; then
  luajit "$here/bitcross.lua" > "$dir/real"
  lua5.1 "$here/bitcross.lua" > "$dir/ext"
  cmp -s "$dir/real" "$dir/ext" || { diff "$dir/real" "$dir/ext" | head -10; echo "FAIL bit and luajit differ"; exit 1; }
  echo "ok   bit the same as luajit on $(wc -l < "$dir/real") rows"
fi
[ "$ran" = 1 ] || { echo "no luajit or lua5.1" >&2; exit 1; }
