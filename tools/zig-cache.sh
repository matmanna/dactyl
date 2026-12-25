#!/bin/sh
# zig for ci, used as ZIG=tools/zig-cache.sh: core's build.rs puts zig's cache under target/, which ci does not keep
# without that flag zig uses ZIG_LOCAL_CACHE_DIR
drop=
for arg; do
  shift
  if [ -n "$drop" ]; then drop=
  elif [ "$arg" = --cache-dir ]; then drop=1
  else set -- "$@" "$arg"; fi
done
exec zig "$@"
