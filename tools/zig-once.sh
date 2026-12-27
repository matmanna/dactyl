#!/bin/sh
# ZIG=tools/zig-once.sh for ci: does a `zig build` once and keeps what it installs, as ci does not keep core's target/
set -eu
what='' prefix='' last=''
for arg; do
  case $last in
    --prefix) prefix=$arg ;;
    --cache-dir) ;;
    *) what="$what $arg" ;;
  esac
  last=$arg
done
kept=$HOME/.cache/libghostty-vt/$(printf %s "$what" | sha256sum | cut -c1-16)
if [ ! -d "$kept" ]; then
  zig "$@"
  mkdir -p "$kept.new"
  cp -R "$prefix/." "$kept.new"
  mv "$kept.new" "$kept"
fi
mkdir -p "$prefix"
cp -R "$kept/." "$prefix"
