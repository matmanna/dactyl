#!/bin/sh
# Claude Code hook: reports `claude --resume <session id>` to the terminal with
# OSC 7577, so a terminal that keeps programs can bring the session back.
#
#   osc7577-hook.sh start   on SessionStart (reads the hook's JSON on stdin)
#   osc7577-hook.sh end     on SessionEnd
#
# Prints nothing: a SessionStart hook's stdout would land in the conversation.
set -eu

[ -n "${OSC7577_TOKEN:-}" ] || exit 0
event=${1:-start}
input=$(cat 2>/dev/null || :)

# the report must name a process that outlives this hook: claude itself
pid=$PPID
tries=0
while [ "$tries" -lt 8 ]; do
    name=$(ps -o comm= -p "$pid" 2>/dev/null | tr -d ' ') || exit 0
    case "${name##*/}" in
        sh | bash | zsh | dash | ksh | fish | -sh | -bash | -zsh) ;;
        '') exit 0 ;;
        *) break ;;
    esac
    pid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ') || exit 0
    tries=$((tries + 1))
done
[ "${pid:-0}" -gt 1 ] || exit 0

# hooks have no terminal of their own: write to the one claude runs in
tty=$(ps -o tty= -p "$pid" 2>/dev/null | tr -d ' ')
case "$tty" in '' | '?' | '??' | -) exit 0 ;; esac
tty=/dev/${tty#/dev/}
[ -w "$tty" ] || exit 0

encode() { printf '%s' "$1" | base64 | tr -d '\r\n'; }
report() {
    body="pid=$pid:time=$(date +%s):$1"
    mac=$(printf '%s:%s' "$body" "$OSC7577_TOKEN" | {
        if command -v sha256sum >/dev/null 2>&1; then sha256sum; else shasum -a 256; fi
    })
    printf '\033]7577;%s:mac=%s\033\\' "$body" "${mac%% *}" > "$tty"
}

case "$event" in
    end)
        # "other" is claude being killed, as when the machine or core stops: the report has to stay
        case "$input" in *'"reason":"other"'*) exit 0 ;; esac
        report clear=1
        ;;
    *)
        id=$(printf '%s' "$input" | tr -d '\n' | sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([A-Za-z0-9_-]*\)".*/\1/p')
        [ -n "$id" ] || exit 0
        report "argv=$(encode "${OSC7577_CLAUDE:-claude}"),$(encode --resume),$(encode "$id")"
        ;;
esac
