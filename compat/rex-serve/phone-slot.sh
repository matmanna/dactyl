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
cp "$here/dactyl-rexd" "$here/rex" "$here/snapshot.py" "$here/../rex-lua/rexlayout.py" "$here/../rex-lua/coreconn.py" "$here/../rex-lua/pastes.py" "$here/../rex-lua/hostos.py" "$out/app/"
for name in rex dactyl-rexd; do
    printf '#!/bin/sh\nexec /usr/bin/python3 -B /opt/bridge/app/%s "$@"\n' "$name" > "$out/bin/$name"
done
# no desktop window sizes these terminals, and core's default of 200x120 is unreadable on a phone
echo 'headless = "60x36"' > "$out/core.toml"
# heeler's checks on the host run awk
echo 'python3 /usr/bin/awk' > "$out/needs"
cat > "$out/start" <<'END'
#!/usr/bin/bash
set -eu
mkdir -p -m 700 "$HOME/.cache/dactyl-rexd" "$HOME/.local/state/rex/run"
# what clients ask for goes to stderr, which the sandbox keeps in its log
: >/tmp/commands.log
tail -n +1 -q -F /tmp/commands.log >&2 2>/dev/null &
/usr/local/bin/dactyl-rexd -v --socket "$HOME/.cache/dactyl-rexd/server.sock" \
    --socket "$HOME/.local/state/rex/run/server.sock" </dev/null >&2 &
for _ in {1..100}; do
    [ -S "$HOME/.local/state/rex/run/server.sock" ] && exit 0
    sleep 0.1
done
echo "dactyl-rexd did not start" >&2
exit 1
END
chmod +x "$out/start" "$out/bin/rex" "$out/bin/dactyl-rexd"
