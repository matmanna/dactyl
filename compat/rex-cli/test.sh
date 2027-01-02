#!/usr/bin/env bash
# runs rex against a throwaway dactyl-core with its own config, state and socket folders
# usage: test.sh            folders under a new temp dir
#        REX_TEST_DIR=/path test.sh
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REX="$HERE/dactyl"
ROOT="${REX_TEST_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")}"
# short names: a unix socket path is limited to 107 bytes
D="$ROOT/r$$"
SESSION="rt"
mkdir -p "$D"/{config,state,r,home,bin,app,work}
chmod 700 "$D/r" "$D/state"
SOCK="$D/r/dactyl-core/$SESSION.sock"

command -v dcore >/dev/null || { echo "dcore not found in PATH" >&2; exit 1; }

BASE=(env -i HOME="$D/home" PATH="$D/bin:$PATH" TERM=xterm-256color SHELL=/bin/sh
  XDG_CONFIG_HOME="$D/config" XDG_STATE_HOME="$D/state" XDG_RUNTIME_DIR="$D/r"
  DACTYL_CLI_FAST="${DACTYL_CLI_FAST:-1}" DC_SESSION="$SESSION" HERDR_APP_HOME="$D/app" STUB_DIR="$D/app" CABIN="$D/c" REX_OPENER="$D/bin/opener")
NOAPP=("${BASE[@]}" REX_HERDR_APP="$D/bin/no-such-herdr-app")
APP=("${BASE[@]}" REX_HERDR_APP="$D/bin/herdr-app")
R() { "${NOAPP[@]}" "$REX" "$@"; }
RA() { "${APP[@]}" "$REX" "$@"; }
DC() { "${BASE[@]}" dcore "$@"; }
J() { python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1"; }

cat >"$D/bin/herdr-app" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >>"$STUB_DIR/calls.log"
case "$1" in
  status) cat "$STUB_DIR/status.json" ;;
  ls) cat "$STUB_DIR/ls.json" ;;
  commands) echo '[{"name":"pane.zoom","args":[{"name":"pane","required":false}],"about":"Show only this pane."}]' ;;
  do) echo '{"ok":true}' ;;
esac
EOF
cat >"$D/bin/opener" <<'EOF'
#!/bin/sh
printf '%s\n' "$1" >>"$STUB_DIR/opened.log"
EOF
cat >"$D/bin/ssh" <<'EOF'
#!/bin/sh
for last; do :; done
[ -e "$STUB_DIR/ssh-off" ] && { echo "no route" >&2; exit 255; }
echo "$*" >"$STUB_DIR/ssh-args"
# a forward: it says that it is open, as ssh -v does
case " $* " in *" -N "*)
  echo "$*" >"$STUB_DIR/forward-args"
  echo "debug1: Entering interactive session." >&2
  echo "debug1: remote forward success for: listen $(echo "$*" | sed -n 's/.* -R \([^ ]*\):\([^: ]*:[^: ]*\) .*/\1, connect \2/p')" >&2
  exec sleep 600 ;;
esac
# a machine with no dactyl-core. it has a rex server while its folder has a rex command
case " $* " in *" cabin "*)
  [ "$last" = cabin ] && last="exec sh -i"
  exec env -i HOME="$CABIN" PATH="$CABIN/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$CABIN/r" TERM=xterm-256color SHELL=/bin/sh sh -c "$last" ;;
esac
DC_SESSION=peer exec sh -c "$last"
EOF
chmod +x "$D/bin/herdr-app" "$D/bin/opener" "$D/bin/ssh"
echo '{"global":{"ctrl-shift-z":"pane.zoom","alt-h":"pane.go:left","ctrl-shift-p":{"command":"mod.open","args":{"name":"palette"}}},"terminal":{"ctrl-shift-c":"terminal.copy"}}' >"$D/app/keys.json"

PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $1"; }
eq() { if [ "$2" = "$3" ]; then ok; else bad "$1: got '$2', want '$3'"; fi; }
has() { case "$2" in *"$3"*) ok ;; *) bad "$1: '$3' not in '$(printf %s "$2" | head -c 300)'" ;; esac; }
unfocused() { if [ -n "$FN" ]; then lacks "$1" "$(last)" "\"${FN#block:}\""; else bad "$1: no block was made"; fi; }
if [ "$(uname -s)" = Darwin ]; then
  mode_of() { stat -f %Lp "$@"; }
  # it puts spaces before a count
  wc() { command wc "$@" | tr -d ' '; }
  port_of() { lsof -nP -a -p "$1" -iTCP -sTCP:LISTEN -Fn | sed -n 's/^n.*://p' | head -n 1; }
else
  mode_of() { stat -c %a "$@"; }
  port_of() { ss -Hltnp 2>/dev/null | grep "pid=$1," | awk '{print $4}' | sed 's/.*://' | head -1; }
fi
lacks() { case "$2" in *"$3"*) bad "$1: '$3' found" ;; *) ok ;; esac; }
code() { local name="$1" want="$2"; shift 2; "$@" >/dev/null 2>&1; eq "$name (exit status)" "$?" "$want"; }

SERVER_PID="$(DC server start --json | J "d['pid']" 2>/dev/null)"
BG=()
finish() {
  for p in "${BG[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
  for p in "${CABIN_PID:-}" "${CABIN_CORE:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
  if [ -n "${PEER_PID:-}" ] && kill -0 "$PEER_PID" 2>/dev/null; then
    "${BASE[@]}" DC_SESSION=peer dcore server stop >/dev/null 2>&1
    sleep 0.5
    kill -0 "$PEER_PID" 2>/dev/null && kill "$PEER_PID"
  fi
  if [ -n "${SERVER_PID:-}" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    DC server stop >/dev/null 2>&1
    sleep 0.5
    kill -0 "$SERVER_PID" 2>/dev/null && kill "$SERVER_PID"
  fi
  echo "passed $PASS, failed $FAIL (folders: $D)"
}
trap finish EXIT

[ -n "$SERVER_PID" ] || { DC server start --json; echo "could not start a throwaway dactyl-core" >&2; exit 1; }
[ -S "$SOCK" ] || { echo "throwaway server has no socket at $SOCK" >&2; exit 1; }
[ "$(DC ls --json | J "len(d['terminals'])")" = "0" ] || { echo "throwaway server is not empty, stopping" >&2; exit 1; }
cd "$D/work"

# server and identity
out="$(R server status --json)"
eq "server status address" "$(echo "$out" | J "d['address']")" "unix://$SOCK"
eq "server status pid" "$(echo "$out" | J "d['pid']")" "$SERVER_PID"
eq "ls empty" "$(R ls --json)" '{"sessions":[]}'
has "server start when running" "$(R server start --json)" '"pid":'"$SERVER_PID"
has "version" "$(R version)" "rex 0.1.0"

# rex's apps: off unless turned on, and only the linked `rex` changes
mkdir -p "$D/home/.local/bin"
L="$D/home/.local/bin/rex"
# the folders dropped from PATH below may also hold dactyl-core, as an installed dactyl's does
for c in dcore dactyl-core; do
  f="$(command -v "$c" || true)"
  [ -z "$f" ] || [ -e "$D/bin/$c" ] || ln -s "$f" "$D/bin/$c"
done
AP() { "${BASE[@]}" PATH="$D/home/.local/bin:$D/bin:$(printf %s "$PATH" | tr : '\n' | while read -r p; do [ -x "$p/rex" ] || printf '%s:' "$p"; done)" "$@"; }
eq "rex-apps is off" "$(AP "$REX" rex-apps status --json | J "(d['on'], d['problem'])")" "(False, None)"
has "rex-apps help" "$(R help rex-apps)" "rex rex-apps off"
eq "rex-apps on" "$(AP "$REX" rex-apps on --json | J "d['on']")" "True"
eq "it links rex to the cli" "$(readlink "$L")" "$REX"
has "rex version is the bridge's" "$(AP "$L" version)" "+dactyl-rexd"
has "other commands are the cli's" "$(AP "$L" ls --json)" '"sessions"'
has "server status stays the cli's by another name" "$(AP "$REX" server status --json)" "unix://$SOCK"
eq "rex-apps off" "$(AP "$L" rex-apps off --json | J "d['on']")" "False"
[ -e "$L" ] || [ -L "$L" ] && bad "off left the link it made" || ok
ln -s "$REX" "$L"
has "off: rex version is the cli's" "$(AP "$L" version)" "rex 0.1.0"
echo mine >"$D/mine" && rm "$L" && cp "$D/mine" "$L"
code "rex-apps on leaves another rex alone" 1 AP "$REX" rex-apps on
eq "it is unchanged" "$(cat "$L")" "mine"
rm "$L"
eq "version json" "$(R version --json | J "d['version']")" "0.1.0"
has "whoami" "$(R whoami --json | J "d['server']['address']")" "$SOCK"
has "help" "$(R help)" "session new"
has "help command" "$(R help split)" "--ratio"
has "command --help" "$(R ls --help)" "rex session ls"
echo "one
two" >>"$D/state/dactyl-core/$SESSION/core.log"
eq "server logs -n" "$(R server logs -n 1)" "two"
has "server logs --all" "$(R server logs --all)" "one"
eq "server logs --state-dir" "$(R server logs --state-dir "$D/state" -n 1)" "two"
"${NOAPP[@]}" "$REX" server logs -n 1 --follow >"$D/follow.log" &
FL=$!
BG+=($FL)
sleep 0.5; echo three >>"$D/state/dactyl-core/$SESSION/core.log"; sleep 0.8; kill "$FL"
eq "server logs --follow" "$(tr '\n' ' ' <"$D/follow.log")" "two three "

has "skill show" "$(R skill show)" "dactyl split"
eq "session ls" "$(R session ls --json)" '{"sessions":[]}'
has "global flags" "$(R -v --timeout 5s --color never --autostart=true server status)" "$SERVER_PID"
code "bad --color" 2 R --color loud ls
code "bad --timeout" 2 R --timeout soon ls

has "server start --env on a running server" "$(R server start --env MARK=1 2>&1 >/dev/null)" "MARK was not applied"
SECOND=("${NOAPP[@]}" DC_SESSION=s2)
SECOND_PID="$("${SECOND[@]}" "$REX" server start --env MARK=1 --json | J "d['pid']")"
[ "$SECOND_PID" != "$SERVER_PID" ] && ok || bad "server start did not start a second server"
"${SECOND[@]}" "$REX" run --shell=none --wait -- sh -c 'test "$MARK" = 1' >/dev/null; eq "server start --env reaches programs" "$?" "0"
"${SECOND[@]}" "$REX" new gone -- sleep 600 >/dev/null
"${SECOND[@]}" "$REX" server stop --discard; sleep 1
kill -0 "$SECOND_PID" 2>/dev/null && { bad "server stop left the server running"; kill "$SECOND_PID"; } || ok
code "server stop --discard with no server" 1 "${SECOND[@]}" "$REX" server stop --discard
"${SECOND[@]}" "$REX" server start >/dev/null
eq "server stop --discard leaves no terminals" "$("${SECOND[@]}" dcore ls --all --json | J "len(d['terminals'])")" "0"
"${SECOND[@]}" "$REX" server stop --if-idle; sleep 1

# a socket set in dactyl-core's own configuration
mkdir -p "$D/c3/dactyl-core"
printf 'socket = "%s/r/own.sock"\n[resume]\n' "$D" >"$D/c3/dactyl-core/config.toml"
THIRD=("${NOAPP[@]}" DC_SESSION=s3 XDG_CONFIG_HOME="$D/c3")
THIRD_PID="$("${THIRD[@]}" "$REX" server start --json | J "d['pid']")"
[ -S "$D/r/own.sock" ] && ok || bad "the third server is not at the configured socket"
eq "server status with a configured socket" "$("${THIRD[@]}" "$REX" server status --json | J "d['address']")" "unix://$D/r/own.sock"
code "autostart off with a configured socket" 0 "${THIRD[@]}" "$REX" --autostart=false ls
"${THIRD[@]}" "$REX" server stop; eq "server stop with a configured socket" "$?" "0"; sleep 1
kill -0 "$THIRD_PID" 2>/dev/null && { bad "server stop left the server at a configured socket running"; kill "$THIRD_PID"; } || ok
FOURTH=("${NOAPP[@]}" DC_SESSION= XDG_CONFIG_HOME="$D/config")
out="$("${FOURTH[@]}" "$REX" server start --json)"
FOURTH_PID="$(echo "$out" | J "d['pid']")"
eq "an empty DC_SESSION is the default one" "$(echo "$out" | J "d['address']")" "unix://$D/r/dactyl-core/default.sock"
"${FOURTH[@]}" "$REX" server stop; sleep 1
kill -0 "$FOURTH_PID" 2>/dev/null && { bad "server stop left the default server running"; kill "$FOURTH_PID"; } || ok

has "a group name lists its commands" "$(R forward)" "rex forward share"
has "session group" "$(R session)" "rex session move"

# exit statuses
code "a rex command that is not built (status)" 1 R terminfo status
has "a rex command that is not built" "$(R terminfo status 2>&1)" "rex: the command 'terminfo status' is not supported yet"
has "unknown command line" "$(R config init 2>&1)" "rex: there is no command 'config init'"
code "unknown command status" 2 R config init
code "unknown word" 2 R sessions
eq "list" "$(R list --json)" "$(R ls --json)"
for g in session window block client forward; do eq "$g list" "$(R "$g" list --json 2>&1)" "$(R "$g" ls --json 2>&1)"; done
eq "fwd" "$(R fwd ls --json)" '{"forwards":[]}'
eq "api ls" "$(R api ls -q)" "$(R api list -q)"
has "help fwd" "$(R help fwd)" "rex forward new"
has "config check without a file" "$(R config check)" "exists: no"
eq "config check --json without a file" "$(R config check --json | J "d['exists']")" "False"
code "unknown subcommand" 1 R block stream x
code "bad flag" 2 R ls --nope
code "missing target" 3 R capture -b nothere
code "no server program" 4 "${NOAPP[@]}" REX_DCORE="$D/bin/no-dcore" "$REX" ls
code "a session name that dactyl-core refuses" 2 "${NOAPP[@]}" DC_SESSION=../x "$REX" --autostart=false ls
code "autostart off" 4 "${NOAPP[@]}" DC_SESSION=absent$$ "$REX" --autostart=false ls
if command -v luajit >/dev/null; then
  code "autostart off for a script" 4 "${NOAPP[@]}" DC_SESSION=absent$$ "$REX" do --autostart=false -e 'return 1'
  eq "a script with autostart=false" "$(R do --autostart=false -e 'return 7')" "7"
fi
[ -e "$D/r/dactyl-core/absent$$.sock" ] && bad "autostart=false started a server" || ok

# sessions, windows, blocks
out="$(R new work --json --cwd "$D/work" --window main --env FOO=bar)"
SID="$(echo "$out" | J "d['session_id']")"
WID="$(echo "$out" | J "d['window_id']")"
B1="$(echo "$out" | J "d['block_ids'][0]")"
has "new session id" "$SID" "session:sp"
eq "new label" "$(echo "$out" | J "d['label']")" "work"
eq "new plain output" "$(R new plain | cut -c1-10)" "session:sp"
eq "ls json" "$(R ls --json | J "[s['label'] for s in d['sessions']]")" "['work', 'plain']"
has "ls -q" "$(R ls -q)" "$SID"
has "ls full ids" "$(R ls --short=false)" "$SID"
lacks "ls short ids" "$(R ls)" "$SID"
eq "window label" "$(R window ls -s work --json | J "d['windows'][0]['label']")" "main"

out="$(R split -s work --label logs --json -- sh -c 'echo from-logs; exec sleep 600')"
B2="$(echo "$out" | J "d['block_ids'][0]")"
eq "split anchor" "$(echo "$out" | J "d['anchor_block_id']")" "$B1"
eq "split same window" "$(echo "$out" | J "d['window_id']")" "$WID"
has "split ids" "$(echo "$out" | J "d['split_ids']")" "['split:"
out="$(R run -s work --label tests --json -- sh -c 'sleep 600')"
B3="$(echo "$out" | J "d['block_ids'][0]")"
W2="$(echo "$out" | J "d['window_id']")"
[ "$W2" != "$WID" ] && ok || bad "run did not make a new window"
eq "window count" "$(R window ls -s work -q | wc -l)" "2"
eq "window ls -A" "$(R window ls -A -q | wc -l)" "3"
eq "block ls" "$(R block ls -s work -q | tr '\n' ' ')" "$B1 $B2 $B3 "
eq "block ls -w" "$(R block ls -s work -w 2 -q)" "$B3"
eq "block ls -A" "$(R block ls -A --json | J "len(d['blocks'])")" "4"
eq "block ls --local" "$(R block ls -A --local -q | wc -l)" "4"
code "bad split direction" 2 R split -s work --split sideways
code "bad ratio" 2 R split -s work --ratio 100
eq "split with direction" "$(R split -b logs --split=below --ratio 30 --focus=false --json | J "d['window_id']")" "$WID"
eq "run --split uses the anchor's window" "$(R run -b logs --split=left --json -- sleep 600 | J "d['anchor_block_id']")" "$B2"
eq "split -w anchors on that window" "$(R split -s work -w 2 --json | J "d['anchor_block_id']")" "$B3"
eq "window new" "$(R window new -s work extra --json -- sleep 600 | J "d['label']")" "extra"
eq "window new listed" "$(R window ls -s work --json | J "[w['label'] for w in d['windows']]")" "['main', '', 'extra']"

# targets
eq "target by label, any case" "$(R session inspect WORK --json | J "d['session_id']")" "$SID"
eq "target by suffix" "$(R session inspect "${SID: -6}" --json | J "d['session_id']")" "$SID"
eq "target by full id" "$(R window inspect "$WID" --json | J "d['label']")" "main"
eq "window by position" "$(R window inspect -s work 3 --json | J "d['label']")" "extra"
eq "session from block id" "$(R window ls -s "$B1" -q | head -1)" "$WID"
R session new dup >/dev/null; R session new dup >/dev/null
code "ambiguous target" 3 R session inspect dup
has "ambiguous message" "$(R session inspect dup 2>&1)" 'Error: session target "dup" is ambiguous'
eq "context from REX_BLOCK" "$("${NOAPP[@]}" REX_BLOCK="$B2" "$REX" session inspect --json | J "d['label']")" "work"
eq "block context from REX_BLOCK" "$("${NOAPP[@]}" REX_BLOCK="$B2" "$REX" block inspect --json | J "d['label']")" "logs"
OWN=("${NOAPP[@]}" REX_BLOCK="$B2" DC_TERMINAL_ID="${B2#block:}")
eq "a terminal's own block" "$("${OWN[@]}" DC_TERMINAL_SOCKET="$SOCK" "$REX" block inspect --json | J "d['label']")" "logs"
eq "a terminal of another core lends no block" "$("${OWN[@]}" DC_TERMINAL_SOCKET=/elsewhere DC_SOCKET="$SOCK" "$REX" whoami --json | J "d['location']['block_id']")" "None"
eq "whoami names the session at the top" "$("${OWN[@]}" DC_TERMINAL_SOCKET="$SOCK" "$REX" whoami --json | J "d['session_id']")" "$SID"
eq "whoami location" "$("${NOAPP[@]}" REX_BLOCK="$B2" "$REX" whoami --json | J "d['location']['window_id']")" "$WID"

OTHER=("${NOAPP[@]}" DC_SESSION=elsewhere$$)
eq "-S socket path" "$("${OTHER[@]}" "$REX" --autostart=false -S "$SOCK" ls -q | head -1)" "$SID"
eq "-S unix:// address" "$("${OTHER[@]}" "$REX" --autostart=false -S "unix://$SOCK" ls -q | head -1)" "$SID"
eq "REX_SERVER" "$("${OTHER[@]}" REX_SERVER="$SOCK" "$REX" --autostart=false ls -q | head -1)" "$SID"
eq "REX_SESSION" "$("${NOAPP[@]}" REX_SESSION=work "$REX" window ls -q | head -1)" "$WID"
code "REX_CLIENT" 3 "${APP[@]}" REX_CLIENT=studio "$REX" do pane.zoom
eq "version without dcore" "$("${NOAPP[@]}" REX_DCORE="$D/bin/no-dcore" "$REX" version | head -1)" "rex 0.1.0 (dactyl rex-cli, dcore not found)"

# typing and reading
sleep 0.5
eq "capture --trim" "$(R capture -b logs --trim)" "from-logs"
R send -b "$B1" 'echo raw-$((2+3))'
sleep 0.3
lacks "send adds no enter" "$(R capture -b "$B1")" "raw-5"
R send-key -b "$B1" enter
sleep 0.5
has "send then send-key" "$(R capture -b "$B1")" "raw-5"
R send --submit -b "$B1" 'echo env-$FOO in $PWD'
sleep 0.6
has "submit, env and cwd" "$(R capture -b "$B1")" "env-bar in $D/work"
printf 'echo piped-$((3*3))\n' | R send -s work -w 1
sleep 0.5
has "send from stdin" "$(R capture -s work -w 1)" "piped-9"
BE="$(R split -s work --shell=none --json -- sh | J "d['block_ids'][0]")"
sleep 0.3
code "send that ends the program" 0 R send -b "$BE" 'exit
'
BR="$(R split -s work --shell=none --keep-open --json -- sh -c "stty raw -echo; echo ready; sleep 1; head -c 200000 >'$D/work/typed'" | J "d['block_ids'][0]")"
for _ in $(seq 50); do case "$(R capture -b "$BR")" in *ready*) break ;; esac; sleep 0.1; done
python3 -c 'print("0123456789" * 20000, end="")' >"$D/work/typing"
code "a long send to a program that is not reading yet" 0 R send -b "$BR" <"$D/work/typing"
R wait --for 10s "$BR"
cmp -s "$D/work/typing" "$D/work/typed" && ok || bad "a long send lost text"
R block close "$BR"
printf 'echo sub-$((6*7))\n' | R send --submit -b "$B1"
sleep 0.6
has "submit from stdin" "$(R capture -b "$B1")" "sub-42"
R block send -b "$B1" 'sleep 300'
R block send-key -b "$B1" enter
sleep 0.4
R send-key -b "$B1" ctrl+c
R send --submit -b "$B1" 'echo after-$((1+1))'
sleep 0.6
has "ctrl+c" "$(R block capture -b "$B1")" "after-2"
code "send-key --action release" 0 R send-key -b "$B1" --action release a
code "send-key --action unknown" 2 R send-key -b "$B1" --action hold a
code "physical key" 0 R send-key -b "$B1" '[KeyA]'
R send-key -b "$B1" ctrl+u
code "physical key with no name here" 1 R send-key -b "$B1" '[IntlRo]'
R send --submit -b "$B1" 'printf "\033[31mred\033[0m\n"'
sleep 0.5
has "capture vt" "$(R capture -b "$B1" --format vt | cat -v)" "^[[0m^[[38;5;1mred"
has "capture html" "$(R capture -b "$B1" --format html)" "<div"
code "capture unknown format" 2 R capture -b "$B1" --format pdf
eq "capture ends with newline" "$(R capture -b logs | tail -c 1 | od -An -c | tr -d ' ')" '\n'

# shells
out="$(R run -s work --shell sh --keep-open --json -- sh -c 'echo via-$0')"
sleep 0.8
BW="$(R run -s work --keep-open --json -- sh -c 'printf "%0250d\n" 7' | J "d['block_ids'][0]")"
sleep 0.8
eq "capture keeps the screen's rows" "$(R capture -b "$BW" --trim | grep -c 0)" "2"
eq "capture --unwrap joins them" "$(R capture -b "$BW" --trim --unwrap | grep -c 0)" "1"
has "run --shell" "$(R capture -b "$(echo "$out" | J "d['block_ids'][0]")")" "via-sh"
eq "run --shell argv" "$(R block inspect "$(echo "$out" | J "d['block_ids'][0]")" --json | J "d['command'][:3]")" "['sh', '-l', '-c']"
out="$(R run -s work --keep-open --json -- echo plain)"
eq "run goes through the login shell" "$(R block inspect "$(echo "$out" | J "d['block_ids'][0]")" --json | J "d['command'][:4]")" "['/bin/sh', '-l', '-c', 'exec \"\$@\"']"
out="$(R run -s work --interactive --keep-open --json -- sh -c 'echo flags-$-')"
eq "run --interactive argv" "$(R block inspect "$(echo "$out" | J "d['block_ids'][0]")" --json | J "d['command'][:3]")" "['/bin/sh', '-l', '-i']"
for sh in zsh fish bash; do
  command -v "$sh" >/dev/null || { echo "note: $sh not found, run --shell $sh is not checked"; continue; }
  BS="$(R run -s work --shell "$sh" --keep-open --json -- sh -c 'echo "via $1"; exit 6' x "$sh" | J "d['block_ids'][0]")"
  sleep 1.2
  has "run --shell $sh" "$(R capture -b "$BS")" "via $sh"
  R wait "$BS"; eq "run --shell $sh passes the exit status" "$?" "6"
done
BV="$("${NOAPP[@]}" COPIED=from-here "$REX" run -s work --env COPIED --env SET=x --keep-open --json -- sh -c 'echo $COPIED-$SET' | J "d['block_ids'][0]")"
sleep 0.8
eq "run --env NAME copies from this shell" "$(R capture -b "$BV" --trim)" "from-here-x"
code "run --env NAME that is not set" 2 R run -s work --env NOT_SET_ANYWHERE -- true
out="$(R run -s work --shell=none --keep-open --json -- echo direct)"
eq "run --shell=none argv" "$(R block inspect "$(echo "$out" | J "d['block_ids'][0]")" --json | J "d['command']")" "['echo', 'direct']"

# waiting
R run -s work --wait -- sh -c 'exit 5' >/dev/null; eq "run --wait status" "$?" "5"
has "run --wait prints the block first" "$(R run -s work --wait -- true)" "block:t"
BW="$(R split -s work --json -- sh -c 'sleep 1; exit 7' | J "d['block_ids'][0]")"
out="$(R wait --json "$BW")"; eq "wait status" "$?" "7"
eq "wait json" "$out" '{"exit_code":7,"error":"exit status 7"}'
R wait --for 1s logs >/dev/null; eq "wait --for timeout" "$?" "1"
code "wait unknown" 3 R wait nothere
BK="$(R new keeper --keep-open --json -- sh -c 'echo kept-output' | J "d['block_ids'][0]")"
sleep 0.8
eq "keep-open stays listed" "$(R block ls -s keeper --json | J "d['blocks'][0]['state']")" "exited"
eq "keep-open capture" "$(R capture -b "$BK" --trim)" "kept-output"
R wait "$BK"; eq "wait on exited keep-open block" "$?" "0"
has "keep-open keeps the terminal for the window to draw" "$(R api call terminal.read "{\"terminal\":\"${BK#block:}\"}")" "kept-output"
BI="$(R split -s keeper --keep-open --json -- sleep 60 | J "d['block_ids'][0]")"
sleep 0.8; (sleep 0.5; kill "$(R api call terminal.get "{\"terminal\":\"${BI#block:}\"}" | J "d['foreground']['pid']")") &
out="$(R wait --for 5s --json "$BI")"; wait $!
eq "a keep-open program ended by a signal" "$out" '{"exit_code":143,"error":"exit status 143"}'
R block close "$BI"; lacks "closing it ends its terminal" "$(R api call terminal.list)" "\"${BI#block:}\""
BX="$(R new closing --json -- sleep 600 | J "d['block_ids'][0]")"
"${NOAPP[@]}" "$REX" wait -s closing 1 --json >"$D/waitwin.out" &
WW=$!
BG+=($WW)
sleep 0.5; R block close "$BX"
wait "$WW"; eq "wait for a window by position" "$?" "0"
has "wait window json" "$(cat "$D/waitwin.out")" '{"window_id":"window:tb'
R new moving --json -- sleep 600 >/dev/null
BM="$(R window new -s moving --json -- sleep 600 | J "d['block_ids'][0]")"
start=$SECONDS
"${NOAPP[@]}" "$REX" wait --for 20s -s moving 2 &
WM=$!
BG+=($WM)
sleep 0.8; R api call terminal.label "{\"terminal\":\"${BM#block:}\",\"labels\":{\"herdr.space\":\"elsewhere\",\"herdr.tab\":\"elsewhere\"}}" >/dev/null
wait "$WM"; eq "wait for a window whose block moved away" "$?" "0"
[ $((SECONDS - start)) -lt 5 ] && ok || bad "wait did not notice the block moving away"
code "wait --for on a session that stays" 1 R wait --for 1s moving
R kill moving session:elsewhere

code "wait on a block that already closed" 3 R wait "$BW"

# renaming and inspecting
R session rename plain renamed
has "session rename" "$(R ls --json)" '"label":"renamed"'
R window rename -s work 2 second
eq "window rename" "$(R window inspect "$W2" --json | J "d['label']")" "second"
R block rename "$B3" tests2
eq "block rename" "$(R block inspect tests2 --json | J "d['block_id']")" "$B3"
eq "session inspect windows" "$(R session inspect work --json | J "len(d['windows'])")" "$(R window ls -s work -q | wc -l)"
has "block inspect methods" "$(R block inspect logs)" "format process pwd title size write input program_status ports"

# block types, methods, api
eq "block types" "$(R block types --json | J "d['block_types'][0]['flavor']")" "com.superlogical.terminal.shell"
out="$(R block new -b logs --label typed --json dev.dactyl.terminal.shell '{"argv":["sleep","600"]}')"
eq "block new" "$(R block inspect typed --json | J "d['command']")" "['sleep', '600']"
code "block new unknown flavor" 3 R block new com.example.notes.page
eq "the browser is a block type" "$(R block types --json | J "[t['title'] for t in d['block_types'] if t['flavor'] == 'dev.dactyl.browser']")" "['Browser']"
eq "block new --print gives the browser's command" "$(R block new --print dev.dactyl.browser '{"url":"localhost:3000"}' | J "(d['argv'][0].rsplit('/', 1)[1], d['argv'][1:])")" "('dactyl-browser', ['http://localhost:3000'])"
eq "browser --print takes a bare host" "$(R browser --print example.com | J "d['argv'][1:]")" "['https://example.com']"
code "browser refuses what is not an address" 1 R browser --print "two words"
eq "block settings gives the values" "$(R block settings dev.dactyl.browser --json | J "(d['values']['browser'], d['values']['profile'], sorted(d['schema']['properties']))")" "('auto', 'own', ['browser', 'profile', 'scope', 'sites'])"
eq "block settings changes one" "$(R block settings dev.dactyl.browser sites "github.com, x.org" --json | J "d['values']['sites']")" "['github.com', 'x.org']"
eq "in browser.json" "$(J "d" <"$D/config/dactyl/browser.json")" "{'sites': ['github.com', 'x.org']}"
code "block settings refuses a wrong value" 1 R block settings dev.dactyl.browser profile mine
code "block settings refuses an unknown key" 2 R block settings dev.dactyl.browser url x
eq "a block without settings has an empty schema" "$(R block settings com.superlogical.terminal.shell --json | J "d['schema']['properties']")" "{}"
code "block settings of an unknown type" 3 R block settings com.example.notes.page
rm "$D/config/dactyl/browser.json"
code "a browser block takes only url" 2 R block new --print dev.dactyl.browser '{"profile":"x"}'

# where web links open
AT() { "${NOAPP[@]}" REX_BLOCK="$1" "$REX" "${@:2}"; }
win() { AT "$1" open "$2" --among="${3:-}"; }
opened() { tail -1 "$D/app/opened.log"; }
mkdir -p "$D/page" "$D/wt/a/.git" "$D/wt/a/sub" "$D/wt/b"
cat >"$D/bin/surf" <<EOF
#!$(command -v python3)
# a page program: takes pages on its socket and writes down what it was asked
import json, os, socket, sys
os.makedirs("$D/r/dactyl-browser", mode=0o700, exist_ok=True)
s = socket.socket(socket.AF_UNIX)
s.bind(f"$D/r/dactyl-browser/{os.getpid()}.sock")
s.listen()
open("$D/page/" + sys.argv[1] + ".up", "w").close()
at = sys.argv[-1]
while True:
    c, _ = s.accept()
    asked = json.loads(c.makefile().readline())
    with open("$D/page/" + sys.argv[1], "a") as f:
        print(json.dumps(asked), file=f)
    at = asked.get("open", at)
    reply = {"ok": True, "address": at}
    if asked.get("do") == "pick" and not asked.get("send"):
        reply = {"ok": True, "tag": "h1"} if "far" not in at else {"ok": False, "why": "cancelled\\x1b[2J"}
    if asked.get("do") == "screenshot" and not asked.get("send"):
        open("$D/page/made.png", "w").write("png")
        reply = {"ok": True, "path": "$D/page/made.png", "cut": bool(asked["full"])}
    row = {"number": 2, "method": "GET", "status": 404, "type": "fetch", "size": 20, "ms": 5, "failed": None, "cached": False, "url": "http://a/x"}
    if asked.get("do") == "console":
        reply = {"ok": True, "url": at, "older": 3, "messages": [{"level": "error", "text": "no\x1b[2J room\nlog     forged", "at": "http://a/a.js:1:2", "time": 1}]}
    if asked.get("do") == "network":
        reply = {"ok": True, "url": at, "older": 0, "whole": asked["reload"], "requests": [] if asked["failed"] else [row]}
    if asked.get("do") == "request":
        reply = {"ok": True, "request": {**row, "said": "Not Found", "mime": "text/plain", "started_by": "", "request_headers": {"Cookie": "(hidden)"}, "response_headers": {}, "request_body": None, "response_body": "none", "hidden": True}}
        reply = reply if asked["number"] == 2 else {"ok": False, "why": "there is no request 9"}
    if asked.get("do") == "devtools":
        reply = {"ok": True, "open": False} if "far" not in at else {"ok": False, "why": "no\x1b[2J devtools"}
    print(json.dumps(reply), file=c.makefile("w"), flush=True)
    c.close()
EOF
chmod +x "$D/bin/surf"
block() { (cd "$1" && R "${@:2}" --json -- cat) | J "d['block_ids'][0]"; }
page() { (cd "$1" && AT "$2" split -b "$2" --shell none --json -- "$D/bin/surf" "${@:3}") | J "d['block_ids'][0]"; }
listens() { for _ in $(seq 100); do [ -e "$D/page/$1.up" ] && return; sleep 0.1; done; bad "the page program $1 did not start"; }
HERE1="$(block "$D/wt/a" session new pages)"
FAR="$(block "$D/wt/b" run -s pages)"
SAME="$(block "$D/wt/a/sub" run -s pages)"
eq "links at first" "$(R links --json | J "(d['open'], d['outside'], d['pane'], [c['value'] for c in d['choices']])")" "('dev.dactyl.browser', [], [], ['dev.dactyl.browser', 'outside'])"
eq "a click on a page of this computer starts the browser" "$(win "$HERE1" http://localhost:3000/x | J "(d['open'], d['argv'][0].rsplit('/', 1)[1], d['argv'][1:], d['title'])")" "('pane', 'dactyl-browser', ['http://localhost:3000/x'], 'Browser')"
eq "a click on any other goes to your own browser" "$(win "$HERE1" https://a.dev/x | J "d")" "{'open': 'outside'}"
eq "links prints what is set" "$(R links | tr -s ' ' | xargs)" "KEY VALUE click localhost new on pane outside open dev.dactyl.browser"
R links new off
eq "a click starts no pane when told so" "$(win "$HERE1" http://localhost:3000/x "${HERE1#block:}" | J "d")" "{'open': 'outside'}"
R links new on
code "new is on or off" 1 R links new maybe
code "click is one of a few words" 1 R links click some
rm "$D/config/dactyl/links.json"
echo '{"dactyl.links.pane": false}' >"$D/app/shared.json"
eq "the old switch still means your own browser" "$(win "$HERE1" http://localhost:3000/x | J "d")" "{'open': 'outside'}"
R links pane "docs.dev, *.wild.dev"
eq "a site for a pane goes there anyway" "$(win "$HERE1" https://docs.dev/x | J "d['open']")" "pane"
eq "a pattern with a star leaves out the host itself" "$(win "$HERE1" https://wild.dev/ | J "d['open']") $(win "$HERE1" https://x.wild.dev/ | J "d['open']")" "outside pane"
R links click all
eq "the new setting wins over the old switch" "$(win "$HERE1" https://a.dev/x | J "d['open']")" "pane"
R links outside "$(printf 'b\303\274cher.example')"
eq "a host with other letters" "$(win "$HERE1" "$(printf 'https://B\303\274cher.example/')" | J "d['open']") $(win "$HERE1" https://xn--bcher-kva.example/ | J "d['open']")" "outside outside"
R links outside "accounts.google.com, docs.dev"
eq "a site for your own browser" "$(win "$HERE1" 'https://Accounts.Google.com:443/o?x=1' | J "d['open']")" "outside"
eq "its parent is not one" "$(win "$HERE1" https://google.com/ | J "d['open']")" "pane"
eq "outside wins a tie" "$(win "$HERE1" https://docs.dev/ | J "d['open']")" "outside"
R links pane "a.docs.dev"
eq "a closer rule wins" "$(win "$HERE1" https://b.a.docs.dev/ | J "d['open']") $(win "$HERE1" https://b.docs.dev/ | J "d['open']")" "pane outside"
eq "a user name is not the host" "$(win "$HERE1" https://accounts.google.com@a.dev/ | J "d['open']")" "pane"
code "links refuses what is not a host" 1 R links outside https://x.dev/
code "links refuses a program that is not here" 1 R links open "no-such-program {url}"
code "links has no other setting" 2 R links color red
R browser https://accounts.google.com/login 2>"$D/said"
eq "browser keeps to the rule too" "$(opened)" "https://accounts.google.com/login"
has "and says why" "$(cat "$D/said")" "accounts.google.com is set to open in your own browser"
R links open "surf here"
eq "a command gets the address at its end" "$(J "d['open']" <"$D/config/dactyl/links.json")" "surf here {url}"
eq "the address stays one word" "$(win "$HERE1" 'https://a.dev/$(id) x' | J "d['argv'][4:] == ['here', 'https://a.dev/' + chr(36) + '(id) x']")" "True"
eq "open browser starts it without an address" "$(AT "$HERE1" open --among= | J "(d['argv'][3:], d['title'])")" "(['$D/bin/surf', 'here'], 'surf')"
echo '{"open": "surf here"}' >"$D/config/dactyl/links.json"
eq "also in a file written by hand" "$(win "$HERE1" https://a.dev/x | J "d['argv'][4:]")" "['here', 'https://a.dev/x']"
R links open "surf here"
cat >"$D/typed" <<'EOF'
# keys typed right after the terminal's answer, before the program runs
import os, pty, select, sys, time
pid, fd = pty.fork()
if pid == 0:
    os.environ.pop("DC_TERMINAL_ID", None)
    os.execv(sys.executable, [sys.executable, "-B", sys.argv[1], "/bin/sh", "-c", "read line; echo got $line"])
out, end = b"", time.time() + 15
while b"\x1b[c" not in out and time.time() < end:
    out += os.read(fd, 4096)
os.write(fd, b"\x1b_Gi=31;OK\x1b\\\x1b[?62;22c")
time.sleep(float(sys.argv[2]))
os.write(fd, b"hello\n")
while b"got hello" not in out and time.time() < end:
    if select.select([fd], [], [], 0.1)[0]:
        out += os.read(fd, 4096)
print(b"got hello" in out)
os.kill(pid, 9) if b"got" not in out else None
EOF
cat >"$D/starts" <<'EOF'
# a terminal that shows no images until its second or later question, or never
import os, pty, re, select, sys, time
starter, late = sys.argv[1], int(sys.argv[2])
pid, fd = pty.fork()
if pid == 0:
    os.environ.pop("DC_TERMINAL_ID", None)
    os.execv(sys.executable, [sys.executable, "-B", starter, "/bin/sh", "-c", "echo began $$ $1", "sh", "a b"])
asked, out, end = 0, b"", time.time() + 15
while not re.search(rb"began.*\n", out) and time.time() < end:
    if select.select([fd], [], [], 0.1)[0]:
        out += os.read(fd, 4096)
        while b"\x1b[c" in out:
            asked, out = asked + 1, out.split(b"\x1b[c", 1)[1]
            os.write(fd, (b"\x1b_Gi=31;OK\x1b\\" if late and asked >= late else b"") + b"\x1b[?62;22c")
print(asked == late if late else asked > 2, re.sub(rb"\s+", b" ", out).strip().decode() == f"began {pid} a b")
EOF
STARTER="$(dirname "$REX")/pagestart.py"
BROWSER_DIR="$(cd "$(dirname "$REX")/../../clients/linux/browser" && pwd)"
eq "a program starts once the terminal says it shows images" "$(timeout 30 python3 "$D/starts" "$STARTER" 3)" "True True"
eq "and starts anyway when it never does" "$(timeout 30 python3 "$D/starts" "$STARTER" 0)" "True True"
eq "keys typed while it starts reach it" "$(for wait in 0 0 0.01; do timeout 30 python3 "$D/typed" "$STARTER" $wait; done | sort | uniq -c | xargs)" "3 True"
eq "the answer itself is not taken for typed keys" "$(python3 -B -c '
import sys
sys.path.insert(0, sys.argv[1])
import pagestart
print(pagestart.REPLY.sub(b"", b"a\x1b_Gi=31;OK\x1b\\\x1b[?62;22cb"))' "$(dirname "$REX")")" "b'ab'"
eq "with no runtime folder, pages are found where the browser listens" "$(env -u XDG_RUNTIME_DIR XDG_STATE_HOME="$D/bare" python3 -B - "$(dirname "$REX")" "$BROWSER_DIR" <<'EOF'
import importlib.machinery, importlib.util, os, sys
sys.path[:0] = sys.argv[1:3]
import weblinks
loader = importlib.machinery.SourceFileLoader("pane", sys.argv[2] + "/dactyl-browser")
pane = importlib.util.module_from_spec(importlib.util.spec_from_loader("pane", loader))
loader.exec_module(pane)
open(pane.runtime_dir() + "/7.sock", "w").close()
print(weblinks.sockets() == {7: pane.runtime_dir() + "/7.sock"})
rec = {"address": "t1", "pid": 7}
print(weblinks.socket_of(rec, {7: "x"}), weblinks.socket_of({**rec, "address": "box/t1"}, {7: "x"}))
rec = {"address": "t2", "pid": 8, "argv": ["/x/dactyl-browser", "devtools", "7"]}
print(weblinks.page_behind(rec, {7: "x"}), weblinks.page_behind({**rec, "argv": ["/x/dactyl-browser", "http://7"]}, {7: "x"}), weblinks.page_behind({**rec, "argv": ["/x/dactyl-browser", "devtools", "\u00b2"]}, {7: "x"}))
EOF
)" "True
x None
x None None"
P_SAME="$(page "$D/wt/a/sub" "$SAME" same https://old.dev/)"
P_FAR="$(page "$D/wt/b" "$FAR" far https://far.dev/)"
listens same
listens far
eq "a click leaves pages in other tabs alone" "$(win "$HERE1" https://a.dev/1 "${HERE1#block:}" | J "d['open']")" "pane"
eq "browser takes the pane of the same worktree" "$(cd "$D/wt/a" && AT "$HERE1" browser https://a.dev/2)" "opened in $P_SAME"
eq "which was handed the page" "$(tail -1 "$D/page/same" | J "d")" "{'open': 'https://a.dev/2'}"
P_HERE="$(page "$D/wt/a" "$HERE1" here https://here.dev/)"
listens here
eq "the pane in the same tab comes first" "$(cd "$D/wt/a" && AT "$HERE1" browser --json https://a.dev/3 | J "d['block_ids'][0]")" "$P_HERE"
eq "a click hands it the page" "$(win "$HERE1" https://a.dev/4 "${HERE1#block:},${P_HERE#block:}" | J "(d['open'], d['terminal'])")" "('taken', '${P_HERE#block:}')"
eq "page address" "$(AT "$HERE1" page address)" "https://a.dev/4"
eq "page address of a block" "$(AT "$HERE1" page address "$P_FAR")" "https://far.dev/"
AT "$HERE1" page reload
eq "page reload" "$(tail -1 "$D/page/here" | J "d")" "{'do': 'reload'}"
AT "$HERE1" page outside
eq "page outside" "$(opened)" "https://a.dev/4"
eq "page pick prints what was picked" "$(AT "$HERE1" page pick)" '{"tag":"h1"}'
eq "page pick that ended in the pane" "$(AT "$HERE1" page pick "$P_FAR" 2>&1)" 'Error: cancelled\x1b[2J'
code "and its status" 1 AT "$HERE1" page pick "$P_FAR"
eq "page pick for the agent prints nothing" "$(AT "$HERE1" page pick --send)$(tail -1 "$D/page/here" | J "d")" "{'do': 'pick', 'send': True}"
eq "page screenshot prints the path" "$(AT "$HERE1" page screenshot)" "$D/page/made.png"
eq "page screenshot asks for a kept picture" "$(tail -1 "$D/page/here" | J "d")" "{'do': 'screenshot', 'full': False, 'keep': True}"
eq "page screenshot -o moves it" "$(cd "$D/page" && AT "$HERE1" page screenshot --full -o there.png 2>"$D/page/err")" "$D/page/there.png"
eq "and says when the page was cut" "$(cat "$D/page/there.png" "$D/page/err")" "pngthe page is larger than a picture can be, so part of it is cut off"
code "page screenshot into no folder" 3 AT "$HERE1" page screenshot -o "$D/none/a.png"
code "page screenshot with -o and --send" 2 AT "$HERE1" page screenshot --send -o a.png
mkdir -p "$D/config/dactyl/page-tools"
echo '(page) => 1' >"$D/config/dactyl/page-tools/links.js"
eq "page tool lists one's own" "$(AT "$HERE1" page tool)" "links"
AT "$HERE1" page tool links --send
eq "page tool names it" "$(tail -1 "$D/page/here" | J "d")" "{'do': 'tool', 'name': 'links', 'send': True}"
eq "page console prints it without control characters or forged lines" "$(AT "$HERE1" page console 2>"$D/said")" "$(printf 'error   no[2J room\n        log     forged  (http://a/a.js:1:2)')"
eq "and says what it left out" "$(cat "$D/said")" "3 older messages are left out"
AT "$HERE1" page console --errors -n 5 >/dev/null 2>&1
eq "page console asks for errors, and for so many" "$(tail -1 "$D/page/here" | J "d")" "{'do': 'console', 'errors': True, 'count': 5}"
eq "page network" "$(AT "$HERE1" page network 2>"$D/said" | tail -1 | tr -s ' ')" "2 GET 404 fetch 20 B 5 ms http://a/x"
eq "and that requests may be missing" "$(grep -c -e --reload "$D/said")" "1"
eq "page network --reload has all of them" "$(AT "$HERE1" page network --reload --json 2>&1 | J "(d['whole'], len(d['requests']))")" "(True, 1)"
eq "page network --failed with none" "$(AT "$HERE1" page network --reload --failed 2>&1)" "no request failed"
has "page network --request" "$(AT "$HERE1" page network --request 2)" "status: 404 Not Found"
eq "what signs a person in is not asked for" "$(tail -1 "$D/page/here" | J "d")" "{'do': 'request', 'number': 2, 'private': False}"
AT "$HERE1" page network --request 2 --private >/dev/null
eq "without --private" "$(tail -1 "$D/page/here" | J "d['private']")" "True"
code "page network with a request that is not there" 1 AT "$HERE1" page network --request 9
code "page network --request with a word" 2 AT "$HERE1" page network --request two
TWO="$(printf '\302\262')"
code "page network --request with a raised two" 2 AT "$HERE1" page network --request "$TWO"
code "page network --lines with one" 2 AT "$HERE1" page network --lines "$TWO"
code "page console --lines with none" 2 AT "$HERE1" page console --lines 0
code "page devtools --ratio with one" 2 AT "$HERE1" page devtools --ratio "$TWO"
code "page network --private alone" 2 AT "$HERE1" page network --private
eq "page devtools closes them" "$(AT "$HERE1" page devtools)$(tail -1 "$D/page/here" | J "d")" "{'do': 'devtools'}"
eq "page devtools that did not open" "$(AT "$HERE1" page devtools "$P_FAR" 2>&1)" 'Error: no\x1b[2J devtools'
code "page devtools with no such side" 2 AT "$HERE1" page devtools --split sideways
code "page address of a block with no page" 3 AT "$HERE1" page address "$HERE1"
NEW="$(cd "$D/wt/a" && AT "$HERE1" browser --new --json https://a.dev/5 | J "d['block_ids'][0]")"
case "$NEW" in "$P_HERE" | "$P_SAME" | "") bad "browser --new starts another: got '$NEW'" ;; *) ok ;; esac
R block close "$P_HERE" "$NEW" "$P_SAME"
sleep 1
NEXT="$(cd "$D/wt/a" && AT "$HERE1" browser --json https://a.dev/6 | J "d['block_ids'][0]")"
case "$NEXT" in "$P_FAR" | "") bad "a page pane of another project is not taken: got '$NEXT'" ;; *) ok ;; esac
AT "$HERE1" open https://a.dev/7
eq "open without a window uses your own browser" "$(opened)" "https://a.dev/7"
cat >"$D/bin/opener2" <<'EOF'
#!/bin/sh
echo "$1 ${BROWSER:-unset}" >>"$STUB_DIR/opened.log"
EOF
chmod +x "$D/bin/opener2"
"${NOAPP[@]}" REX_OPENER="$D/bin/opener2" BROWSER=rex-open "$REX" open https://a.dev/8
eq "the opener is not sent back here" "$(opened)" "https://a.dev/8 unset"
"${NOAPP[@]}" REX_OPENER="$D/bin/opener2" BROWSER=firefox "$REX" open https://a.dev/9
eq "another BROWSER is left alone" "$(opened)" "https://a.dev/9 firefox"
"${NOAPP[@]}" REX_OPENER="$D/bin/no-opener" "$REX" open https://a.dev/10 2>"$D/said"
eq "an opener that is not there" "$? $(cat "$D/said")" "1 rex: could not open https://a.dev/10"
rm "$D/bin/surf"
AT "$HERE1" browser https://a.dev/11 2>"$D/said"
eq "browser does what a click does when the program is gone" "$(opened) $(grep -c 'surf was not found' "$D/said")" "https://a.dev/11 1"
eq "a program that is gone is named, and the page goes outside" "$(win "$HERE1" https://a.dev/ | J "(d['open'], d['problem'])")" "('outside', 'surf was not found on this computer')"
echo '{"open": 3' >"$D/config/dactyl/links.json"
has "a broken links.json is named" "$(R links 2>&1)" "links.json is not valid json"
echo '{"open": 3, "outside": ["x y", "ok.dev"], "color": 1}' >"$D/config/dactyl/links.json"
eq "a wrong part gets its default" "$(R links --json | J "(d['open'], d['outside'], len(d['problems']))")" "('dev.dactyl.browser', ['ok.dev'], 3)"
W="$(R run -s pages --shell none --json -- sh -c "'$REX' page state loading; exec sleep 600" | J "d['block_ids'][0]")"
label() { R api call terminal.get "{\"terminal\":\"${W#block:}\"}" | J "$1"; }
for _ in $(seq 20); do [ "$(label "'dactyl.page' in d['labels']")" = True ] && break; sleep 0.25; done
eq "page state is kept with the program's process id" "$(label "d['labels'].get('dactyl.page') == 'loading %d' % (d.get('foreground') or d)['pid']")" "True"
code "page state takes three words" 2 AT "$W" page state busy
code "page state is for a program in a terminal" 1 R page state ready
cat >"$D/bin/closer" <<EOF
#!$(command -v python3)
# ends as the browser does
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("pane", "$BROWSER_DIR/dactyl-browser")
pane = importlib.util.module_from_spec(importlib.util.spec_from_loader("pane", loader))
loader.exec_module(pane)
pane.close_pane()
EOF
chmod +x "$D/bin/closer"
GOES="$(R run -s pages --shell none --json -- /bin/sh -c '"$0"; exec sleep 600' "$D/bin/closer" | J "d['block_ids'][0]")"
STAYS="$(R run -s pages --shell none --json -- /bin/sh -c "'$D/bin/closer'; exec sleep 600" | J "d['block_ids'][0]")"
state_of() { R api call terminal.get "{\"terminal\":\"${1#block:}\"}" | J "d['state']"; }
for _ in $(seq 40); do [ "$(state_of "$GOES")" = finished ] && break; sleep 0.25; done
eq "a pane made for the browser goes with it, a shell it was started from stays" "$(state_of "$GOES") $(state_of "$STAYS")" "finished live"
R block close "$STAYS"
rm -f "$D/config/dactyl/links.json" "$D/app/shared.json"
: >"$D/app/opened.log"
R block close "$HERE1" "$FAR" "$SAME" "$P_FAR" "$NEXT" "$W" >/dev/null 2>&1

# block plugins
mkdir -p "$D/config/dactyl"
cat >"$D/config/dactyl/init.lua" <<'EOF'
rex.plugin{ name = "ticker", command = { "/bin/sh", "-c", 'echo "tag=$DACTYL_BLOCK_OPTIONS"; exec sleep 600' },
  settings = { key = "hidden-value" }, flavors = { "test.ticker" } }
rex.plugin{ name = "off", command = { "/bin/true" }, enabled = false }
EOF
eq "plugin in block types" "$(R block types --json | J "[t['plugin'] for t in d['block_types'] if t['flavor'] == 'test.ticker']")" "['ticker']"
eq "plugin creator" "$(R api call block_creator.list | J "[c['plugin'] for c in d['creators'] if c.get('availability') is None and 'plugin' in c]")" "['ticker']"
BP="$(R block new -b logs --json test.ticker '{"n":7}' | J "d['block_ids'][0]")"
sleep 1
has "plugin block gets its options" "$(R block capture -b "$BP")" 'tag={"n": 7}'
eq "a plugin block is labelled with its title" "$(R api call terminal.list | J "[t['labels'].get('dactyl.block') for t in d['terminals'] if t['address'] == '${BP#block:}']")" "['Ticker']"
before="$(R block ls --all -q | wc -l)"
eq "block new --print gives the program" "$(R block new --print test.ticker '{"n":8}' | J "(d['argv'][4], d['argv'][-1])")" "('test.ticker', '{\"n\": 8}')"
eq "and starts nothing" "$(R block ls --all -q | wc -l)" "$before"
code "block new --print of an unknown type" 3 R block new --print com.example.notes.page
code "block new --print of a shell" 2 R block new --print com.superlogical.terminal.shell
has "disabled plugin is unavailable" "$(R block new -b logs dactyl.plugin.off 2>&1)" "block_unavailable"
has "restart of a disabled plugin" "$(R api call server.plugin_restart '{"name":"off"}' 2>&1)" "plugin_disabled"
code "plugin restart of an unknown name" 3 R api call server.plugin_restart '{"name":"nobody"}'
code "plugin restart" 0 R api call server.plugin_restart '{"name":"ticker"}'
sleep 1
has "the block stays after a restart" "$(R block capture -b "$BP")" 'tag={"n": 7}'
has "server status lists plugins" "$(R server status)" "plugin: ticker: running"
has "config check lists plugins" "$(R config check)" "plugins: 2"
lacks "config check omits plugin settings" "$(R config check --json)" "hidden-value"
eq "config reload" "$(R config reload --json | J "(d['generation'] > 0, d['diagnostics'])")" "(True, [])"
echo 'rex.plugin{' >"$D/config/dactyl/init.lua"
code "config reload of a broken file" 1 R config reload
R block close "$BP"
rm "$D/config/dactyl/init.lua"
eq "block call process" "$(R block call -b logs process | J "d['foreground']['name']")" "sleep"
R block call -b "$B1" write '{"data":"echo called-$((5+5))\n"}' >/dev/null
sleep 0.5
has "block call write and format" "$(echo '{"trim":true}' | R block call -b "$B1" format - | J "d['content']")" "called-10"
eq "do terminal method" "$(R do com.superlogical.terminal.process -b logs | J "d['foreground']['name']")" "sleep"
eq "do terminal method, old prefix" "$(R do dev.dactyl.terminal.size -b logs | J "d['columns'] > 0")" "True"
for m in reset clear; do
  eq "block call $m" "$(R block call -b logs $m)" "{}"
done
eq "do terminal method reset" "$(R do com.superlogical.terminal.reset -b logs)" "{}"
eq "block call resize" "$(R block call -b logs resize '{"columns":90,"rows":30}' | J "(d['columns'], d['rows'])")" "(90, 30)"
eq "block call set_theme" "$(R block call -b logs set_theme '{"foreground":"#ffffff"}')" "{}"
eq "block call modes" "$(R block call -b logs modes | J "d['alt_screen']")" "False"
eq "block call program_resume_records" "$(R block call -b logs program_resume_records | J "d['records']")" "[]"
has "block inspect lists them all" "$(R block inspect logs --json)" "program_resume_records"
code "block call unknown method" 1 R block call -b logs nope
NAMED="$(R new "$(printf 'a\033]0;b\007c')" --json -- sleep 600 | J "d['session_id']")"
eq "control characters in a name are written out" "$(R session inspect "$NAMED" | sed -n 's/^label  *//p')" 'a\x1b]0;b\x07c'
eq "and in ls" "$(R ls | grep -cF 'a\x1b]0;b\x07c')" 1
lacks "and in a table" "$(R window ls -A; R block ls -A)" "$(printf '\033')"
R kill "$NAMED"
has "actions" "$(R actions --json)" "com.superlogical.terminal.write"
eq "actions list arguments" "$(R actions --json | J "[a['args'] for a in d['actions'] if a['name'].endswith('terminal.resize')][0][0]")" "{'name': 'columns', 'required': True}"
has "api list" "$(R api list -q)" "terminal.list"
has "api list has rex's methods" "$(R api list -q)" "session.new_window"
eq "api list names a method once" "$(R api list -q | sort | uniq -d)" ""
eq "every rex method listed has a type for each field" "$(R api list --json | J "[m['name'] for m in d['methods'] if 'args_schema' in m and any(p['type'] not in ('string','number','boolean','object','array') for p in m['args_schema']['properties'].values())]")" "[]"
has "api describe a rex method" "$(R api describe session.new_split)" "anchor_id"
eq "api describe a rex method, json" "$(R api describe session.move_window --json | J "d['args_schema']['required']")" "['window_id']"
has "api describe" "$(R api describe terminal.kill)" "Method: terminal.kill"
eq "api describe json" "$(R api describe terminal.kill --json | J "d['name']")" "terminal.kill"
code "api describe unknown" 3 R api describe nope.nope
eq "api call" "$(R api call server.status | J "d['pid']")" "$SERVER_PID"
eq "api call args" "$(R api call terminal.get "{\"terminal\":\"${B1#block:}\"}" | J "d['address']")" "${B1#block:}"
printf '#!/bin/sh\necho "$@"\n' >"$D/bin/lua-stand-in"; chmod +x "$D/bin/lua-stand-in"
LUA=("${NOAPP[@]}" REX_LUA="$D/bin/lua-stand-in" "$REX")
eq "do -e is handed to the lua runner" "$("${LUA[@]}" do -e 'return 1' --json)" "do -e return 1 --json"
eq "do SCRIPT is handed over" "$("${LUA[@]}" do ./layout.lua branch=main)" "do ./layout.lua branch=main"
eq "do custom action is handed over" "$("${LUA[@]}" -v do dev_layout branch=main)" "do dev_layout branch=main"

# events
"${NOAPP[@]}" "$REX" events --all --json >"$D/events-all.log" 2>&1 &
BG+=($!)
"${NOAPP[@]}" "$REX" events --json >"$D/events-server.log" 2>&1 &
BG+=($!)
"${NOAPP[@]}" "$REX" events -s work >"$D/events-work.log" 2>&1 &
BG+=($!)
sleep 0.6
R new evs -- sh -c 'sleep 0.5; exit 3' >/dev/null
BE="$(R split -s work --json -- sh -c 'sleep 0.5; exit 4' | J "d['block_ids'][0]")"
sleep 2
all="$(cat "$D/events-all.log")"
has "event session_created" "$all" '{"type":"session_created","payload":{"session":{"session_id":"session:sp'
has "event block_created" "$all" '"type":"block_created","payload":{"block_id":"block:t'
has "event child_exited" "$all" '"name":"child_exited","payload":{"exit_code":3,"error":"exit status 3"}'
has "event block_closed" "$all" '"reason":"exit"'
has "event session_destroyed" "$all" '{"type":"session_destroyed","payload":{"session_id":"session:sp'
BKE="$(R new kept-ev --keep-open --json -- true | J "d['block_ids'][0]")"
sleep 0.8
lacks "keep-open block is not closed by its exit" "$(grep "$BKE\"" "$D/events-all.log")" "block_closed"
"${NOAPP[@]}" "$REX" events --all --json >"$D/events-late.log" 2>&1 &
EL=$!
BG+=($EL)
sleep 1
R block close "$BKE"
sleep 0.6
has "closing it sends block_closed" "$(grep "$BKE\"" "$D/events-all.log")" '"reason":"request"'
eq "and child_exited only once" "$(grep "$BKE\"" "$D/events-all.log" | grep -c child_exited)" "1"
has "block_closed also when it had ended before the events were followed" "$(grep "$BKE\"" "$D/events-late.log")" '"reason":"request"'
kill $EL
has "server scope has sessions" "$(cat "$D/events-server.log")" "session_created"
lacks "server scope has no block events" "$(cat "$D/events-server.log")" "block_event"
has "session scope, readable lines" "$(cat "$D/events-work.log")" "child_exited {\"exit_code\":4"
lacks "session scope leaves other sessions out" "$(cat "$D/events-work.log")" "exit_code\":3"

# events from what a program writes, and clients attaching
"${NOAPP[@]}" "$REX" events --all --json >"$D/events-extra.log" 2>&1 &
EX=$!
BG+=($EX)
"${NOAPP[@]}" "$REX" events --all --json --clipboard-text >"$D/events-clip.log" 2>&1 &
EC=$!
BG+=($EC)
sleep 0.6
BX="$(R new extras --json -- sh -c 'sleep 0.5; printf "\a\033]9;done\007\033]9;4;1;40\007\033]52;c;aGVsbG8=\007"; sleep 60' | J "d['block_ids'][0]")"
sleep 1.2
DC attach "${BX#block:}" </dev/null >/dev/null 2>&1 &
AT=$!
BG+=($AT)
if command -v script >/dev/null; then
  "${BASE[@]}" timeout 3 script -qc "dcore attach ${BX#block:}" /dev/null </dev/null >/dev/null 2>&1 &
  SC=$!
  sleep 1.5
  has "client ls --all lists an attached client" "$(R client ls --all --json)" '"kind":"cli"'
  eq "client ls hides it" "$(R client ls --json)" '{"clients":[]}'
  wait "$SC"
  sleep 0.5
fi
extra="$(cat "$D/events-extra.log")"
has "event bell" "$extra" '"name":"bell"'
has "event notification" "$extra" '"name":"desktop_notification","payload":{"title":"","body":"done"}'
has "event progress" "$extra" '"name":"progress_report","payload":{"state":"set","progress":40}'
has "event clipboard has no contents" "$extra" '"name":"clipboard_written","payload":{}'
lacks "no clipboard contents by default" "$extra" 'hello'
has "events --clipboard-text" "$(cat "$D/events-clip.log")" '"name":"clipboard_written","payload":{"text":"hello"}'
if command -v script >/dev/null; then
  has "event client joined" "$extra" '{"type":"client_joined"'
  has "event client connected" "$extra" '"type":"client_connected"'
  has "event client disconnected" "$extra" '"type":"client_disconnected"'
  has "event client left" "$extra" '{"type":"client_left"'
fi
kill "$EX" "$EC" "$AT" 2>/dev/null
R kill extras >/dev/null

# the window, through a stand-in that records what it is asked
T1="${B1#block:}"; T2="${B2#block:}"
echo "{\"space\":\"${SID#session:}\",\"tab\":\"${WID#window:}\",\"focused_pane\":\"p2\"}" >"$D/app/status.json"
echo "{\"spaces\":[{\"id\":\"${SID#session:}\",\"tabs\":[{\"id\":\"${WID#window:}\",\"terminals\":[{\"terminal\":\"$T1\",\"pane\":\"p1\"},{\"terminal\":\"$T2\",\"pane\":\"p2\"}]}]}]}" >"$D/app/ls.json"
echo '{"tabs":{"'"${WID#window:}"'":{"zoomed":"p1"}}}' >"$D/app/view.json"
last() { tail -n 1 "$D/app/calls.log"; }
eq "default block is the window's focused pane" "$(RA block inspect --json | J "d['block_id']")" "$B2"
eq "default session is the window's" "$(RA session inspect --json | J "d['label']")" "work"
RA focus left; eq "focus direction" "$(last)" 'do pane.go {"direction": "left"}'
RA focus logs; eq "focus block" "$(last)" "do pane.focus {\"terminal\": \"$T2\"}"
RA focus -s work 2; eq "focus window" "$(last)" "do tab.select {\"id\": \"${W2#window:}\"}"
RA block focus "$B1"; eq "block focus" "$(last)" "do pane.focus {\"terminal\": \"$T1\"}"
RA window focus next; eq "window focus next" "$(last)" "do tab.select {\"id\": \"${W2#window:}\"}"
RA window focus -s work second; eq "window focus" "$(last)" "do tab.select {\"id\": \"${W2#window:}\"}"
RA zoom -b logs; eq "zoom" "$(last)" 'do pane.zoom {"pane": "p2"}'
RA zoom "$B1" --off; eq "zoom --off when zoomed" "$(last)" 'do pane.zoom {"pane": "p1"}'
RA zoom "$B1" --on
eq "zoom --on when already zoomed sends nothing" "$(grep -c 'do pane.zoom' "$D/app/calls.log")" "2"
RA swap "$B1" logs; eq "swap" "$(last)" 'do pane.swap {"pane": "p1", "target": "p2"}'
code "swap across windows" 0 RA swap "$B1" "$B3"
eq "swap across windows moves them" "$(R block inspect "$B3" --json | J "d['window_id']")" "$WID"
RA swap "$B1" "$B3"
RA do pane.split direction=right; eq "do window command" "$(last)" 'do pane.split {"direction": "right"}'
RA -C dactyl do tab.select index=2 --json >/dev/null; eq "do typed args" "$(last)" 'do tab.select {"index": 2}'
RA do app.theme --args '{"name":"dactyl"}'; eq "do --args" "$(last)" 'do app.theme {"name": "dactyl"}'
code "unknown client" 3 RA -C studio do pane.zoom
eq "client ls" "$(RA client ls --json | J "d['clients'][0]['client_id']")" "client:dactyl-window"
eq "client ls -q" "$(RA client ls -q)" "client:dactyl-window"
eq "client ls -s the shown session" "$(RA client ls -s work -q | wc -l)" "1"
eq "client ls -s another session" "$(RA client ls -s keeper -q | wc -l)" "0"
eq "client ls without a window" "$(R client ls --json)" '{"clients":[]}'
eq "client inspect" "$(RA client inspect --json | J "d['actions'][0]['name']")" "pane.zoom"
eq "actions -C" "$(RA -C dactyl actions --json | J "d['actions'][0]['args'][0]['name']")" "pane"
RA app "$D/work"; eq "app FOLDER with the window open" "$(last)" "do tab.new {\"folder\": \"$D/work\"}"
RA block zoom -b logs; eq "block zoom" "$(last)" 'do pane.zoom {"pane": "p2"}'
RA block swap logs "$B1"; eq "block swap" "$(last)" 'do pane.swap {"pane": "p2", "target": "p1"}'
code "window command without a window" 4 R focus left
BEFORE="$(R block ls -s work -w "$WID" -q | grep -B1 -x "$B2" | head -1)"
RA focus prev; eq "focus prev" "$(last)" "do pane.focus {\"terminal\": \"${BEFORE#block:}\"}"

# the window's document decides names and order when it lists a session
DOC="{\"spaces\":[{\"id\":\"zz\",\"name\":\"ghost\",\"tabs\":[]},{\"id\":\"${SID#session:}\",\"name\":\"From Window\",\"tabs\":[{\"id\":\"${W2#window:}\",\"name\":\"tab two\",\"root\":{}},{\"id\":\"${WID#window:}\",\"name\":\"\",\"root\":{\"type\":\"row\",\"children\":[{\"type\":\"block\",\"content\":{\"terminal\":\"$T2\"}},{\"type\":\"block\",\"content\":{\"terminal\":\"$T1\"}}]}}]}]}"
ver="$(R api call doc.get '{"name":"herdr-app"}' | J "d['version']")"
R api call doc.set "{\"name\":\"herdr-app\",\"version\":$ver,\"value\":$DOC}" >/dev/null
eq "document names the session" "$(R ls --json | J "d['sessions'][0]['label']")" "From Window"
eq "document orders windows" "$(R window ls -s "$SID" --json | J "[w['label'] for w in d['windows']][:2]")" "['tab two', 'main']"
eq "document orders blocks" "$(R block ls -s "$SID" -w "$WID" -q | head -2 | tr '\n' ' ')" "$B2 $B1 "
RA session rename "$SID" again; eq "rename goes to the window" "$(last)" "do space.rename {\"id\": \"${SID#session:}\", \"name\": \"again\"}"
RA window rename "$W2" t2; eq "window rename goes to the window" "$(last)" "do tab.rename {\"id\": \"${W2#window:}\", \"name\": \"t2\"}"
RA session move "$SID" --index 1; eq "session move" "$(last)" "do space.move {\"id\": \"${SID#session:}\", \"index\": 1}"
RA window move "$W2" --after "$WID"; eq "window move --after" "$(last)" "do tab.move {\"id\": \"${W2#window:}\", \"index\": 2}"
RA window move "$WID" --index 99; eq "window move --index past the end works" "$?" "0"
eq "window move --index past the end" "$(last)" "do tab.move {\"id\": \"${WID#window:}\", \"index\": $(R window ls -s "$SID" -q | wc -l)}"
code "window move needs one place" 2 RA window move "$W2" --index 1 --before "$WID"
code "rename of a window session without the window" 0 R session rename "$SID" again
eq "it renames the space in the document" "$(R api call doc.get '{"name":"herdr-app"}' | J "[s['name'] for s in d['value']['spaces'] if s['id'] == '${SID#session:}'][0]")" "again"
RA new named --window first >/dev/null
has "new names the session in the window" "$(cat "$D/app/calls.log")" '"name": "named"}'
has "new names the first window in the window" "$(cat "$D/app/calls.log")" '"name": "first"}'
ver="$(R api call doc.get '{"name":"herdr-app"}' | J "d['version']")"
R api call doc.set "{\"name\":\"herdr-app\",\"version\":$ver,\"value\":null}" >/dev/null
eq "label is back without the document" "$(R session inspect "$SID" --json | J "d['label']")" "again"

# keymap, open, hosts
eq "keymap" "$(R keymap --json | J "[b['action'] for b in d['bindings'] if b['keys']==['ctrl+shift+z']]")" "['pane.zoom']"
eq "keymap args" "$(R keymap --json | J "[b['args'] for b in d['bindings'] if b['keys']==['alt+h']]")" "['left']"
eq "keymap scope" "$(R keymap --json | J "[b['mode'] for b in d['bindings'] if b['action']=='terminal.copy']")" "['terminal']"
has "keymap table" "$(R keymap)" "mod.open"
lacks "keymap has no block column without block bindings" "$(R keymap)" "BLOCK TYPE"
mkdir -p "$D/config/dactyl"
cat >"$D/config/dactyl/init.lua" <<'EOF'
rex.block_type{ name = "test.pad.page", draw = function() end,
  methods = { rename = { title = "Rename", keys = "r", args = { name = "string" }, run = function() end } } }
rex.bind("n", "test.pad.page.rename")
EOF
has "keymap block column" "$(R keymap)" "BLOCK TYPE"
eq "actions list a block type's methods" "$(R actions --json | J "[a['args'] for a in d['actions'] if a['name'].endswith('.rename')]")" "[[{'name': 'name', 'required': True}]]"
eq "keymap block binding" "$(R keymap --json | J "[(b['keys'], b['action']) for b in d['bindings'] if b.get('block_type') == 'test.pad.page']")" "[(['n'], 'rename')]"
eq "block types lists default keys" "$(R block types --json | J "[(k['key'], k['action'], k['title']) for t in d['block_types'] if t['flavor'] == 'test.pad.page' for k in t['keys']]")" "[('r', 'rename', 'Rename')]"
eq "block creator lists default keys" "$(R api call block_creator.list | J "[c['api']['keys'][0]['key'] for c in d['creators'] if c['name'] == 'test.pad']")" "['r']"
rm "$D/config/dactyl/init.lua"
echo hi >"$D/work/note.txt"
R open https://example.com/login note.txt
eq "open url" "$(head -1 "$D/app/opened.log")" "https://example.com/login"
eq "open file" "$(tail -1 "$D/app/opened.log")" "$D/work/note.txt"
ln -s "$REX" "$D/bin/rex-open"
"${NOAPP[@]}" "$D/bin/rex-open" mailto:someone@example.com
eq "rex-open" "$(tail -1 "$D/app/opened.log")" "mailto:someone@example.com"
eq "hosts" "$(R hosts --json)" '{"hosts":[]}'
eq "hosts list" "$(R hosts list --json)" '{"hosts":[]}'
code "hosts add needs ssh" 1 R hosts add studio https://studio.example:7443
code "hosts edit needs a change" 2 R hosts edit studio
code "hosts remove unknown" 1 R hosts remove studio

# files: the server is this machine, so :path is a path under its home
mkdir -p "$D/work/site/css"; echo a >"$D/work/a.txt"; echo b >"$D/work/site/css/x.css"
R cp a.txt :docs/
eq "cp to the server" "$(cat "$D/home/docs/a.txt")" "a"
R cp -r site :docs/
eq "cp -r" "$(cat "$D/home/docs/site/css/x.css")" "b"
R cp ':docs/*.txt' "$D/work/back.txt"
eq "cp from the server, pattern" "$(cat "$D/work/back.txt")" "a"
has "cp --progress" "$(R cp --progress a.txt :docs/again.txt 2>&1)" "a.txt -> $D/home/docs/again.txt"
code "cp directory needs -r" 2 R cp site :other/
code "cp both sides local" 2 R cp a.txt b.txt
code "cp missing source" 1 R cp ':docs/none*' .
code "cp to an unknown host" 3 R cp a.txt web:/var/www/
hidden() { find "$D/home" "$D/work" /tmp -maxdepth 4 -name '.rex-cp.*' -user "$(id -un)" 2>/dev/null; }
echo c >"$D/home/docs/site/css/kept.css"; echo b2 >"$D/work/site/css/x.css"
R cp -r site :docs/
eq "cp -r merges into a folder" "$(cat "$D/home/docs/site/css/x.css" "$D/home/docs/site/css/kept.css" | tr '\n' ' ')" "b2 c "
mkdir -p "$D/work/odd/site" "$D/work/odd/new"; echo f >"$D/work/odd/site/css"; echo n >"$D/work/odd/new/n"
code "cp of a file over a directory" 1 R cp -r odd/new odd/site :docs/
[ -e "$D/home/docs/new" ] && bad "a refused cp left something" || ok
ln -s a.txt "$D/work/link"; mkfifo "$D/work/odd/new/pipe"; ln -s n "$D/work/odd/new/ln"
R cp link :docs/linked
eq "cp follows a link that is a source" "$([ -L "$D/home/docs/linked" ] || cat "$D/home/docs/linked")" "a"
R cp -r odd/new :docs/
eq "cp keeps links inside and skips a fifo" "$(readlink "$D/home/docs/new/ln") $(ls "$D/home/docs/new" | tr '\n' ' ')" "n ln n "
# two copies of `in` in a row: links first, then a folder or files where the links are
mkdir -p "$D/out" "$D/work/two/links/in" "$D/work/two/folder/in/sub" "$D/work/two/files/in"
echo kept >"$D/out/f"
ln -s "$D/out" "$D/work/two/links/in/sub"; ln -s "$D/out/f" "$D/work/two/links/in/f"; ln -s "$D/out/none" "$D/work/two/links/in/none"
echo new >"$D/work/two/folder/in/sub/f"; echo new >"$D/work/two/folder/in/sub/g"
for f in sub f none; do echo new >"$D/work/two/files/in/$f"; done
# NAME FROM TO FOLDER: FROM holds links, folder and files, and FOLDER is where TO is on this disk
two() {
  R cp -r "$2/links/in" "$3/"
  eq "$1: links are copied" "$(readlink "$4/in/sub")" "$D/out"
  has "$1: a folder does not replace a link" "$(R cp -r "$2/folder/in" "$3/" 2>&1)" "in/sub: a directory cannot replace a link"
  eq "$1: the link stays" "$(readlink "$4/in/sub")" "$D/out"
  R cp -r "$2/files/in" "$3/"
  eq "$1: a file replaces a link" "$(for f in sub f none; do [ -L "$4/in/$f" ] || cat "$4/in/$f"; done | tr '\n' ' ')" "new new new "
  eq "$1: nothing outside the destination changed" "$(ls "$D/out") $(cat "$D/out/f")" "f kept"
}
two "cp twice" two :two "$D/home/two"
eq "cp leaves no hidden folder" "$(hidden)" ""

# forwards
python3 -m http.server 0 --bind 127.0.0.1 --directory "$D/work" >"$D/http.log" 2>&1 &
BG+=($!)
HTTP_PID=$!
sleep 0.8
PORT="$(port_of "$HTTP_PID")"
if [ -n "$PORT" ]; then
  "${NOAPP[@]}" "$REX" forward new -L "0:127.0.0.1:$PORT" -R "$D/work/fw.sock:127.0.0.1:$PORT" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  out="$(R forward ls --json)"
  eq "forward ls" "$(echo "$out" | J "sorted(f['direction'] for f in d['forwards'])")" "['client -> server', 'server -> client']"
  eq "forward state" "$(echo "$out" | J "d['forwards'][0]['state']")" "active"
  LP="$(echo "$out" | J "[f['listen'] for f in d['forwards'] if f['direction'].startswith('client')][0]")"
  eq "forward -L carries tcp" "$(curl -s "http://$LP/a.txt")" "a"
  eq "forward -R to a socket" "$(curl -s --unix-socket "$D/work/fw.sock" http://x/a.txt)" "a"
  FID="$(R forward ls -q | head -1)"
  R forward close "$FID"
  eq "forward close one" "$(R forward ls -q | wc -l)" "1"
  R forward close --all
  sleep 0.8
  kill -0 "$FW" 2>/dev/null && bad "forward new still runs after close --all" || ok
  [ -e "$D/work/fw.sock" ] && bad "forward left its socket" || ok
  FREE="$(python3 -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1])")"
  "${NOAPP[@]}" "$REX" forward open "localhost:$PORT" -b 127.0.0.1 -p "$FREE" -s "$SID" --url-only >"$D/fp.out" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  eq "forward open --bind --port" "$(cat "$D/fp.out")" "http://127.0.0.1:$FREE"
  eq "forward ls -s" "$(R forward ls -s "$SID" -q | wc -l)" "1"
  eq "forward ls -s other session" "$(R forward ls -s keeper -q | wc -l)" "0"
  kill "$FW"; sleep 0.4
  "${NOAPP[@]}" "$REX" forward open "$PORT" --url-only >"$D/fo.out" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  has "forward open prints a url" "$(cat "$D/fo.out")" "http://127.0.0.1:"
  eq "forward open carries tcp" "$(curl -s "$(cat "$D/fo.out")/a.txt")" "a"
  kill "$FW"; sleep 0.5
  eq "forward open cleans up on TERM" "$(R forward ls -q | wc -l)" "0"
  "${NOAPP[@]}" "$REX" forward share "http://127.0.0.1:$PORT/a.txt" >"$D/fs.out" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  eq "forward share" "$(curl -s "$(cat "$D/fs.out")")" "a"
  kill "$FW"; wait "$FW"; eq "stopped forward status" "$?" "130"
  # python -m http.server looks up a name before it listens. on the mac runner it did not listen within 26 s
  WEB='import functools, http.server as h, socketserver, sys
socketserver.TCPServer(("127.0.0.1", 0), functools.partial(h.SimpleHTTPRequestHandler, directory=sys.argv[1])).serve_forever()'
  BP="$(R run -s "$SID" --label web --json -- python3 -c "$WEB" "$D/work" | J "d['block_ids'][0]")"
  for _ in $(seq 40); do [ "$(R block call -b web ports 2>/dev/null | J "len(d['ports'])")" = 1 ] && break; sleep 0.25; done
  eq "block call ports" "$(R block call -b web ports | J "len(d['ports'])")" "1"
  "${NOAPP[@]}" "$REX" forward open web --url-only >"$D/fb.out" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  eq "forward open BLOCK" "$(curl -s "$(cat "$D/fb.out")/a.txt")" "a"
  kill "$FW"
  echo '{"forward_id":"forward:0000deadbeef","pid":1,"direction":"client -> server","listen":"127.0.0.1:1","connect":"127.0.0.1:2","session_id":null}' >"$D/state/dactyl-rex/forwards/0000deadbeef.json"
  eq "forward ls shows an orphan" "$(R forward ls --json | J "[f['state'] for f in d['forwards'] if f['forward_id'].endswith('deadbeef')]")" "['orphaned']"
  R forward close --orphaned
  eq "forward close --orphaned" "$(R forward ls -q | grep -c deadbeef)" "0"
  echo keep >"$D/work/plain.txt"
  python3 -c "import socket,sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])" "$D/work/old.sock"
  code "forward new -L on a file" 1 timeout 5 "${NOAPP[@]}" "$REX" forward new -L "$D/work/plain.txt:127.0.0.1:$PORT"
  code "forward new -R on a file" 1 timeout 5 "${NOAPP[@]}" "$REX" forward new -R "$D/work/plain.txt:127.0.0.1:$PORT"
  eq "the file is kept" "$(cat "$D/work/plain.txt")" "keep"
  "${NOAPP[@]}" "$REX" forward new -L "$D/work/old.sock:127.0.0.1:$PORT" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  eq "forward new replaces a socket nobody listens on" "$(curl -s --unix-socket "$D/work/old.sock" http://x/a.txt)" "a"
  kill "$FW"
  chmod 755 "$D/state/dactyl-rex/forwards"
  for how in "share $FREE -b *" "open $FREE --url-only -b *" "new -L *:0:127.0.0.1:$FREE" "new -L :0:127.0.0.1:$FREE" "share $FREE"; do
    set -f
    # shellcheck disable=SC2086
    "${NOAPP[@]}" "$REX" forward $how >/dev/null 2>"$D/fi.err" &
    FW=$!
    set +f
    BG+=($FW)
    sleep 0.8
    case "$how" in
      "share $FREE") eq "forward $how says nothing" "$(cat "$D/fi.err")" "" ;;
      *) has "forward $how says so" "$(cat "$D/fi.err")" "listens on every network interface, not only this computer" ;;
    esac
    eq "forward state is this user's only" "$(mode_of "$D/state/dactyl-rex/forwards" "$D"/state/dactyl-rex/forwards/*.json | tr '\n' ' ')" "700 600 "
    kill "$FW"; wait "$FW"
  done
  "${NOAPP[@]}" "$REX" -v forward new -L "$D/work/o"$'\033'"dd.sock:127.0.0.1:$FREE" 2>"$D/fi.err" &
  FW=$!
  BG+=($FW)
  sleep 0.8
  has "-v notes write control characters out" "$(cat "$D/fi.err")" "/work/o\\x1bdd.sock -> "
  kill "$FW"; wait "$FW"
  ODD="http://127.0.0.1:$FREE/"$'\033'"[2J"
  has "a script gets the text as it is" "$("${NOAPP[@]}" timeout 1 "$REX" forward open "$ODD" --url-only)" $'/\033[2J'
  if command -v script >/dev/null; then
    OUT="$("${NOAPP[@]}" ODD="$ODD" script -qec "timeout 1 '$REX' forward open \"\$ODD\" --url-only" /dev/null </dev/null)"
    has "a terminal gets control characters written out" "$OUT" '/\x1b[2J'
    lacks "and not as they are" "$OUT" $'\033[2J'
  fi
  mv "$D/state/dactyl-rex/forwards" "$D/state/elsewhere"; ln -s "$D/state/elsewhere" "$D/state/dactyl-rex/forwards"
  has "forward state is not kept through a link" "$(R forward ls 2>&1)" "not a folder of yours"
  rm "$D/state/dactyl-rex/forwards"
  code "forward new needs -L or -R" 2 R forward new
  code "bad forward spec" 2 R forward new -L nonsense
  DF="$(R forward new --detach -L "$FREE:127.0.0.1:$PORT")"
  eq "forward new --detach returns while it runs" "$(R forward ls | grep -c "^$DF  active")" "1"
  eq "and carries tcp" "$(curl -s "http://127.0.0.1:$FREE/a.txt")" "a"
  has "--detach says why it could not start" "$(R forward new --detach -L "$FREE:127.0.0.1:$PORT" 2>&1)" "Address already in use"
  R forward close "$DF"
else
  bad "could not find the scratch http server's port (ss or lsof missing?)"
fi

# completion
R completion bash >"$D/c.bash"; bash -n "$D/c.bash" && ok || bad "bash completion does not parse"
has "bash completion words" "$(cat "$D/c.bash")" "forward"
if command -v zsh >/dev/null; then R completion zsh >"$D/_rex"; zsh -n "$D/_rex" && ok || bad "zsh completion does not parse"; else echo "note: zsh not found, its completion script is not syntax checked"; fi
if command -v fish >/dev/null; then R completion fish >"$D/rex.fish"; "${BASE[@]}" fish -n "$D/rex.fish" && ok || bad "fish completion does not parse"; else echo "note: fish not found, its completion script is not syntax checked"; fi
comp() { bash -c '. "$1"; shift; COMP_WORDS=("$@"); COMP_CWORD=$(($# - 1)); _rex; echo "${COMPREPLY[*]}"' x "$D/c.bash" "$@"; }
eq "bash completes a flag" "$(comp rex run --sp)" "--split"
eq "bash completes a flag of a subcommand, for dactyl too" "$(comp dactyl session move --b)" "--before"
eq "bash completes a subcommand" "$(comp rex session mo)" "move"
if command -v fish >/dev/null; then eq "fish completes a flag" "$("${BASE[@]}" fish -N -c "source $D/rex.fish; complete -C 'rex run --sp'")" "--split"; fi
has "completion nu" "$(R completion nu)" 'export extern "rex session" [command?: string@"nu-complete rex session"'
has "completion powershell" "$(R completion powershell)" "Register-ArgumentCompleter -Native -CommandName rex"
command -v nu >/dev/null || echo "note: nu not found, its completion script is not syntax checked"
command -v pwsh >/dev/null || echo "note: pwsh not found, its completion script is not syntax checked"

# the agent skill, in this run's own home only
H="$D/home"
case "$H" in "$ROOT"/*) ok ;; *) bad "scratch home is not under the test folder"; exit 1 ;; esac
[ "$("${BASE[@]}" sh -c 'echo "$HOME|${CLAUDE_CONFIG_DIR:-}|${CODEX_HOME:-}"')" = "$H||" ] && ok || { bad "skill tests would leave the scratch home"; exit 1; }
SK="$H/.claude/skills/rex/SKILL.md"
state() { R skill status --json | J "[i['state'] for i in d['items'] if i['agent']=='$1' and i['item']=='$2'][0]"; }
eq "skill status before" "$(state claude skill) $(state claude hook) $(state pi hook)" "missing missing unsupported"
R skill setup --agent claude --dry-run >/dev/null
[ -e "$H/.claude" ] && bad "--dry-run wrote files" || ok
mkdir -p "$H/.claude"
echo '{"model":"x","hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"mine.sh"}]}]}}' >"$H/.claude/settings.json"
code "skill setup" 0 R skill setup --agent claude
has "skill installed under rex" "$(cat "$SK")" "name: rex"
settings() { python3 -c "import json,sys; d=json.load(open('$H/.claude/settings.json')); print($1)"; }
eq "setup keeps other settings and hooks" "$(settings "d['model'], d['hooks']['SessionStart'][0]['hooks'][0]['command'], len(d['hooks']['SessionStart'])")" "x mine.sh 2"
eq "skill status after" "$(state claude skill) $(state claude hook)" "current current"
eq "setup twice changes nothing" "$(R skill setup --agent claude --json | J "sorted({i['action'] for i in d['items']})")" "['unchanged']"
has "the hook runs whoami in a dactyl terminal" "$(settings "d['hooks']['SessionStart'][1]['hooks'][0]['command']")" "dactyl whoami"
code "the hook does nothing outside a dactyl terminal" 0 "${BASE[@]}" sh -c "$(settings "d['hooks']['SessionStart'][1]['hooks'][0]['command']")"
R skill setup --agent claude --session-naming >/dev/null
has "session naming on" "$(cat "$SK")" "session rename"
R skill setup --agent claude >/dev/null
has "a second setup keeps the choice" "$(cat "$SK")" "session rename"
R skill setup --agent claude --session-naming=false >/dev/null
lacks "session naming off" "$(cat "$SK")" "session rename"
echo edited >>"$SK"
eq "an edited skill is outdated" "$(state claude skill)" "outdated"
R skill setup --agent claude >/dev/null
eq "setup updates it" "$(state claude skill)" "current"
echo keep >"$H/.claude/skills/rex/notes.txt"
R skill remove >/dev/null
eq "remove takes our skill and hook" "$([ -e "$SK" ] && echo there) $(settings "d['model'], [h['command'] for g in d['hooks']['SessionStart'] for h in g['hooks']]")" " x ['mine.sh']"
eq "remove leaves other files" "$(cat "$H/.claude/skills/rex/notes.txt")" "keep"
echo "someone else's skill" >"$SK"
eq "a foreign skill" "$(state claude skill)" "foreign"
code "setup reports the conflict" 1 R skill setup --agent claude
R skill remove >/dev/null
eq "foreign file is untouched by setup and remove" "$(cat "$SK")" "someone else's skill"
R skill setup --agent claude --force >/dev/null
eq "--force replaces it" "$(state claude skill)" "current"
R skill remove >/dev/null
echo "target" >"$D/work/target.md"
mkdir -p "$H/.claude/skills/rex"; ln -s "$D/work/target.md" "$SK"
R skill setup --agent claude >/dev/null 2>&1; R skill remove >/dev/null
eq "a link is not written through or removed" "$(cat "$D/work/target.md") $(readlink "$SK")" "target $D/work/target.md"
R skill setup --agent claude --force >/dev/null
eq "--force replaces the link itself" "$(cat "$D/work/target.md") $([ -L "$SK" ] && echo link || echo file)" "target file"
R skill remove >/dev/null
echo 'not json' >"$H/.claude/settings.json"
R skill setup --agent claude >/dev/null 2>&1
eq "unreadable settings are left alone" "$(cat "$H/.claude/settings.json") $(state claude hook)" "not json unreadable"
R skill remove >/dev/null
rm "$H/.claude/settings.json"
R skill setup --agent codex --agent opencode >/dev/null
eq "other agents" "$(cd "$H" && ls .agents/skills/rex/SKILL.md .codex/hooks.json ../config/opencode/skills/rex/SKILL.md 2>/dev/null | wc -l)" "3"
# before 0.1.0-beta.15 pi had a copy of its own
mkdir -p "$H/.pi/agent/skills"; mv "$H/.agents/skills/rex" "$H/.pi/agent/skills/rex"
eq "pi's own copy is outdated" "$(state pi skill) $(state omp skill)" "outdated missing"
R skill setup --agent pi --agent omp >/dev/null
eq "pi and omp use the shared one" "$(state pi skill) $(state omp skill) $(ls "$H/.pi/agent/skills")" "current current "
R skill setup --agent pi --session-naming >/dev/null
mv "$H/.agents/skills/rex" "$H/.pi/agent/skills/rex"
R skill setup --agent pi >/dev/null
has "the choice in pi's own copy is kept" "$(cat "$H/.agents/skills/rex/SKILL.md")" "session rename"
mv "$H/.agents/skills/rex" "$H/.pi/agent/skills/rex"
mkdir -p "$H/.agents/skills/rex"; echo "someone's" >"$H/.agents/skills/rex/SKILL.md"
eq "a foreign shared skill shows" "$(state pi skill)" "foreign"
R skill setup --agent codex --agent pi >/dev/null
eq "pi keeps its copy when the shared one is someone's own" "$(cat "$H/.agents/skills/rex/SKILL.md") $(ls "$H/.pi/agent/skills/rex")" "someone's SKILL.md"
rm -r "$H/.agents/skills/rex" "$H/.pi/agent/skills"
ln -s "$H/.agents/skills" "$H/.pi/agent/skills"
R skill setup --agent pi >/dev/null
eq "a skills folder linked to the shared one keeps the skill" "$(state pi skill) $(ls "$H/.agents/skills/rex")" "current SKILL.md"
rm "$H/.pi/agent/skills"
mkdir -p "$H/.pi/agent/skills/rex"; echo "someone's" >"$H/.pi/agent/skills/rex/SKILL.md"
R skill setup --agent pi >/dev/null
eq "a skill of someone's own stays in pi's folder" "$(cat "$H/.pi/agent/skills/rex/SKILL.md")" "someone's"
rm -r "$H/.pi/agent/skills/rex"
R skill remove >/dev/null
eq "remove all" "$(cd "$H" && ls .agents/skills/rex/SKILL.md ../config/opencode/skills/rex/SKILL.md .pi/agent/skills/rex/SKILL.md 2>/dev/null | wc -l)" "0"
mkdir -p "$D/work/repo/.git" "$D/work/outside"
"${NOAPP[@]}" env -C "$D/work/repo" "$REX" skill setup --project --agent claude >/dev/null
[ -f "$D/work/repo/.claude/skills/rex/SKILL.md" ] && ok || bad "--project did not write into the repository"
"${NOAPP[@]}" env -C "$D/work/repo" "$REX" skill remove --project >/dev/null
rm -rf "$D/work/repo/.claude"; ln -s "$D/work/outside" "$D/work/repo/.claude"
"${NOAPP[@]}" env -C "$D/work/repo" "$REX" skill setup --project --agent claude --force >/dev/null 2>&1
eq "--project never writes through a link out of the repository" "$(ls -A "$D/work/outside" | wc -l)" "0"
code "--project outside a repository" 1 R skill setup --project --agent claude
code "bad agent" 2 R skill setup --agent emacs

# another machine: the stand-in ssh runs a second throwaway core in the same folders
R hosts add box ssh://me@box.example:2222; eq "hosts add" "$?" "0"
[ -S "$D/r/dactyl-core/peer.sock" ] && PEER_PID="$("${BASE[@]}" DC_SESSION=peer dcore server status --json | J "d['pid']")"
out="$(R hosts list --json)"
eq "hosts list label" "$(echo "$out" | J "d['hosts'][0]['label']")" "box"
eq "hosts list endpoint" "$(echo "$out" | J "d['hosts'][0]['endpoints']")" "['ssh://me@box.example:2222']"
has "hosts table" "$(R hosts)" "ssh://me@box.example:2222"
out="$(R new far --host box --json -- sh -c 'echo on-box; sleep 600')"
BF="$(echo "$out" | J "d['block_ids'][0]")"
has "new --host" "$BF" "block:box/t"
eq "block ls -H" "$(R block ls -A -H box -q)" "$BF"
lacks "block ls --local" "$(R block ls -A --local -q)" "$BF"
sleep 0.6
eq "capture on another machine" "$(R capture -b "$BF" --trim)" "on-box"
eq "-S machine lists its sessions only" "$(R -S box ls --json | J "[s['label'] for s in d['sessions']]")" "['far']"
has "-S machine starts there" "$(R -S box new far2 --json -- sleep 600 | J "d['block_ids'][0]")" "block:box/t"
eq "rex.server on another machine" "$(R do "$HERE/../rex-lua/tests/remote.lua" 2>&1)" '"ok"'
# forwards to it. test_forward.py has the rest
out="$(R -S box forward new --detach --json -L 0:localhost:80)"
eq "a forward to a machine by its name" "$(echo "$out" | J "[(f['state'], f['machine'], f['target']) for f in d['forwards']]")" "[('active', 'box', 'me@box.example:2222')]"
has "it goes to the machine's address" "$(cat "$D/app/forward-args")" ":localhost:80 -p 2222 -- me@box.example"
has "forward share goes the other way" "$(R -S box forward share --detach -p 8123 5173)" "127.0.0.1:8123"
has "with -R" "$(cat "$D/app/forward-args")" "-R 127.0.0.1:8123:localhost:5173 -p 2222 -- me@box.example"
eq "-S lists a machine's own" "$(R -S box forward ls -q | wc -l) $(R -S ssh://other forward ls -q | wc -l)" "2 0"
has "forward ls names the machine" "$(R forward ls)" "box"
BOX_ID="$("${NOAPP[@]}" dcore machine ls --json | J "[m['id'] for m in d['machines'] if m['name'] == 'box'][0]")"
eq "or by its id" "$(R -S "$BOX_ID" forward ls -q | wc -l)" "2"
code "forward to a machine that is not there" 3 R -S nowhere forward new -L 0:localhost:80
code "forward ls of one" 3 R -S nowhere forward ls
code "--json goes with --detach" 2 R -S box forward new --json -L 0:localhost:80
has "a block of another machine" "$(R -S box forward open web 2>&1)" "name the port"
R -S box forward close --all
eq "forward close --all" "$(R forward ls -q | wc -l)" "0"
# cp there and back. the stand-in's home is the same folder
printf 'x%.0s' $(seq 9000) >"$D/work/big"; for _ in 1 2 3 4 5 6 7 8 9 10; do cat "$D/work/big" "$D/work/big" >"$D/work/big2"; mv "$D/work/big2" "$D/work/big"; done
echo '; touch owned' >"$D/work/q'\"; \$(touch owned) z"; chmod 750 "$D/work/a.txt"
R cp a.txt big "q'\"; \$(touch owned) z" box:far/in/
eq "cp to a machine" "$(cat "$D/home/far/in/a.txt")" "a"
eq "cp to a machine keeps the mode" "$(mode_of "$D/home/far/in/a.txt")" "750"
cmp -s "$D/work/big" "$D/home/far/in/big" && ok || bad "cp of 9 MB to a machine"
eq "cp to a machine, awkward name" "$(cat "$D/home/far/in/q'\"; \$(touch owned) z")" "; touch owned"
R -S box cp -r odd/new :far/renamed
eq "cp -r with -S to a new name" "$(readlink "$D/home/far/renamed/ln") $(cat "$D/home/far/renamed/n")" "n n"
code "cp to a machine, file over a directory" 1 R cp -r odd/new a.txt box:far/renamed/n/
mkdir -p "$D/home/far/m/site"; echo old >"$D/home/far/m/site/css"
code "cp to a machine, directory over a file" 1 R cp -r odd/new site box:far/m/
[ -e "$D/home/far/m/new" ] && bad "a refused cp to a machine left something" || ok
code "cp to a machine, two sources to a name" 1 R cp a.txt big box:far/one
mkdir "$D/work/got"
# the python 3.9 that comes with macos cannot check what an archive holds, and cp says so
if python3 -c 'import tarfile; tarfile.tar_filter' 2>/dev/null; then GETS=1; else GETS=; echo "note: this python cannot copy from a machine, those checks are left out"; fi
if [ -n "$GETS" ]; then
R cp 'box:far/in/*' "$D/work/got"
eq "cp from a machine, pattern" "$(ls "$D/work/got" | wc -l) $(cat "$D/work/got/a.txt")" "3 a"
cmp -s "$D/work/big" "$D/work/got/big" && ok || bad "cp of 9 MB from a machine"
else
has "cp from a machine with an older python" "$(R cp 'box:far/in/*' "$D/work/got" 2>&1)" "needs a newer python"
fi
code "cp from a machine, directory needs -r" 1 R cp box:far/renamed "$D/work/got"
[ -z "$GETS" ] || R cp -r box:far/renamed "$D/work/got/"
[ -z "$GETS" ] || eq "cp -r from a machine" "$(readlink "$D/work/got/renamed/ln") $(cat "$D/work/got/renamed/n")" "n n"
code "cp from a machine, missing" 1 R cp 'box:far/none*' "$D/work/got"
two "cp twice to a machine" two box:far/two "$D/home/far/two"
R cp -r two box:far/from
mkdir "$D/work/got/two"
[ -z "$GETS" ] || two "cp twice from a machine" box:far/from "$D/work/got/two" "$D/work/got/two"
R cp "box:far/in/\$(touch owned)*" "$D/work/got" 2>/dev/null
[ -e "$D/work/owned" ] || [ -e "$D/home/owned" ] && bad "a name was run by a shell" || ok
eq "cp with machines leaves no hidden folder" "$(hidden)" ""

# a machine's own layout, changed from here
there() { "${NOAPP[@]}" DC_SESSION=peer "$REX" "$@"; }
rooms() { there ls --json | python3 -c 'import json, sys; print([s["label"] for s in json.load(sys.stdin)["sessions"] if s["label"] in ("mill", "barn")])'; }
tabs_of() { there window ls -s "$1" --json | J "[w['label'] for w in d['windows']]"; }
runs() { there api call terminal.list '{"all":true}' | J "sorted((t['address'], t.get('pid')) for t in d['terminals'] if t['address'] in ('$MA', '$MB', '$MC'))"; }
MA="$(there new mill --window one --json -- sleep 600 | J "d['block_ids'][0][6:]")"
MB="$(there window new -s mill two --json -- sleep 600 | J "d['block_ids'][0][6:]")"
MC="$(there new barn --window three --json -- sleep 600 | J "d['block_ids'][0][6:]")"
OURS="$(R api call doc.get '{"name":"herdr-app"}')" RUNS="$(runs)"
UNDO="$(R -S box window move two -s mill --to barn --json)"
eq "window move --to on a machine" "$(tabs_of mill) $(tabs_of barn)" "['one'] ['three', 'two']"
eq "its blocks are named as they are from here" "$(echo "$UNDO" | J "d['block_ids']")" "['block:box/$MB']"
echo "$UNDO" | R -S box window restore
eq "window restore on a machine" "$(tabs_of mill) $(tabs_of barn)" "['one', 'two'] ['three']"
UNDO="$(R -S box window join two -s mill right "block:box/$MA" --json)"
eq "window join on a machine" "$(tabs_of mill) $(R -S box window inspect one -s mill --json | J "d['block_ids']")" "['one'] ['block:box/$MA', 'block:box/$MB']"
has "the block remembers its window there" "$(there api call terminal.list '{"all":true}' | J "[t['labels'].get('dactyl.was_tab') for t in d['terminals'] if t['address'] == '$MB']")" "\"beside\": \"$MA\""
R -S box block part "block:box/$MB" --to barn --label later
eq "block part --to on a machine" "$(tabs_of mill) $(tabs_of barn)" "['one'] ['three', 'later']"
R -S box window move later -s barn --index 1
eq "window move --index on a machine" "$(tabs_of barn)" "['later', 'three']"
UNDO="$(R -S box window move one -s mill --to barn --json)"
eq "a session there that gives its last window closes" "$(rooms)" "['barn']"
echo "$UNDO" | R -S box window restore
eq "and comes back" "$(rooms)" "['mill', 'barn']"
eq "no program ended" "$(runs)" "$RUNS"
eq "the layout here stays as it was" "$(R api call doc.get '{"name":"herdr-app"}')" "$OURS"
code "window move --to on a machine needs a session of it" 3 R -S box window move one -s mill --to "$SID"
for n in 1 2 3 4; do there window new -s mill "w$n" -- sleep 600 >/dev/null; done
WRITERS=()
for n in 1 2 3 4; do R -S box window move "w$n" -s mill --to barn & WRITERS+=($!); there window new -s mill "x$n" -- sleep 600 >/dev/null; done
for p in "${WRITERS[@]}"; do wait "$p"; done
eq "two sides that change a layout at once lose nothing" "$(there window ls -s barn --json | J "sorted(w['label'] for w in d['windows'])") $(there window ls -s mill --json | J "sorted(w['label'] for w in d['windows'])")" "['later', 'three', 'w1', 'w2', 'w3', 'w4'] ['one', 'x1', 'x2', 'x3', 'x4']"
there kill mill barn
[ -z "$GETS" ] || eq "cp checks an archive's names" "$(cd "$D/work" && python3 -B - "$(dirname "$REX")" <<'EOF'
import io, os, sys, tarfile, tempfile
sys.path.insert(0, sys.argv[1])
import machinecp
FILE, SYM, HARD, DIR = tarfile.REGTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE


def run(*members):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, kind, link in members:
            m = tarfile.TarInfo(name)
            m.type, m.linkname, m.size, m.mode = kind, link, 3 if kind == FILE else 0, 0o755
            tar.addfile(m, io.BytesIO(b"new"))
    data.seek(0)
    with tempfile.TemporaryDirectory() as top:
        victim = os.path.join(top, "victim")
        with open(victim, "w") as f:
            f.write("old")
        os.mkdir(top + "/to")
        try:
            with tarfile.open(fileobj=data) as tar:
                tar.extractall(top + "/to", filter=machinecp.inside())
            said = "ok"
        except machinecp.CopyError:
            said = "no"
        with open(victim) as f:
            return said if f.read() == "old" and sorted(os.listdir(top)) == ["to", "victim"] else "WROTE"


print(run((".", DIR, ""), ("a", FILE, ""), ("b", HARD, "a"), ("c", SYM, "/etc"), ("d", DIR, ""), ("d/e", FILE, "")),
      run(("../victim", FILE, "")), run(("/tmp/rex-cp-x", FILE, "")), run(("l", SYM, ".."), ("l/victim", FILE, "")),
      run(("l", HARD, "../victim"), ("l", FILE, "")), run(("l", SYM, "../victim"), ("l", FILE, "")),
      run(("l", SYM, "../victim"), ("h", HARD, "l"), ("h", FILE, "")), run(("a", FILE, ""), ("a", FILE, "")))
EOF
)" "ok no no no no no no no"
R hosts edit box --label box2
eq "hosts check" "$(R hosts check box2 --json | J "d['hosts'][0]['status']")" "reachable"
code "hosts check unknown" 3 R hosts check nothere
eq "hosts edit --label" "$(R hosts --json | J "d['hosts'][0]['label']")" "box2"
R kill far far2
R hosts remove box2
eq "hosts remove" "$(R hosts --json)" '{"hosts":[]}'

# blocks that name a host, as rex 1.1 has them. the endpoint can name the socket of a rex server
AT=ssh://far.example/run/user/1000/rex/server.sock
FAR="$(R do "$HERE/../rex-lua/tests/hosts.lua" "at=$AT" 2>&1 | tr -d '"')"
has "blocks on another host" "$FAR" "session:sp"
lacks "ssh is not given the socket's path" "$(cat "$D/app/ssh-args")" "server.sock"
eq "hosts list has rex's host" "$(R hosts list --json | J "(d['hosts'][0]['host']['label'], d['hosts'][0]['host']['endpoints'])")" "('far', ['$AT'])"
FH="$(R hosts list --json | J "d['hosts'][0]['id']")"
eq "block ls names the host" "$(R block ls -s "$FAR" --json | J "[(b['host'], b['availability']['state']) for b in d['blocks']]")" "[('$FH', 'available')]"
cat >"$D/work/hear.lua" <<'EOF'
local function tell(name) return function(ctx, ev) rex.log("info", table.concat({ name, ctx.session_id, ev.block_id, ev.host or "-", ev.availability and ev.availability.state or "-" }, " ")) end end
rex.on("block_created", tell("created"))
rex.on("block_availability_changed", tell("availability"))
EOF
"${NOAPP[@]}" "$REX" do --all --timeout 5s --for 40s "$D/work/hear.lua" >"$D/work/heard" 2>&1 &
BG+=($!)
HEAR=$!
heard() { for _ in $(seq 100); do grep -q "$1" "$D/work/heard" && return 0; sleep 0.1; done; return 1; }
sleep 1.5
R api call session.new_window "{\"session_id\":\"$FAR\",\"layout\":{\"block\":{\"flavor\":\"com.superlogical.terminal.shell\",\"host\":\"$FH\"}}}" >/dev/null
heard "created.$FAR.block:far/.*$FH" && ok || bad "block_created names the host: $(cat "$D/work/heard")"
touch "$D/app/ssh-off"
kill -9 "$PEER_PID"
heard "availability.$FAR.block:far/.*unavailable" && ok || bad "block_availability_changed: $(cat "$D/work/heard")"
eq "a lost host's blocks keep their places" "$(R block ls -s "$FAR" --json | J "[(b['host'], b['availability']['state']) for b in d['blocks']]")" "[('$FH', 'unavailable'), ('$FH', 'unavailable')]"
eq "ls counts them" "$(R ls --json | J "[s['label'] for s in d['sessions'] if s['session_id'] == '$FAR']")" "['waits']"
ASK="{\"session_id\":\"$FAR\",\"layout\":{\"block\":{\"flavor\":\"com.superlogical.terminal.shell\",\"host\":\"far\"}}}"
has "a new block there says why not" "$(R api call session.new_window "$ASK" 2>&1)" "host far has not been reached"
FB="$(R block ls -s "$FAR" -q | tail -1)"
rm "$D/app/ssh-off"
R hosts check far >/dev/null
PEER_PID="$("${BASE[@]}" DC_SESSION=peer dcore server status --json | J "d['pid']")"
heard "availability.$FAR.block:far/.*[^n]available" && ok || bad "the host came back: $(cat "$D/work/heard")"
kill "$HEAR" 2>/dev/null
has "and so did its blocks" "$(R block ls -s "$FAR" --json)" "\"block_id\":\"$FB\""
touch "$D/app/ssh-off"
kill -9 "$PEER_PID"
for _ in $(seq 50); do R hosts --json | grep -q '"unreachable"' && break; sleep 0.1; done
R kill "$FAR"
lacks "a session on a lost host can be closed" "$(R ls --json)" "$FAR"
rm "$D/app/ssh-off"
R hosts check far >/dev/null
PEER_PID="$("${BASE[@]}" DC_SESSION=peer dcore server status --json | J "d['pid']")"
R hosts remove far
eq "an endpoint is forgotten with its host" "$(R api call doc.get '{"name":"rex-hosts"}' | J "d['value']")" "{}"

# a host with a rex server and no dactyl-core. dactyl-rexd answers as that server, on a dactyl-core that the host does not show
mkdir -p "$D/c/bin" "$D/c/r/rex" "$D/c/s"
chmod 700 "$D/c/r" "$D/c/r/rex"
cat >"$D/c/bin/rex" <<EOF
#!/bin/sh
DACTYL_REXD_SOCKET=$D/c/r/rex/server.sock exec python3 -B "$HERE/../rex-serve/rex" "\$@"
EOF
chmod +x "$D/c/bin/rex"
CABIN_ENV=(env -i HOME="$D/c" PATH="$PATH" XDG_RUNTIME_DIR="$D/c/r" XDG_STATE_HOME="$D/c/s" DC_SESSION=cabin SHELL=/bin/sh)
cabin() {
  "${CABIN_ENV[@]}" python3 -B "$HERE/../rex-serve/dactyl-rexd" --allow-destroy --socket "$D/c/r/rex/server.sock" >>"$D/work/rexd" 2>&1 &
  CABIN_PID=$!
  for _ in $(seq 100); do [ -S "$D/c/r/rex/server.sock" ] && return; sleep 0.1; done
}
CABIN_CORE="$("${CABIN_ENV[@]}" dcore server start --json | J "d['pid']")"
cabin
C() { R -S cabin "$@"; }
settle() { for _ in $(seq 80); do [ "$(eval "$1" 2>/dev/null)" = "$2" ] && break; sleep 0.1; done; eq "$3" "$(eval "$1" 2>/dev/null)" "$2"; }
R hosts add cabin ssh://cabin/run/user/1000/rex/server.sock >/dev/null
eq "hosts list says how a host is reached" "$(R hosts list --json | J "[(h['label'], h['way'], h['state']) for h in d['hosts']]")" "[('cabin', 'rex', 'connected')]"
CH="$(R hosts list --json | J "d['hosts'][0]['id']")"
LS="$(R api call session.create '{"label":"cottage"}' | J "d['session_id']")"
R api call session.new_window "{\"session_id\":\"$LS\",\"layout\":{\"block\":{\"flavor\":\"com.superlogical.terminal.shell\",\"host\":\"$CH\"}}}" >/dev/null
LB="$(R block ls -s "$LS" --json | J "[b['block_id'] for b in d['blocks'] if b.get('host') == '$CH'][0]")"
where() { R block ls -s "$LS" --json | J "[b['availability']['state'] for b in d['blocks'] if b.get('host')]"; }
settle where "['available']" "a block on a rex server names its host"
eq "it is a terminal of that rex server" "$(C block ls -A --json | J "len(d['blocks'])")" 1
lacks "and is not a server of its own in the sidebar" "$(R rex-server status 2>&1)" "cabin"
R send -b "$LB" 'echo from-$((40 + 2))
'
settle 'R capture -b "$LB" | grep -c "^from-42"' 1 "the tab shows the remote terminal"
eq "-S ls" "$(C ls --json | J "[s['label'] for s in d['sessions']]")" "['cabin']"
eq "REX_SERVER names it too" "$("${NOAPP[@]}" REX_SERVER=cabin "$REX" ls -q)" "$(C ls -q)"
eq "and its address" "$(R -S ssh://cabin ls -q)" "$(C ls -q)"
eq "-S window ls" "$(C window ls -A --json | J "len(d['windows'])")" 1
has "-S session inspect" "$(C session inspect cabin 2>&1)" cabin
C send -s cabin 'echo sent-$((40 + 3))
'
settle 'C capture -s cabin --trim | grep -c "^sent-43"' 1 "-S send and capture"
settle 'R capture -b "$LB" | grep -c "^sent-43"' 1 "the tab here shows what was typed there"
printf 'echo piped-$((40 + 4))\n' | C send -s cabin --submit
settle 'C capture -s cabin --format vt | grep -c "^piped-44"' 1 "-S send --submit"
has "-S capture --format html" "$(C capture -s cabin --format html)" "piped-44"
JOB="$(C new --json job -- sh -c 'sleep 1; exit 7')"
JB="$(echo "$JOB" | J "d['block_ids'][0]")"
eq "-S new" "$(echo "$JOB" | J "(d['label'], len(d['block_ids']))")" "('job', 1)"
eq "-S wait" "$(C wait "$JB" --json; echo "$?")" '{"exit_code":7,"error":"exit status 7"}
7'
SLOW="$(C new --json slow -- sleep 60 | J "d['session_id']")"
code "-S wait --for" 1 "${NOAPP[@]}" "$REX" -S cabin wait "$SLOW" --for 1s
C session rename "$SLOW" slower
has "-S session rename" "$(C ls)" slower
has "-S window new" "$(C window new -s slower --json logs)" '"logs"'
C window rename -s slower logs notes
has "-S window rename" "$(C window ls -s slower)" notes
C block rename -s slower crate
has "-S block rename" "$(C block ls -s slower)" crate
C window close -s slower notes
lacks "-S window close" "$(C window ls -s slower)" notes
C kill slower
lacks "-S kill" "$(C ls)" slower
code "-S kill of nothing" 3 "${NOAPP[@]}" "$REX" -S cabin kill nothing-here
has "-S api call" "$(C api call session.list)" '"cabin"'
eq "none of it ran here" "$(R ls --json | J "[s['label'] for s in d['sessions'] if s['label'] in ('job', 'slower', 'slow')]")" "[]"
BEFORE="$(R block ls -A -q | sort)"
for cmd in split "send-key enter" "zoom" "do x.lua" "config check" "cp a b" "plugin ls" "server status"; do
  # shellcheck disable=SC2086
  has "-S refuses $cmd" "$(C $cmd 2>&1)" "is not supported on cabin"
done
eq "and does not run it here" "$(R block ls -A -q | sort)" "$BEFORE"
eq "-S forward goes over ssh itself" "$(C forward new --detach --json -L 0:localhost:80 | J "[(f['state'], f['machine'], f['target']) for f in d['forwards']]")" "[('active', 'cabin', 'cabin')]"
C forward close --all
has "rex-server ls" "$(R rex-server ls -S ssh://cabin 2>&1)" cabin
kill "$CABIN_PID"
settle where "['unavailable']" "a rex server that stopped"
code "-S of a server that stopped" 4 "${NOAPP[@]}" "$REX" -S cabin ls
# the bash of macos splits braces that are written inside "$(...)"
ASK="{\"session_id\":\"$LS\",\"layout\":{\"block\":{\"flavor\":\"com.superlogical.terminal.shell\",\"host\":\"cabin\"}}}"
has "a new block there says why not" "$(R api call session.new_window "$ASK" 2>&1)" "not running"
rm -f "$D/c/r/rex/server.sock"
cabin
R hosts check cabin >/dev/null
settle where "['available']" "and started again"
settle 'R capture -b "$LB" | grep -c "^from-42"' 1 "with its screen"
R block close "$LB"
settle 'C ls | grep -c " cabin "' 0 "closing the tab ends the remote terminal"

# neither dactyl-core nor a rex server: plain ssh
kill "$CABIN_PID"
rm "$D/c/bin/rex"
R hosts remove cabin
LS="$(R api call session.create '{"label":"tent"}' | J "d['session_id']")"
R hosts add cabin ssh://cabin >/dev/null
eq "plain ssh is said" "$(R hosts list --json | J "[(h['label'], h['way']) for h in d['hosts']]")" "[('cabin', 'ssh')]"
ASK="{\"session_id\":\"$LS\",\"layout\":{\"block\":{\"flavor\":\"com.superlogical.terminal.shell\",\"host\":\"cabin\"}}}"
PB="$(R api call session.new_window "$ASK" | J "d['block_ids'][0]")"
settle 'R capture -b "$PB" --unwrap | grep -c "Plain ssh connection to cabin. Its programs end if the connection drops."' 1 "a plain ssh tab says what it is"
settle where "['available']" "and names its host"
code "-S of a host with no server" 4 "${NOAPP[@]}" "$REX" -S cabin ls
R kill "$LS"
R hosts remove cabin
eq "no host is left" "$(R hosts list --json | J "d['hosts']")" '[]'
kill "$CABIN_CORE"

# layouts, drawn in the window's document with no window open
doc() { R api call doc.get '{"name":"herdr-app"}' | J "$1"; }
# prints the tab holding a block as nested rows and columns with weights
tree() {
  R api call doc.get '{"name":"herdr-app"}' | python3 -c '
import json, sys
want = sys.argv[1].split(":", 1)[1]
def show(n):
    w = "@%g" % round(n["size"]["weight"], 3) if n.get("size") else ""
    if n["type"] == "block":
        return n["content"]["terminal"] + w
    return n["type"] + "(" + " ".join(show(c) for c in n["children"]) + ")" + w
def has(n):
    return n.get("content", {}).get("terminal") == want or any(has(c) for c in n.get("children", []))
for s in json.load(sys.stdin)["value"]["spaces"]:
    for t in s["tabs"]:
        if has(t["root"]):
            print(show(t["root"]))
' "$1"
}
LA="$(R new lay --window one --json -- sleep 600 | J "d['block_ids'][0]")"
A="${LA#block:}"
out="$(R split -b "$LA" --split=below --ratio 30 --focus=false --json -- sleep 600)"
LB="$(echo "$out" | J "d['block_ids'][0]")"
B="${LB#block:}"
eq "split below with a ratio" "$(tree "$LA")" "column($A@0.7 $B@0.3)"
eq "split reports the revision" "$(echo "$out" | J "d['revision']")" "$(doc "d['version']")"
LC="$(R split -b "$LA" --split=left --json -- sleep 600 | J "d['block_ids'][0]")"
C="${LC#block:}"
eq "split left" "$(tree "$LA")" "column(row($C@0.5 $A@0.5)@0.7 $B@0.3)"
R move "$LC" right "$LB" --ratio 25
eq "move beside another block" "$(tree "$LA")" "column($A@0.7 row($B@0.75 $C@0.25)@0.3)"
R block move "$LC" above "$LA"
eq "block move above" "$(tree "$LA")" "column($C@0.35 $A@0.35 $B@0.3)"
code "move next to itself" 1 R move "$LA" left "$LA"
code "move bad direction" 2 R move "$LA" sideways "$LB"
code "move takes an anchor" 2 R move left
R swap "$LC" "$LB"
eq "swap without a window" "$(tree "$LA")" "column($B@0.35 $A@0.35 $C@0.3)"
LD="$(R window new -s lay two --json -- sleep 600 | J "d['block_ids'][0]")"
D4="${LD#block:}"
R swap "$LC" "$LD"
eq "swap across windows" "$(tree "$LA") $(tree "$LC")" "column($B@0.35 $A@0.35 $D4@0.3) row($C)"
eq "swapped block changes window" "$(R block ls -s lay -w two -q)" "$LC"
R move "$LC" right "$LD"
eq "moving the last block closes its window" "$(R window ls -s lay -q | wc -l)" "1"
code "move across sessions" 1 R move "$LD" right "$B1"
JA="$(R new joins --window base --json -- sleep 600 | J "d['block_ids'][0]")"
R split -b "$JA" --split=below --focus=false -- sleep 600 >/dev/null
JB="$(R window new -s joins solo --json -- sleep 600 | J "d['block_ids'][0]")"
solo() { R block inspect "$JB" --json | J "d['window_id']"; }
names() { R window ls -s joins --json | J "[w['label'] for w in d['windows']]"; }
WAS="$(solo)" GROUP="$(tree "$JA")"
UNDO="$(R window join -s joins solo above "$JA" --json)"
eq "window join puts it beside a block" "$(solo) $(names)" "$(R block inspect "$JA" --json | J "d['window_id']") ['base']"
echo "$UNDO" | R window restore
eq "window restore takes it back" "$(solo) $(names) $(tree "$JA")" "$WAS ['base', 'solo'] $GROUP"
R window join -s joins solo above "$JA"
R block part "$JB" --index 1
eq "block part --index says where" "$(names)" "['solo', 'base']"
R window join -s joins solo above "$JA"
R block part "$JB" --after base
eq "block part --after goes beside a window" "$(names) $(tree "$JA")" "['base', 'solo'] $GROUP"
R window join -s joins solo above "$JA"
R block part "$JB"
eq "a block that parts gets its window back" "$(solo) $(names) $(tree "$JA")" "$WAS ['base', 'solo'] $GROUP"
echo "$UNDO" | R window restore 2>/dev/null; eq "window restore refuses a layout that has changed" "$?" "1"
code "the last block of a window stays" 1 R block part "$JB"
code "window restore needs its input" 2 R window restore </dev/null
code "window join needs a direction" 2 R window join -s joins solo sideways "$JA"
code "window join needs another window" 1 R window join -s joins solo left "$JB"
code "window join stays in its session" 1 R window join -s joins solo left "$LD"
UNDO="$(R window join -s joins solo above "$JA" --json)"
echo "$UNDO" | R window restore
R window rename -s joins solo later
JC="$(R split -b "$JB" --focus=false --json -- sleep 600 | J "d['block_ids'][0]")"
R block part "$JB"
eq "an undone join leaves no old name behind" "$(names)" "['base', 'later', 'later']"
R block close "$JC"
R window rename "$(solo)" solo
R window join -s joins solo above "$JA"
UNDO="$(R block part "$JB" --json)"
echo "$UNDO" | R window restore
R block part "$JB" --index 1
eq "an undone part keeps the name for the next one" "$(names)" "['solo', 'base']"
R window join -s joins solo above "$JA"
for BAD in $'\302\262' 0 -1 x; do R block part "$JB" --index="$BAD" 2>&1 | tail -1; done >"$D/bad"
eq "block part --index takes a number" "$(sort -u "$D/bad")" "rex: --index counts from one"
R block rename "$JB" twin
code "block part --after is not the block itself" 3 R block part "$JB" --after twin
R block part "$JB" --after base
R window join -s joins base right "$JB"
eq "window join takes a whole window" "$(tree "$JB")" "row(${JB#block:}@0.5 $GROUP@0.5)"
R session kill joins
LE="$(R window new -s lay three --json -- sleep 600 | J "d['block_ids'][0]")"
R window move -s lay three --index 1
eq "window move --index without a window" "$(R window ls -s lay --json | J "[w['label'] for w in d['windows']]")" "['three', 'one']"
R window move -s lay three --after one
eq "window move --after without a window" "$(R window ls -s lay --json | J "[w['label'] for w in d['windows']]")" "['one', 'three']"
R new other --json -- sleep 600 >/dev/null
R window move -s lay three --to other
eq "window move --to" "$(R window ls -s other --json | J "[w['label'] for w in d['windows']]")" "['', 'three']"
eq "window move --to takes its blocks" "$(R block inspect "$LE" --json | J "d['session_id']")" "$(R session inspect other --json | J "d['session_id']")"
R window move -s other three --to lay --before one
eq "window move --to and a position" "$(R window ls -s lay --json | J "[w['label'] for w in d['windows']][:2]")" "['three', 'one']"
R window move -s lay three --to other --after 1
eq "window move --to after a position" "$(R window ls -s other --json | J "[w['label'] for w in d['windows']]")" "['', 'three']"
SB="$(R new spare --window solo --json -- sleep 600 | J "d['block_ids'][0]")"
in_session() { R block inspect "$1" --json | J "d['session_id'][8:]"; }
in_window() { R block inspect "$1" --json | J "d['window_id'][7:]"; }
spaces() { doc "[(s['name'], [t['id'] for t in s['tabs']]) for s in d['value']['spaces']]"; }
SPARE="$(in_session "$SB")" SOLO="$(in_window "$SB")" OTHER="$(R session inspect other --json | J "d['session_id'][8:]")"
FLOAT="$(R new float --json -- sleep 600 | J "d['block_ids'][0][6:]")"
DC label "$FLOAT" herdr.space= herdr.tab= "rex.detached=$SPARE" "rex.layer={\"id\":\"ly1\",\"window\":\"$SOLO\",\"bounds\":[0,0,1,1]}" >/dev/null
over() { R api call terminal.get "{\"terminal\":\"$FLOAT\"}" | J "d['labels']['rex.detached']"; }
UNDO="$(R window move -s spare solo --to other --json)"
eq "the last window to leave closes its session" "$(R session ls --json | J "'spare' in [s['label'] for s in d['sessions']]")" "False"
eq "and its program runs on in the other one" "$(in_session "$SB") $(in_window "$SB")" "$OTHER $SOLO"
eq "the floating layer goes along" "$(over)" "$OTHER"
echo "$UNDO" | R window restore
eq "window restore makes the session again" "$(in_session "$SB") $(R session inspect spare --json | J "d['session_id'][8:]")" "$SPARE $SPARE"
eq "with its floating layer" "$(over)" "$SPARE"
SC="$(R split -b "$SB" --split=below --ratio 30 --focus=false --json -- sleep 600 | J "d['block_ids'][0]")"
BOTH="$(tree "$SB")" ALL="$(spaces)"
UNDO="$(R block part "$SC" --to other --label later --json)"
eq "block part --to makes the last window of another session" "$(R window ls -s other --json | J "d['windows'][-1]['label']") $(in_session "$SC")" "later $OTHER"
echo "$UNDO" | R window restore
eq "window restore puts it back in its split" "$(tree "$SB") $(spaces)" "$BOTH $ALL"
code "block part --to needs a session" 3 R block part "$SC" --to nowhere
eq "window move --json to its own session has nothing to undo" "$(R window move -s spare solo --to spare --json | J "(d['window_id'][7:], d['session_id'][8:], len(d['block_ids']), d['undo'])")" "('$SOLO', '$SPARE', 2, None)"
eq "nor has one to a position" "$(R window move -s spare solo --index 1 --json | J "(d['window_id'][7:], d['session_id'][8:], d['undo'])")" "('$SOLO', '$SPARE', None)"
eq "nor one to a position in its own session" "$(R window move -s spare solo --to spare --index 1 --json | J "(d['window_id'][7:], d['undo'])")" "('$SOLO', None)"
R api call doc.get '{"name":"herdr-app"}' | python3 -c '
import json, sys
d = json.load(sys.stdin)
d["value"]["spaces"].append({"id": "sppages", "name": "leaflets", "folder": "/", "machine": None, "tabs": [{"id": "tbpages", "name": "set", "root": {"id": "tbpages", "type": "row", "children": [{"id": "pm1", "type": "block", "content": {"mod": "dactyl-settings"}}]}}]})
print(json.dumps({"name": "herdr-app", "value": d["value"], "version": d["version"]}))' >"$D/pages.json"
R api call doc.set "$(cat "$D/pages.json")" >/dev/null
UNDO="$(R block part "$SC" --to leaflets --json)"
eq "--to finds a session with only pages by its name" "$(in_session "$SC")" "sppages"
eq "window restore --json names no session while one is left" "$(echo "$UNDO" | R window restore --json)" '{"closed_sessions":[]}'
UNDO="$(R window move -s spare solo --to leaflets --json)"
R api call doc.get '{"name":"herdr-app"}' | python3 -c '
import json, sys
d = json.load(sys.stdin)
for s in d["value"]["spaces"]:
    s["tabs"] = [t for t in s["tabs"] if t["id"] != "tbpages"]
print(json.dumps({"name": "herdr-app", "value": d["value"], "version": d["version"]}))' >"$D/pages.json"
R api call doc.set "$(cat "$D/pages.json")" >/dev/null
eq "and names one that closes" "$(echo "$UNDO" | R window restore --json)" '{"closed_sessions":["leaflets"]}'

# runs a command just before the layout is first read for a change
cat >"$D/late.py" <<'EOF'
import os, subprocess, sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sys.dont_write_bytecode = True
path = sys.argv[0] = os.environ["LATE_REX"]
sys.path.insert(0, os.path.dirname(path))
loader = SourceFileLoader("rexmain", path)
rex = module_from_spec(spec_from_loader("rexmain", loader))
loader.exec_module(rex)
import rexlayout
real = rexlayout.edit
def edit(*a):
    rexlayout.edit = real
    subprocess.run(["python3", "-B", path, "block", "close", os.environ["LATE_CLOSES"]], check=True)
    return real(*a)
rexlayout.edit = edit
sys.exit(rex.main(sys.argv[1:]))
EOF
late() { "${NOAPP[@]}" LATE_REX="$HERE/rex" LATE_CLOSES="$1" python3 -B "$D/late.py" "${@:2}" >/dev/null 2>&1; }
listed() { R api call doc.get '{"name":"herdr-app"}' | grep -c "\"${1#block:}\""; }
fresh() { LATE="$(R new "$1" --window w1 --json -- sleep 600 | J "d['block_ids'][0]")"; W2="$(R window new -s "$1" w2 --json -- sleep 600 | J "d['block_ids'][0]")"; W3="$(R window new -s "$1" w3 --json -- sleep 600 | J "d['block_ids'][0]")"; LATE_IN="session:$(in_session "$W3")"; }
n=0
while IFS= read -r words; do
  n=$((n + 1))
  fresh "late$n"
  eval "late \"\$LATE\" $words"
  eq "a block that closed meanwhile does not come back: $words" "$(listed "$LATE")" "0"
  R session kill "$LATE_IN"
done <<'EOF'
window move -s late$n w2 --to spare
window move -s late$n w2 --index 1
window join -s late$n w2 right "$W3"
session move late$n --index 1
split -b "$W2" --focus=false -- sleep 600
swap "$W2" "$W3"
move "$W2" right "$W3"
move "$LATE" right "$W3"
api call session.swap_blocks "{\"block_id\":\"$W2\",\"other_block_id\":\"$W3\"}"
api call -s late$n session.move_window "{\"window_id\":\"$(in_window "$W2" | sed s/^/window:/)\"}"
api call -s late$n session.transfer_window "{\"window_id\":\"$(in_window "$W2" | sed s/^/window:/)\",\"to_session_id\":\"session:$SPARE\"}"
EOF
DC kill "$FLOAT" >/dev/null 2>&1
R session kill spare
code "window move takes one position" 2 R window move -s other three --to lay --index 1 --before one
R window move -s lay 1 --after 1
eq "a window is moved after itself" "$(R window ls -s lay --json | J "d['windows'][0]['label']")" "one"
R block rename "$LA" one
has "focus on a name of a block and a window" "$(R focus -s lay one 2>&1)" "ambiguous"
code "wait -w looks in that window only" 3 R wait --for 1s -s lay -w one "$LE"
R session move other --before lay
eq "session move without a window" "$(R ls --json | J "[s['label'] for s in d['sessions'] if s['label'] in ('lay', 'other')]")" "['other', 'lay']"
code "session move needs one place" 2 R session move lay
R kill other
RA focus -s lay next --wrap; has "focus next --wrap" "$(tail -n 1 "$D/app/calls.log")" "do pane."

# rex names
eq "do client action name" "$(RA do client.tab.goto index=2 >/dev/null; last)" 'do tab.select {"index": 2}'
code "do client action with an unknown argument" 2 RA do client.tab.goto nope=1
RA do com.superlogical.terminal.size -b "$LA" --json >/dev/null; eq "do block method with -b" "$?" "0"
code "REX_CLIENT on a window command" 3 "${APP[@]}" REX_CLIENT=studio "$REX" focus left
code "-C on a window command" 3 RA -C studio zoom -b "$LA"
eq "api call session method" "$(R api call -s lay session.view | J "d['label']")" "lay"
eq "api call session.list" "$(R api call session.list | J "'lay' in [s['label'] for s in d['sessions']]")" "True"
eq "api call block method" "$(R api call com.superlogical.terminal.size "{\"block_id\":\"$LA\"}" 2>/dev/null | J "d['columns'] > 0")" "True"
eq "api call client.list" "$(R api call client.list | J "type(d['clients']).__name__")" "list"
has "api describe prints the schema" "$(R api describe session.new_block)" '"host": {'
has "whoami has the endpoint" "$(R whoami --json | J "d['endpoint']")" "unix://$D/r/"
eq "api call hosts.list" "$(R api call hosts.list)" '{"hosts":[]}'
eq "api call server.whoami" "$(R api call server.whoami | J "d['principal']['uid']")" "$(id -u)"
LYT='{"layout":{"block":{"flavor":"com.superlogical.terminal.shell","options":{"command":["sleep","600"]}}}'
ASK="{\"label\":\"made\",\"initial_windows\":[$LYT,\"window_label\":\"one\"},$LYT}]}"
out="$(R api call session.create "$ASK")"
MADE="$(echo "$out" | J "d['session_id']")"
eq "session.create windows" "$(R window ls -s made --json | J "[(w['window_id'], w['label']) for w in d['windows']]")" "$(echo "$out" | J "[(w['window_id'], l) for w, l in zip(d['initial_windows'], ['one', ''])]")"
NOWIN="$(R api call session.create '{"label":"x"}' | J "d['session_id']")"
eq "session.create without windows" "$(R api call session.list | J "[s['label'] for s in d['sessions'] if s['session_id'] == '$NOWIN']")" "['x']"
R kill "$NOWIN"
lacks "and it can be closed" "$(R api call session.list)" "$NOWIN"
n="$(R block ls -A -q | wc -l)"
code "session.create with a bad window" 3 R api call session.create "{\"initial_windows\":[$LYT},{\"layout\":{\"block\":{\"flavor\":\"no.such\"}}}]}"
sleep 0.3
eq "a failed session.create leaves nothing" "$(R block ls -A -q | wc -l)" "$n"
R api call session.move "{\"session_id\":\"$MADE\",\"before_session_id\":\"$(R ls -q | head -1)\"}" >/dev/null
eq "session.move first" "$(R ls -q | head -1)" "$MADE"
R api call session.move "{\"session_id\":\"$MADE\"}" >/dev/null
eq "session.move last" "$(R ls -q | tail -1)" "$MADE"
code "session.move unknown" 3 R api call session.move "{\"session_id\":\"$MADE\",\"before_session_id\":\"session:nothere\"}"
R kill made
code "api call another session id" 1 R api call -s lay session.view '{"session_id":"session:sp0"}'
out="$(R block inspect "$LA" --json | J "d['address']")"
eq "block call pwd" "$(R block call -b "$LA" pwd | J "d['pwd'].endswith('/work')")" "True"
eq "block call input" "$(R block call -b "$B1" input '{"parts":[{"text":"echo parts-$((4+4))"},{"key":"enter"}]}')" "{}"
sleep 0.5
has "block call input typed" "$(R capture -b "$B1")" "parts-8"

# a lua block's methods
cp "$HERE/../rex-lua/examples/notes.lua" "$D/work/notes.lua"
mkdir -p "$D/config/dactyl"
printf 'dofile("%s/work/notes.lua")\n' "$D" >"$D/config/dactyl/init.lua"
if command -v luajit >/dev/null; then
  eq "block types options schema" "$(R block types --json | J "[sorted(t['options_schema']['properties']) for t in d['block_types'] if t['flavor'] == 'dactyl.examples.notes']")" "[['title']]"
  code "block new with an unknown option" 1 R block new -b logs dactyl.examples.notes '{"nope":1}'
  NB="$(R block new -b logs --json dactyl.examples.notes '{"title":"Mine"}' | J "d['block_ids'][0]")"
  sleep 1.5
  has "lua block draws" "$(R capture -b "$NB")" "Mine"
  eq "block call a lua method" "$(R block call -b "$NB" go '{"n":1}' | J "d['at']")" "1"
  eq "block call takes --json" "$(R block call -b "$NB" --json count | J "d['notes']")" "1"
  eq "a method with no result" "$(R block call -b "$NB" add '{"text":"from rex"}')" "null"
  has "a missing argument" "$(R block call -b "$NB" go 2>&1)" 'argument "n" is required'
  code "a missing argument" 1 R block call -b "$NB" go
  code "arguments that are not an object" 2 R block call -b "$NB" go '[1]'
  has "unknown method lists them" "$(R block call -b "$NB" nope 2>&1)" "add, ask, count, go"
  code "unknown method" 1 R block call -b "$NB" nope
  code "no such block" 3 R block call -b sp99 go
  has "terminal methods still work" "$(R block call -b "$NB" size)" "columns"
  has "a method that asks times out" "$(R --timeout 1s block call -b "$NB" ask 2>&1)" "did not answer"
  has "and the block is asking" "$(R capture -b "$NB")" "Answer"
  R block call -b "$NB" input '{"parts":[{"key":"enter"}]}' >/dev/null
  has "block inspect lists them" "$(R block inspect "$NB")" "selects a note by its number"
  eq "block inspect --json" "$(R block inspect "$NB" --json | J "d['api']['methods']['go']['input_schema']['required']")" "['n']"
  eq "do a block type's method" "$(R do -b "$NB" "$(R block inspect "$NB" --json | J "d['flavor'].rsplit('.', 1)[0]").count" | J "d['notes']")" "2"
  ASK="{\"block_id\":\"${NB#block:}\",\"method\":\"count\"}"
  eq "api call block.method" "$(R api call block.method "$ASK" | J "d['notes']")" "2"
  eq "describe_block" "$(R api call session.describe_block "{\"block_id\":\"${NB#block:}\"}" | J "(sorted(d['api']['methods']), list(d['api']['events']))")" "(['add', 'ask', 'count', 'go'], ['added'])"
  R block close "$NB"
  printf 'rex.block_type{ name = "test.closer", draw = function() end, close = function() rex.fs.write("%s/work/closed", "closed") end }\n' "$D" >"$D/config/dactyl/init.lua"
  CB="$(R block new -b logs --json test.closer | J "d['block_ids'][0]")"
  sleep 1.5
  R block close "$CB"
  sleep 1
  eq "closing the block's pane runs close" "$(cat "$D/work/closed" 2>/dev/null)" "closed"
fi
rm "$D/config/dactyl/init.lua"

# actions and configuration from init.lua
mkdir -p "$D/config/dactyl"
cat >"$D/config/dactyl/init.lua" <<'LUAEOF'
rex.action{ name = "hello_there", title = "Hello", description = "Say hello", args = { who = "string?" }, run = function() end }
rex.bind("ctrl+shift+y", "pane.zoom")
LUAEOF
if command -v luajit >/dev/null; then
  eq "actions lists init.lua actions" "$(R actions --json | J "[a['args'][0]['name'] for a in d['actions'] if a['name'] == 'hello_there']")" "['who']"
  has "config check" "$(R config check)" "bindings: 1"
  eq "config check --json" "$(R config check --json | J "(d['exists'], d['bindings'], d['actions'])")" "(True, 1, 1)"
  echo 'this is not lua' >"$D/work/bad.lua"
  code "config check fails on an error" 1 R config check "$D/work/bad.lua"
  echo 'rex.plugin{ name = "x" }' >"$D/work/plugin.lua"
  has "a plugin entry with a mistake is left out" "$(R config check "$D/work/plugin.lua")" "give one of command or module"
fi
rm "$D/config/dactyl/init.lua"

# events that only a running program causes
"${NOAPP[@]}" "$REX" events -s lay --json >"$D/events-lay.log" 2>&1 &
EV=$!
BG+=($EV)
sleep 0.6
LT="$(R window new -s lay evw --json -- sh -c 'sleep 0.3; printf "\033]0;new title\007"; sleep 600' | J "d['block_ids'][0]")"
sleep 1.5
# a client of another size attaching is what resizes a terminal
if command -v script >/dev/null; then
  "${BASE[@]}" timeout 2 script -qc "stty cols 91 rows 31; dcore attach ${LT#block:}" /dev/null </dev/null >/dev/null 2>&1
  sleep 0.5
  has "event size" "$(cat "$D/events-lay.log")" '"name":"size_changed","payload":{"columns":91'
fi
R window rename -s lay evw evw2
sleep 0.6
has "event title" "$(cat "$D/events-lay.log")" '"payload":{"title":"new title"}'
has "event window label" "$(cat "$D/events-lay.log")" '{"type":"window_label_changed"'
kill "$EV"

# deadlines, ctrl+c and machines
python3 - "$D/r/dead.sock" >"$D/dead.log" 2>&1 <<'PYEOF' &
import socket, sys, time
s = socket.socket(socket.AF_UNIX)
s.bind(sys.argv[1])
s.listen(8)
keep = []
while True:
    keep.append(s.accept())
PYEOF
BG+=($!)
sleep 0.5
start=$SECONDS
R -S "$D/r/dead.sock" --timeout 2s send -b "$LA" hi >/dev/null 2>&1
[ "$?" != 0 ] && [ $((SECONDS - start)) -lt 8 ] && ok || bad "--timeout did not end a send to a silent server"
eq "ctrl+c exits 130" "$(python3 - "$REX" "$SOCK" "$LA" <<'PYEOF'
import signal, subprocess, sys, time
p = subprocess.Popen([sys.argv[1], "-S", sys.argv[2], "wait", sys.argv[3]], stderr=subprocess.DEVNULL,
                     preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
time.sleep(1)
p.send_signal(signal.SIGINT)
print(p.wait(10))
PYEOF
)" "130"
# with the window open a new block is focused unless told not to; the stand-in lists a pane for any address
ls_all() { python3 -c 'import itertools,json; c="0123456789abcdefghijklmnopqrstuvwxyz"; a=["t"+"".join(p) for n in (1,2,3) for p in itertools.product(c,repeat=n)]; print(json.dumps({"spaces":[{"id":"x","tabs":[{"id":"x","terminals":[{"terminal":t,"pane":"q"+t} for t in a]}]}]}))' >"$D/app/ls.json"; }
cp "$D/app/ls.json" "$D/app/ls.saved"
ls_all
LAY="$(R session inspect lay --json | J "d['session_id']")"
shown() { echo "{\"space\":\"${1#session:}\"}" >"$D/app/status.json"; }
cp "$D/app/status.json" "$D/app/status.saved"
shown "$SID"
for verb in split run "window new"; do
  FN="$(RA $verb -s lay --json -- sleep 600 | J "d['block_ids'][0]")"
  unfocused "$verb in another session"
done
FN="$(RA block new -b "$LA" --json com.superlogical.terminal.shell '{"argv":["sleep","600"]}' | J "d['block_ids'][0]")"
unfocused "block new in another session"
FN="$(RA split -b "$LA" --focus --json -- sleep 600 | J "d['block_ids'][0]")"
eq "--focus in another session" "$(last)" "do pane.focus {\"terminal\": \"${FN#block:}\"}"
shown "$LAY"
FN="$(RA split -b "$LA" --json -- sleep 600 | J "d['block_ids'][0]")"
eq "split focuses the new block" "$(last)" "do pane.focus {\"terminal\": \"${FN#block:}\"}"
FN="$(RA window new -s lay focused --json -- sleep 600 | J "d['block_ids'][0]")"
eq "window new focuses" "$(last)" "do pane.focus {\"terminal\": \"${FN#block:}\"}"
FN="$(RA split -b "$LA" --focus=false --json -- sleep 600 | J "d['block_ids'][0]")"
unfocused "--focus=false"
RA window move -s lay focused --index 1 --focus
has "window move --focus" "$(last)" "do tab.select"
cp "$D/app/ls.saved" "$D/app/ls.json"
cp "$D/app/status.saved" "$D/app/status.json"
R window move -s lay focused --before one
eq "window move --before" "$(R window ls -s lay --json | J "[w['label'] for w in d['windows']][:2]")" "['focused', 'one']"
FN="$(R block new -b "$LA" --split=above --ratio 20 --json com.superlogical.terminal.shell '{"argv":["sleep","600"]}' | J "d['block_ids'][0]")"
has "block new --split --ratio" "$(tree "$LA")" "${FN#block:}@"
"${NOAPP[@]}" "$REX" events -s lay --json >"$D/events-label.log" 2>&1 &
EV=$!
BG+=($EV)
sleep 0.6
R session rename lay relay
sleep 0.8
has "event session label" "$(cat "$D/events-label.log")" '"type":"session_label_changed","payload":{"label":"relay"}'
kill "$EV"
R session rename relay lay
R kill lay

# closing and stopping
R new selfrm -- sleep 600 >/dev/null
for n in 1 2; do
  "${NOAPP[@]}" "$HERE/../rex-lua/dactyl-lua" do -s selfrm -e 'rex.session.new_window{ layout = rex.layout.block{ flavor = "shell", options = { command = { "sleep", "600" } } } }' >/dev/null
done
eq "a session with blocks made by lua" "$(R block ls -s selfrm -q | wc -l)" "3"
code "kill it" 0 R kill selfrm
lacks "every block of it is gone" "$(R ls)" "selfrm"
R block close tests2
lacks "block close" "$(R block ls -A -q)" "$B3"
code "kill is all or nothing" 3 R kill keeper nothere
has "nothing killed" "$(R ls --json)" '"label":"keeper"'
R window close -s "$SID" 1
lacks "window close" "$(R window ls -A -q)" "$WID"
"${NOAPP[@]}" "$REX" wait "$SID" &
WP=$!
BG+=($WP)
sleep 0.5
# worktrees (dactyl's own, not in rex)
G() { "${BASE[@]}" git -c user.name=t -c user.email=t@example.invalid "$@"; }
mkdir -p "$D/work/shop"
WD="$(cd "$D/work" && pwd -P)"
G init -q -b main "$WD/shop"; G -C "$WD/shop" commit -q --allow-empty -m first
RW() { (cd "$WD/shop" && "${NOAPP[@]}" "$REX" worktree "$@"); }
OUT="$(RW new feat/cart --json -- sleep 600)"
eq "worktree new path" "$(printf %s "$OUT" | J "d['path']")" "$WD/shop.worktrees/feat-cart"
eq "worktree new branch" "$(G -C "$WD/shop.worktrees/feat-cart" branch --show-current)" "feat/cart"
WB="$(printf %s "$OUT" | J "d['block_ids'][0]")"
eq "worktree session runs there" "$(R block inspect "$WB" --json | J "d['cwd']")" "$WD/shop.worktrees/feat-cart"
eq "worktree ls" "$(RW ls --json | J "[(w['branch'], len(w['session_ids'])) for w in d['worktrees']]")" "[('main', 0), ('feat/cart', 1)]"
eq "worktree new reuses a worktree" "$(RW new feat/cart --json -- sleep 600 | J "d['path']")" "$WD/shop.worktrees/feat-cart"
eq "and makes no second one" "$(RW ls -q | wc -l)" "2"
has "worktree ls shortens home" "$(cd "$WD/shop" && "${NOAPP[@]}" HOME="$WD" "$REX" worktree ls)" " ~/shop.worktrees/feat-cart "
has "block ls shortens home" "$("${NOAPP[@]}" HOME="$WD" "$REX" block ls -A)" " ~/shop.worktrees/feat-cart"
has "block ls --json keeps the path" "$("${NOAPP[@]}" HOME="$WD" "$REX" block ls -A --json)" "\"$WD/shop.worktrees/feat-cart\""
code "worktree rm with terminals" 1 RW rm feat/cart
ODD="$WD/odd"$'\033'"tree"
G -C "$WD/shop" worktree add -q --detach "$ODD"
has "worktree ls -q gives a script the path as it is" "$(RW ls -q)" "$ODD"
if command -v script >/dev/null; then
  OUT="$(cd "$WD/shop" && "${NOAPP[@]}" script -qec "'$REX' worktree ls -q" /dev/null </dev/null)"
  has "worktree ls -q writes control characters out on a terminal" "$OUT" "$WD/odd\\x1btree"
fi
G -C "$WD/shop" worktree remove "$ODD"
for s in $(RW ls --json | J "' '.join(d['worktrees'][1]['session_ids'])"); do R kill "$s"; done
touch "$WD/shop.worktrees/feat-cart/new.txt"
code "worktree rm with changes" 1 RW rm feat/cart
rm "$WD/shop.worktrees/feat-cart/new.txt"
code "worktree rm" 0 RW rm feat/cart
eq "worktree is gone" "$(RW ls -q)" "$WD/shop"
has "its branch stays" "$(G -C "$WD/shop" branch)" "feat/cart"
code "worktree rm of the main one" 1 RW rm main
code "worktree rm of an unknown one" 3 RW rm nope
code "worktree new with a bad name" 2 RW new "a..b"
code "worktree new --from on a branch that exists" 2 RW new feat/cart --from main
G -C "$WD/shop" config dactyl.worktrees "$WD/trees"
G -C "$WD/shop" remote add origin "$WD/none"
G -C "$WD/shop" update-ref refs/remotes/origin/far main
eq "worktree folder from git config" "$(RW new far --json -- sleep 600 | J "d['path']")" "$WD/trees/shop/far"
eq "a remote branch is tracked" "$(G -C "$WD/shop" config branch.far.merge)" "refs/heads/far"
R kill far
G -C "$WD/shop" config --unset dactyl.worktrees
mkdir -p "$D/app"; printf '{"worktrees":{"directory":"%s/set"}}' "$WD" >"$D/app/settings.json"
eq "worktree folder from settings.json" "$(RW new near --json -- sleep 600 | J "d['path']")" "$WD/set/shop/near"
R kill near
mkdir -p "$D/wt"
# stands in for worktrunk's `wt step eval`: a folder of its own for the branch named in the template
cat >"$D/wt/wt" <<'EOF'
#!/bin/sh
name=${5#*"('"}
git config --local --get worktrunk.default-branch >/dev/null || git config --local worktrunk.default-branch guessed
printf '{"result":"%s/central/shop/%s"}\n' "$(dirname "$0")" "${name%"')"*}"
EOF
chmod +x "$D/wt/wt"
printf '{"worktrees":{"directory":"worktrunk"}}' >"$D/app/settings.json"
WT() { (cd "$WD/shop" && "${NOAPP[@]}" PATH="$D/wt:$D/bin:$PATH" "$REX" worktree "$@"); }
eq "worktree folder from worktrunk" "$(WT new mint --json -- sleep 600 | J "d['path']")" "$D/wt/central/shop/mint"
eq "asking leaves no default branch behind" "$(G -C "$WD/shop" config worktrunk.default-branch)" ""
R kill mint
has "a name with a quote is refused" "$(WT new "it's" 2>&1)" "cannot be asked about a name with quotes"
printf '#!/bin/sh\necho "warned, skipping" >&2\nprintf "\\342\\234\\227 Failed to load config\\n  bad value\\n" >&2\nexit 1\n' >"$D/wt/wt"
has "worktrunk's error and not its warning" "$(WT new sage 2>&1)" "so nothing was made: Failed to load config: bad value"
printf '#!/bin/sh\necho nonsense\n' >"$D/wt/wt"
has "worktrunk without a path" "$(WT new sage 2>&1)" "did not give a full path, so nothing was made"
eq "and nothing was made" "$(G -C "$WD/shop" branch --list sage)" ""
rm "$D/app/settings.json"
W="$WD/shop.worktrees"
RW new feat/tea --json -- sleep 600 >/dev/null
touch "$W/feat-tea/new.txt"
eq "worktree rename" "$(RW rename feat/tea feat/pot --json | J "(d['branch'], d['path'], len(d['session_ids']))")" "('feat/pot', '$W/feat-pot', 1)"
eq "renames the branch and moves the folder with its changes" "$(G -C "$W/feat-pot" branch --show-current) $(ls "$W/feat-pot")" "feat/pot new.txt"
has "and the session" "$(R ls --json)" '"label":"feat/pot"'
eq "whose terminal is found in the new folder" "$(RW ls --json | J "[len(w['session_ids']) for w in d['worktrees'] if w['branch'] == 'feat/pot']")" "[1]"
has "and still keeps it from being removed" "$(RW rm feat/pot 2>&1)" "terminals still run there"
code "worktree rename to a branch that exists" 1 RW rename feat/pot feat/cart
eq "puts the folder back" "$(ls "$W/feat-pot")" "new.txt"
mkdir "$W/feat-cup"
code "worktree rename onto a folder" 1 RW rename feat/pot feat/cup
code "worktree rename of the main one" 1 RW rename main other
code "worktree rename of an unknown one" 3 RW rename nope other
code "worktree rename to a bad name" 2 RW rename feat/pot "a..b"
code "worktree rename without a new name" 2 RW rename feat/pot
G -C "$WD/shop" worktree lock "$W/feat-pot"
code "worktree rename of a locked one" 1 RW rename feat/pot feat/x
G -C "$WD/shop" worktree unlock "$W/feat-pot"
G -C "$WD/shop" update-ref refs/remotes/origin/feat/pot feat/pot
has "a remote branch keeps its name, and it says so" "$(RW rename feat/pot feat/jug 2>&1)" "origin/feat/pot keeps its name"
G -C "$WD/shop" update-ref -d refs/remotes/origin/feat/pot
R kill feat/jug
rm "$W/feat-jug/new.txt"
G -C "$W/feat-jug" commit -q --allow-empty -m own
has "worktree rm --branch with commits of its own" "$(RW rm --branch feat/jug 2>&1)" "has 1 commit found nowhere else"
eq "deletes nothing" "$(ls -d "$W/feat-jug") $(G -C "$WD/shop" branch --list feat/jug --format='%(refname:short)')" "$W/feat-jug feat/jug"
G -C "$WD/shop" tag keep feat/jug
code "worktree rm --branch" 0 RW rm --branch feat/jug
eq "deletes the branch too" "$(G -C "$WD/shop" branch --list feat/jug)" ""
G -C "$WD/shop" worktree add -q --detach "$W/loose"
G -C "$W/loose" commit -q --allow-empty -m loose
has "worktree rm of commits on no branch" "$(RW rm "$W/loose" 2>&1)" "1 commit on no branch"
G -C "$WD/shop" worktree remove "$W/loose"
echo .trees >>"$WD/shop/.git/info/exclude"
G -C "$WD/shop" worktree add -q -b outer "$W/outer"
G -C "$WD/shop" worktree add -q -b inner "$W/outer/.trees/inner"
has "worktree rm with another one inside" "$(RW rm outer 2>&1)" "another worktree is inside its folder"
code "worktree rm with another one inside" 1 RW rm --branch outer
has "worktree rename with another one inside" "$(RW rename outer moved 2>&1)" "another worktree is inside its folder"
eq "both stay" "$(ls -d "$W/outer/.trees/inner") $(G -C "$WD/shop" branch --list outer --format='%(refname:short)')" "$W/outer/.trees/inner outer"
G -C "$WD/shop" worktree add -q -b still "$WD/own"
G -C "$WD/shop" worktree add -q -b deep "$WD/own/.trees/deep"
eq "one whose folder does not move is renamed" "$(RW rename still stays)" "$WD/own"
G -C "$WD/shop" worktree lock "$W/outer/.trees/inner"
rm -r "$W/outer/.trees/inner"
has "worktree rm with a locked one inside whose folder is gone" "$(RW rm outer 2>&1)" "a worktree inside its folder is locked, and that one's folder is not there"
G -C "$WD/shop" worktree unlock "$W/outer/.trees/inner"
code "one that is missing is no hindrance" 0 RW rm outer
G -C "$WD/shop" worktree prune
# a branch that another worktree rebases or bisects
G -C "$WD/shop" worktree add -q -b used "$W/used"
for n in 1 2 3 4; do G -C "$W/used" commit -q --allow-empty -m "$n"; done
G -C "$WD/shop" tag used-kept used
G -C "$WD/shop" worktree add -q -f "$W/second" used
G -C "$W/second" bisect start used main >/dev/null
has "worktree rm --branch of one being bisected" "$(RW rm --branch used 2>&1)" '"used" is in use in another worktree'
G -C "$W/second" bisect reset >/dev/null 2>&1
printf '%s\n' '#!/bin/sh' '{ echo break; cat "$1"; } >"$1.new" && mv "$1.new" "$1"' >"$D/bin/break-first"; chmod +x "$D/bin/break-first"
G -C "$W/second" -c sequence.editor="$D/bin/break-first" rebase -q -i main >/dev/null 2>&1
eq "a rebase is under way" "$(G -C "$W/second" branch --show-current)$(cat "$(G -C "$W/second" rev-parse --git-path rebase-merge/head-name)")" "refs/heads/used"
has "worktree rm --branch of one being rebased" "$(RW rm --branch used 2>&1)" '"used" is in use in another worktree'
eq "the worktree stays too" "$(ls -d "$W/used")" "$W/used"
G -C "$W/second" rebase --abort
G -C "$W/second" bisect start used main >/dev/null
G -C "$W/second" switch -q -c elsewhere
has "worktree rm --branch of one bisected where another branch is checked out now" "$(RW rm --branch used 2>&1)" '"used" is in use in another worktree'
G -C "$WD/shop" worktree lock "$W/second"; rm -r "$W/second"
has "also when that one's folder is gone" "$(RW rm --branch used 2>&1)" '"used" is in use in another worktree'
G -C "$WD/shop" worktree unlock "$W/second"; G -C "$WD/shop" worktree prune
G -C "$WD/shop" worktree add -q -f "$W/second" used; rm -r "$W/second"
has "worktree rm --branch of one checked out in a folder that is gone" "$(RW rm --branch used 2>&1)" '"used" is in use in another worktree'
eq "and the worktree is there" "$(ls -d "$W/used")" "$W/used"
G -C "$WD/shop" worktree prune
G -C "$WD/shop" worktree add -q --detach "$W/usb"; G -C "$WD/shop" worktree lock "$W/usb"; rm -r "$W/usb"
G -C "$WD/shop" config branch.used.description words
code "worktree rm --branch once it is free, with a locked worktree that is gone" 0 RW rm --branch used
eq "leaves no settings or log of the branch" "$(G -C "$WD/shop" config --get-regexp '^branch[.]used' ; ls "$WD/shop/.git/logs/refs/heads" | grep -x used)" ""
G -C "$WD/shop" worktree unlock "$W/usb"; G -C "$WD/shop" worktree prune
# a no-break space at the end of a name is part of it
NB=$'nb\xc2\xa0'
G -C "$WD/shop" worktree add -q -b "$NB" "$W/nb" used-kept
G -C "$WD/shop" worktree add -q -f "$W/second" "$NB"
G -C "$W/second" bisect start "$NB" main >/dev/null
has "worktree rm --branch of one being bisected, its name ending in a no-break space" "$(RW rm --branch "$NB" 2>&1)" 'is in use in another worktree'
eq "and it is there" "$(ls -d "$W/nb") $(G -C "$WD/shop" branch --list "$NB" --format='%(refname:short)')" "$W/nb $NB"
G -C "$W/second" bisect reset >/dev/null 2>&1
G -C "$WD/shop" worktree remove --force "$W/second"
code "and goes once it is free" 0 RW rm --branch "$NB"
# what changes while the command runs: a git that first does what is in git-hook, once
REAL_GIT="$(command -v git)"
cat >"$D/bin/git" <<EOF
#!/bin/sh
if [ -e "$D/app/git-hook" ]; then
  read -r word <"$D/app/git-hook"
  case " \$* " in *" \$word "*)
    mv "$D/app/git-hook" "$D/app/git-hook-ran"
    [ "\$word" != remove ] || "$REAL_GIT" "\$@" || exit
    PATH="$PATH" sh -c "\$(sed 1d "$D/app/git-hook-ran")"
    [ "\$word" != remove ] || exit 0 ;;
  esac
fi
exec "$REAL_GIT" "\$@"
EOF
chmod +x "$D/bin/git"
AS="$REAL_GIT -c user.name=t -c user.email=t@example.invalid"
hook() { printf '%s\n' "$@" >"$D/app/git-hook"; }
G -C "$WD/shop" worktree add -q -b swap "$W/swap"
hook rev-list "$AS -C '$W/swap' switch -qc swapped"
has "a worktree that changes its branch meanwhile stays" "$(RW rm --branch swap 2>&1)" "another branch is checked out there now"
eq "with both branches" "$(ls -d "$W/swap") $(G -C "$WD/shop" branch --list 'swap*' --format='%(refname:short)' | xargs)" "$W/swap swap swapped"
G -C "$WD/shop" worktree add -q -b turn "$W/turn"
hook check-ref-format "$AS -C '$W/turn' switch -qc turned"
has "nor is one renamed that changes its branch meanwhile" "$(RW rename turn round 2>&1)" "another branch is checked out there now"
eq "its folder and branches stay" "$(ls -d "$W/turn") $(G -C "$WD/shop" branch --list 'turn*' 'round' --format='%(refname:short)' | xargs)" "$W/turn turn turned"
G -C "$WD/shop" worktree add -q --detach "$W/loose"
hook rev-list "$AS -C '$W/loose' commit -q --allow-empty -m late"
# the first count is taken before the commit is seen
has "so does one that gets commits on no branch" "$(RW rm "$W/loose" 2>&1)" "1 commit on no branch"
eq "its folder is there" "$(ls -d "$W/loose")" "$W/loose"
G -C "$WD/shop" worktree remove "$W/loose"
G -C "$WD/shop" worktree add -q -b late "$W/late"
hook remove "$AS -C '$WD/shop' update-ref refs/heads/late \$($AS -C '$WD/shop' commit-tree -p main -m late 'main^{tree}')"
OUT="$(RW rm --branch late 2>&1)"; CODE=$?
eq "a branch that gets a commit at the last moment stays, and that is a failure" "$CODE $(G -C "$WD/shop" log -1 --format=%s late)" "1 late"
has "it says what is gone and what is not" "$OUT" 'the worktree is deleted; its branch "late" stays'
rm -f "$D/bin/git" "$D/app/git-hook" "$D/app/git-hook-ran"
has "worktree outside a repository" "$(cd "$D/home" && R worktree ls 2>&1)" "not a git repository"

R kill "$SID"
wait "$WP"; eq "wait for a session" "$?" "0"
lacks "kill" "$(R ls -q)" "$SID"
code "server stop --if-idle with live terminals" 1 R server stop --if-idle
has "server stop --if-idle says why" "$(R server stop --if-idle 2>&1)" "live terminal"
for s in $(R ls -q); do R session kill "$s"; done
eq "all sessions gone" "$(R ls --json)" '{"sessions":[]}'
has "run with no session starts one" "$(R run --json -- sleep 600 | J "d['session_id']")" "session:sp"
eq "one session" "$(R ls -q | wc -l)" "1"
R kill "$(R ls -q)"
R server stop --if-idle; eq "server stop --if-idle" "$?" "0"
sleep 1
kill -0 "$SERVER_PID" 2>/dev/null && bad "server still runs after stop" || ok
[ "$FAIL" = 0 ]
