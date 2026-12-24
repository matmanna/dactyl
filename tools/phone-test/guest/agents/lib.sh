report() {
    local state=$1 kind=${2:-} msg=${3:-} fields="state=$1:app=$app"
    [ -z "$kind" ] || fields+=":kind=$kind"
    [ -z "$msg" ] || fields+=":msg=$(printf '%s' "$msg" | base64 -w0)"
    printf '\033]7501;%s\033\\' "$fields"
}

say() {
    printf '%s\n' "$1"
    sleep "${2:-1}"
}
