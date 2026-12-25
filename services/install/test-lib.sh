# shared by the tests that install into a scratch folder. they set D to it

# processes running a binary from the scratch folder, and nothing else
mine() {
  local p exe
  for p in /proc/[0-9]*; do
    exe="$(readlink "$p/exe" 2>/dev/null || true)"
    case "$exe" in "$D"/*) echo "${p#/proc/}" ;; esac
  done
}
stop_mine() {
  local pids
  pids="$(mine)"
  # shellcheck disable=SC2086
  [ -z "$pids" ] || kill $pids 2>/dev/null || true
  for _ in $(seq 50); do [ -z "$(mine)" ] && return 0; sleep 0.1; done
  # shellcheck disable=SC2046
  kill -9 $(mine) 2>/dev/null || true
}
step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
