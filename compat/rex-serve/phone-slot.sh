#!/bin/sh
# writes the folder that tools/phone-test/phone-test up --bridge takes: phone-slot.sh OUTDIR
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: phone-slot.sh OUTDIR}
if [ -e "$out" ]; then
    echo "$out already exists" >&2
    exit 1
fi
mkdir -p "$out/app" "$out/bin"
cp "$here/dactyl-rexd" "$here/rex" "$here/snapshot.py" "$here/../rex-lua/rexlayout.py" "$out/app/"
for name in rex dactyl-rexd; do
    printf '#!/bin/sh\nexec /usr/bin/python3 -B /opt/bridge/app/%s "$@"\n' "$name" > "$out/bin/$name"
done
# heeler's checks on the host run awk
echo 'python3 /usr/bin/awk' > "$out/needs"
cat > "$out/start" <<'END'
#!/usr/bin/bash
set -eu
mkdir -p -m 700 "$HOME/.cache/dactyl-rexd" "$HOME/.local/state/rex/run"
/usr/local/bin/dactyl-rexd --socket "$HOME/.cache/dactyl-rexd/server.sock" \
    --socket "$HOME/.local/state/rex/run/server.sock" </dev/null >"$HOME/.cache/dactyl-rexd/log" 2>&1 &
for _ in {1..100}; do
    [ -S "$HOME/.local/state/rex/run/server.sock" ] && exit 0
    sleep 0.1
done
cat "$HOME/.cache/dactyl-rexd/log" >&2
exit 1
END
chmod +x "$out/start" "$out/bin/rex" "$out/bin/dactyl-rexd"
