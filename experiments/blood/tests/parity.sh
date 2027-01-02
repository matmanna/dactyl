#!/bin/sh
# runs each script here under dactyl-lua and both blood hosts and compares what they print
# the environment must already point at a throwaway dactyl-core (XDG_RUNTIME_DIR, DC_SESSION)
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
export DACTYL_LUA_DIR="$root/compat/rex-lua"
out=$(mktemp -d)
pass=0
fail=0
for script in "$here"/*.lua; do
  name=$(basename "$script" .lua)
  python3 "$root/compat/rex-lua/dactyl-lua" do "$script" 2>&1 | sed -E 's/\bt[0-9]+\b/tN/g; s/\[Errno 2\] No such file or directory: .(.*).$/no such file or directory: \1/' > "$out/$name.python"
  for host in dactyl-lua-blood dactyl-lua-blood-embed; do
    "$here/../bin/$host" do "$script" 2>&1 | sed -E 's/\bt[0-9]+\b/tN/g' > "$out/$name.$host"
    if cmp -s "$out/$name.python" "$out/$name.$host"; then
      pass=$((pass + 1)); echo "same  $name  $host  $(wc -l < "$out/$name.$host") lines"
    else
      fail=$((fail + 1)); echo "DIFF  $name  $host"; diff "$out/$name.python" "$out/$name.$host" | head -10
    fi
  done
done
rm -rf "$out"
echo "$pass same, $fail different"
[ "$fail" = 0 ]
