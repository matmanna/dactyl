#!/usr/bin/bash
set -eu
export HOME=/home/guest SHELL=/bin/bash LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin
mkdir -p /run/user/1000
cd "$HOME"
printf '%s\n' "PS1='sandbox:\\w\$ '" 'export PATH=/usr/local/bin:/usr/bin' > .bashrc
printf '. ~/.bashrc\n' > .bash_profile

if [ -f /opt/bridge/core.toml ]; then
    mkdir -p .config/dactyl-core
    cp /opt/bridge/core.toml .config/dactyl-core/config.toml
fi

spaces=
add() {
    local project=$1 name=$2 script=$3 out address
    mkdir -p "$project"
    printf 'made-up project for phone testing\n' > "$project/README.md"
    out=$(dactyl-core run --bg --json --name "$name" --cwd "$HOME/$project" \
        --label "herdr.space=sp-$project" --label "herdr.tab=tb-$name" -- /bin/bash "/opt/kit/agents/$script")
    [[ $out =~ \"address\":[[:space:]]*\"(t[0-9a-z]+)\" ]] || { echo "no address: $out" >&2; exit 1; }
    address=${BASH_REMATCH[1]}
    spaces+=${spaces:+,}$(printf '{"id":"sp-%s","name":"%s","folder":"%s/%s","machine":null,"tabs":[{"id":"tb-%s","name":"%s","root":{"id":"tb-%s","type":"row","children":[{"id":"adopt:p:%s","type":"block","content":{"terminal":"%s"}}]}}]}' \
        "$project" "$project" "$HOME" "$project" "$name" "$name" "$name" "$address" "$address")
}

add lantern-api builder permission.sh
add teapot-web planner question.sh
add paperkite-app runner working.sh
add moss-garden reporter done.sh
add orbit-docs helper echo.sh

{
    printf '%s\n' '{"jsonrpc":"2.0","id":0,"method":"hello","params":{"generation":1}}'
    printf '{"jsonrpc":"2.0","id":1,"method":"doc.set","params":{"name":"herdr-app","version":0,"value":{"spaces":[%s]}}}\n' "$spaces"
    sleep 1
} | dactyl-core connect > /tmp/doc.out
grep -q '"id":1,"jsonrpc":"2.0","result"' /tmp/doc.out || { cat /tmp/doc.out >&2; exit 1; }

if [ -x /opt/bridge/start ]; then
    /opt/bridge/start
fi
