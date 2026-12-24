#!/bin/sh
# the rust and blood stitch programs must print the same for the same pages
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="$here/../bin"
tmp=$(mktemp -d)
status=0
for lines in 200 1000 3000; do
  python3 "$here/gen.py" "$lines" > "$tmp/pages"
  "$bin/stitch-rust" "$tmp/pages" > "$tmp/rust"
  "$bin/stitch-blood" "$tmp/pages" > "$tmp/blood"
  if cmp -s "$tmp/rust" "$tmp/blood"; then
    echo "same  $lines lines per capture  $(grep -c '' "$tmp/rust") output lines"
  else
    echo "DIFF  $lines lines per capture"; diff "$tmp/rust" "$tmp/blood" | head -5; status=1
  fi
done
grep '^capture' "$tmp/rust"
rm -rf "$tmp"
exit $status
