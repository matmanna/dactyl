#!/bin/sh
# IBM Bob Shell hook: reports what Bob is doing to the terminal with OSC 7501.
#
#   dactyl-bob-hook.sh start    SessionStart       idle
#   dactyl-bob-hook.sh prompt   UserPromptSubmit   working
#   dactyl-bob-hook.sh pre      PreToolUse         working, then blocked if the approval prompt shows
#   dactyl-bob-hook.sh post     PostToolUse        working
#   dactyl-bob-hook.sh stop     Stop               done
#   dactyl-bob-hook.sh end      SessionEnd         clear
#
# Prints nothing and always exits 0: exit 2 would block the prompt or the tool.
set -u

event=${1:-}
input=$(cat 2>/dev/null || :)
[ -n "${HC_TERMINAL_ID:-}${OSC7577_TOKEN:-}" ] || exit 0

# the report goes to the terminal bob runs in: hooks may have none of their own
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
tty=$(ps -o tty= -p "$pid" 2>/dev/null | tr -d ' ')
case "$tty" in '' | '?' | '??' | -) exit 0 ;; esac
tty=/dev/${tty#/dev/}
[ -w "$tty" ] || exit 0

field() { printf '%s' "$input" | tr -d '\n' | sed -n 's/.*"'"$1"'"[[:space:]]*:[[:space:]]*"\([A-Za-z0-9_.:-]*\)".*/\1/p'; }
encode() { printf '%s' "$1" | base64 | tr -d '\r\n'; }
status() {
    body="state=$1:app=bob"
    [ -z "${2:-}" ] || body="$body:msg=$(encode "$2")"
    printf '\033]7501;%s\033\\' "$body" > "$tty"
}

session=$(field session_id)
dir=${XDG_RUNTIME_DIR:-${TMPDIR:-/tmp}}/dactyl-bob
mark=$dir/${session:-$pid}
# in a shared /tmp the folder can be someone else's
own() { [ ! -L "$dir" ] && [ -O "$dir" ]; }
forget() { if own; then rm -f "$mark"; fi; }

case "$event" in
    start)
        forget
        status idle
        ;;
    prompt | post)
        forget
        status working
        ;;
    pre)
        tool=$(field tool_name)
        use=$(field tool_use_id)
        status working "$tool"
        # bob has no hook for its approval prompt, so read the screen until the tool has run
        core=${DACTYL_CORE:-dcore}
        if [ -n "${HC_TERMINAL_ID:-}" ] && [ -n "$use" ] && command -v "$core" >/dev/null 2>&1 && mkdir -m 700 -p "$dir" 2>/dev/null && own; then
            printf '%s' "$use" > "$mark"
            (
                n=0
                while [ "$n" -lt 240 ] && [ "$(cat "$mark" 2>/dev/null)" = "$use" ]; do
                    if "$core" read "$HC_TERMINAL_ID" 2>/dev/null | grep -q 'Approve Once'; then
                        [ "$(cat "$mark" 2>/dev/null)" = "$use" ] || exit 0
                        printf '\033]7501;state=blocked:kind=permission:app=bob:msg=%s\033\\' "$(encode "$tool")" > "$tty"
                        exit 0
                    fi
                    sleep 0.5
                    n=$((n + 1))
                done
            ) </dev/null >/dev/null 2>&1 &
        fi
        ;;
    stop)
        forget
        status done
        ;;
    end)
        forget
        printf '\033]7501;state=clear\033\\' > "$tty"
        ;;
esac
exit 0
