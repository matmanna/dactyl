#!/bin/sh
# rust and blood must print the same bytes for the same generated input. odd relay and gate seeds are damaged input
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="$here/bin"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
status=0
seeds="${SEEDS:-40}"
for piece in ${1:-wire relay gate}; do
  same=0; bytes=0; seed=1
  while [ "$seed" -le "$seeds" ]; do
    python3 "$here/gen.py" "$piece-check" "$seed" > "$tmp/in"
    "$bin/$piece-rust" "$tmp/in" check > "$tmp/rust"
    "$bin/$piece-blood" "$tmp/in" check > "$tmp/blood" || true
    if cmp -s "$tmp/rust" "$tmp/blood"; then
      same=$((same + 1)); bytes=$((bytes + $(stat -c %s "$tmp/rust")))
    else
      echo "DIFF $piece seed $seed"; status=1
    fi
    seed=$((seed + 1))
  done
  echo "$piece: $same of $seeds inputs give the same output, $bytes bytes compared"
done
exit $status
