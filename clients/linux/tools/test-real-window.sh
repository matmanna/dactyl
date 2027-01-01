#!/usr/bin/env bash
# installs this checkout's client into a scratch home, opens the real window on a hidden display,
# checks every mod and opens every overlay
#   DACTYL_HERDR_APP=/path/to/herdr-app DACTYL_CORE=/path/to/dactyl-core test-real-window.sh [folder for a failure's log and screenshot]
# needs Xvfb, xwd, imagemagick and a vulkan driver. both binaries are copied into the scratch folder and run only there
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
[ -x "${DACTYL_HERDR_APP:-}" ] || { echo "set DACTYL_HERDR_APP to a herdr-app binary (services/install/app.lock names the version)" >&2; exit 2; }
[ -x "${DACTYL_CORE:-}" ] || { echo "set DACTYL_CORE to a dactyl-core binary" >&2; exit 2; }
for tool in Xvfb xwd convert; do
  command -v "$tool" >/dev/null || { echo "needs $tool" >&2; exit 2; }
done
OUT="${1:-}"
[ -z "$OUT" ] || { mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"; }

D="$(mktemp -d "${TMPDIR:-/tmp}/dww.XXXXXX")"
D="$(cd "$D" && pwd -P)"
H="$D/home"
A="$H/.herdr-app-dactyl"
XVFB=""
DISPLAY_NAME=""
VK="${VK_DRIVER_FILES:-}"
if [ -z "$VK" ]; then
  for f in /usr/share/vulkan/icd.d/lvp_icd*.json; do [ ! -e "$f" ] || VK="$f"; done
fi

. "$REPO/services/install/test-lib.sh"
finish() {
  status=$?
  if [ "$status" -ne 0 ]; then
    tail -n 40 "$A/app.log" 2>/dev/null || true
    if [ -n "$OUT" ]; then
      cp "$A/app.log" "$OUT/app.log" 2>/dev/null || true
      [ -z "$DISPLAY_NAME" ] || xwd -root -silent -display "$DISPLAY_NAME" 2>/dev/null | convert xwd:- "$OUT/window.png" 2>/dev/null || true
    fi
  fi
  [ ! -x "$D/bin/dactyl-core" ] || run timeout 20 dactyl-core server stop >/dev/null 2>&1 || true
  stop_mine
  [ -z "$XVFB" ] || kill "$XVFB" 2>/dev/null || true
  rm -rf "$D"
  exit "$status"
}
trap finish EXIT

# nothing from this shell reaches the window: no HOME, DC_* or XDG_* of a real user
run() {
  env -i HOME="$H" PATH="$D/stub:$D/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$D/run" TMPDIR="$D/tmp" DC_SESSION=window-test \
    LANG=C.UTF-8 SHELL=/bin/sh TERM=xterm-256color DISPLAY="$DISPLAY_NAME" VK_DRIVER_FILES="$VK" \
    HERDR_APP_HOME="$A" DACTYL_APP_HOME="$A" HERDR_APP_NO_UPDATE=1 "$@"
}
app() { run timeout 30 herdr-app "$@"; }
# status <python expression over s, the window's status>
status() { app status 2>/dev/null | python3 -I -c 'import json, sys; s = json.load(sys.stdin); print(eval(sys.argv[1]))' "$1"; }
# a view that throws while rendering is drawn as an error panel and status does not list it,
# so this looks for the panel's solid bar, in the light theme's blocked color
broken_view() {
  local found
  found="$(xwd -root -silent -display "$DISPLAY_NAME" | convert xwd:- -fill black +opaque '#C2410C' -fill white -opaque '#C2410C' \
    -morphology Erode rectangle:60x2 -format '%[fx:maxima>0]' info:)" || fail "cannot capture the hidden display"
  [ "$found" = 1 ]
}
no_errors() {
  local errors
  errors="$(status 's["errors"]')" || fail "$1: the window does not answer"
  [ "$errors" = "[]" ] || fail "$1: $errors"
  ! broken_view || fail "$1: a view could not be rendered"
  # a timer or other script task that throws is only logged
  ! grep -E 'ERROR.*herdr_(shell|app)' "$A/app.log" >"$D/logged" || fail "$1: $(cat "$D/logged")"
}
until_status() {
  for _ in $(seq 60); do
    [ "$(status "$1")" = True ] && return 0
    sleep 0.25
  done
  return 1
}

mkdir -p "$D/bin" "$D/stub" "$D/run" "$D/tmp" "$H" "$A/dactyl"
chmod 700 "$D/run"
cp "$DACTYL_HERDR_APP" "$D/bin/herdr-app"
# as install.sh does. a copy it has already changed is taken as it is
names="$REPO/clients/linux/setup/names.py"
grep -q "Dactyl has no server" "$D/bin/herdr-app" || python3 -I "$names" apply "linux-$(uname -m)" "$D/bin/herdr-app" || exit 1
cp "$DACTYL_CORE" "$D/bin/dactyl-core"
ln -s dactyl-core "$D/bin/dcore"
printf '#!/bin/sh\nexit 0\n' >"$D/stub/systemctl"
printf '#!/bin/sh\necho "$1" >>"%s/outside.log"\n' "$D" >"$D/stub/xdg-open"
chmod +x "$D/stub/systemctl" "$D/stub/xdg-open"
echo '{"telemetry": false, "appearance": "light"}' >"$A/settings.json"
echo '{"frame.welcomed": "done"}' >"$A/shared.json"
echo '{"share": false, "chosen": true}' >"$A/dactyl/telemetry.json"

Xvfb -displayfd 3 -screen 0 1400x900x24 -nolisten tcp >/dev/null 2>&1 3>"$D/display" &
XVFB=$!
for _ in $(seq 100); do [ -s "$D/display" ] && break; sleep 0.1; done
[ -s "$D/display" ] || fail "Xvfb did not start"
DISPLAY_NAME=":$(cat "$D/display")"

step "install and open the window"
run timeout 60 bash "$REPO/clients/linux/setup/install.sh" --home "$A" --no-switch >"$D/install.log" 2>&1 || { cat "$D/install.log"; fail "install"; }
run timeout 90 bash "$REPO/clients/linux/setup/run-dactyl.sh" >"$D/start.log" 2>&1 || { cat "$D/start.log"; fail "the window did not start"; }
until_status 's["layout"].startswith("dactyl")' || fail "the window is not on a dactyl layout"
app do space.new >/dev/null
until_status 's["focused_pane"] is not None' || fail "no terminal pane after space.new"
sleep 2
no_errors "after opening a space"

step "what's new after an update"
# this home has seen no version yet, so the window takes it for an updated one
until_status "s['overlays'] == ['dactyl-whats-new']" || fail "the card did not appear"
app do mod.open --name dactyl-whats-new >/dev/null
until_status "s['overlays'].count('dactyl-whats-new') == 1" || fail "the card stayed beside the view it offers"
app do overlay.close >/dev/null
until_status "s['overlays'] == []" || fail "the card came back"
no_errors "after what's new"

step "the maker's name is gone from the window app's views"
# names.js holds the old texts it looks for
left() { grep -rnw Herdr "$A/frame" "$A/mods" --include='*.js' | grep -v "^$A/mods/dactyl-topbar/names.js:" | grep -vE '^[^:]*:[0-9]*: *(//|\*|/\*)' || true; }
for _ in $(seq 40); do [ -z "$(left)" ] && break; sleep 0.25; done
[ -z "$(left)" ] || fail "still there: $(left)"
grep -q dactyl-welcome "$A/frame/welcome/main.js" || fail "the welcome screen is not Dactyl's"
[ ! -e "$A/frame/welcome/herdr.png" ] || cmp -n 3000 -s "$A/frame/welcome/herdr.png" "$REPO/clients/linux/assets/dactyl-80.png" || fail "the maker's logo is still in the app home"
no_errors "after the names were changed"

step "check each mod"
for mod in "$REPO"/clients/linux/mods/*/; do
  name="$(basename "$mod")"
  app check "$A/mods/$name" >"$D/check.log" 2>&1 || { cat "$D/check.log"; fail "herdr-app check $name"; }
  echo "ok   $name"
done
no_errors "after the mod checks"

step "open each overlay"
for mod in "$REPO"/clients/linux/mods/*/; do
  name="$(basename "$mod")"
  python3 -I -c 'import json, sys; sys.exit("overlay" not in json.load(open(sys.argv[1])))' "$mod/mod.json" || continue
  app do mod.open --name "$name" >/dev/null || fail "$name: mod.open was refused"
  # the confirm and block options dialogs close themselves when nothing asked for them, so only their errors are checked
  # dactyl-shortcuts hands over to the settings screen and closes, dactyl-raise closes once the window is forward,
  # dactyl-welcome opens its page
  [ "$name" = dactyl-confirm ] || [ "$name" = dactyl-block-form ] || [ "$name" = dactyl-shortcuts ] || [ "$name" = dactyl-raise ] || [ "$name" = dactyl-welcome ] || until_status "'$name' in s['overlays']" || { no_errors "$name"; fail "$name did not open"; }
  sleep 1
  no_errors "$name"
  [ "$name" != dactyl-shortcuts ] || until_status "'dactyl-settings' in s['overlays']" || fail "$name did not open settings"
  if [ "$name" = dactyl-welcome ]; then
    # it hands over to a page in a tab of its own and closes
    app ls | grep -q '"name": "Welcome"' || fail "the welcome page did not open"
    app do tab.close >/dev/null
  fi
  if [ "$(status "s['overlays'] != []")" = True ]; then
    app do overlay.close >/dev/null
    until_status "s['overlays'] == []" || fail "$name did not close"
  fi
  echo "ok   $name"
done

step "open web links"
dactyl() { run timeout 60 python3 -B "$REPO/compat/rex-cli/dactyl" "$@"; }
# terminals <python expression over ts, every terminal's record>
terminals() { dactyl api call terminal.list '{"all": true}' | python3 -I -c 'import json, sys; ts = json.load(sys.stdin)["terminals"]; print(eval(sys.argv[1]))' "$1"; }
until_terminals() {
  for _ in $(seq 60); do
    [ "$(terminals "$1")" = True ] && return 0
    sleep 0.25
  done
  return 1
}
# a stand-in for a browser program: it does what the docs ask of a block that shows pages, and draws nothing
cat >"$D/bin/pages" <<EOF
#!/usr/bin/env python3
import json, os, select, socket, subprocess, sys, termios, tty
# a browser program asks about images first, and ends when there are none
before = termios.tcgetattr(0)
tty.setcbreak(0)
os.write(1, b"\\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\\x1b\\\\\\x1b[c")
got = b""
while not got.endswith(b"c") and select.select([0], [], [], 2)[0]:
    got += os.read(0, 4096)
termios.tcsetattr(0, termios.TCSANOW, before)
if b"_Gi=31;OK" not in got:
    sys.exit("no images")
def state(word):
    subprocess.run([sys.executable, "-B", "$REPO/compat/rex-cli/dactyl", "page", "state", word], check=True)
folder = os.environ["XDG_RUNTIME_DIR"] + "/dactyl-browser"
os.makedirs(folder, mode=0o700, exist_ok=True)
s = socket.socket(socket.AF_UNIX)
s.bind(f"{folder}/{os.getpid()}.sock")
s.listen()
at = sys.argv[1]
state("loading")
while True:
    print(f"\x1b]2;page {at}\x1b\\\\", end="", flush=True)
    c, _ = s.accept()
    asked = json.loads(c.makefile().readline())
    at = asked.get("open", at)
    c.sendall(json.dumps({"ok": True, "address": at}).encode() + b"\n")
    c.close()
    if asked.get("do") == "reload":
        state("ready")
EOF
chmod +x "$D/bin/pages"
dactyl links open "$D/bin/pages {url}" && dactyl links click all || fail "the links setting was not written"
app do dactyl-topbar.open_url:https://a.example/one >/dev/null
until_terminals 'len(ts) == 2 and any(t["title"] == "page https://a.example/one" and t["labels"].get("dactyl.page", "").startswith("loading ") for t in ts)' || fail "a link did not open the chosen program: $(terminals ts)"
no_errors "with a page loading"
echo "ok   a link opens the chosen program, which is told of images and says its page is loading"
app do dactyl-topbar.open_url:https://a.example/two >/dev/null
until_terminals 'len(ts) == 2 and any(t["title"] == "page https://a.example/two" for t in ts)' || fail "the open pane did not take the next link: $(terminals ts)"
echo "ok   the next link goes to the same pane"
app do dactyl-topbar.page_reload >/dev/null
until_terminals 'any(t["labels"].get("dactyl.page", "").startswith("ready ") for t in ts)' || fail "reload page did not reach the program"
echo "ok   reload page reaches it"
app do dactyl-topbar.page_outside >/dev/null
for _ in $(seq 40); do [ -s "$D/outside.log" ] && break; sleep 0.25; done
[ "$(cat "$D/outside.log" 2>/dev/null)" = https://a.example/two ] || fail "open page in my own browser: $(cat "$D/outside.log" 2>/dev/null)"
echo "ok   open page in my own browser hands over its address"
dactyl links outside b.example || fail "the list of sites was not written"
app do dactyl-topbar.open_url:https://b.example/ >/dev/null
for _ in $(seq 40); do grep -q b.example "$D/outside.log" && break; sleep 0.25; done
grep -qx https://b.example/ "$D/outside.log" || fail "a listed site did not go outside"
[ "$(terminals 'len(ts)')" = 2 ] || fail "a listed site opened a pane"
no_errors "after opening links"
echo "ok   a listed site opens outside"
echo "passed"
