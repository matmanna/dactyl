app=codex
. /opt/kit/agents/lib.sh
report working
for i in $(seq 1 300); do
    printf 'line %03d  checked bed %d of the moss garden: watered, no weeds\n' "$i" $((i % 12 + 1))
done
sleep 2
say "reporter: all 300 lines checked. scroll up to find line 001." 0
report done "" "report ready"
while read -r words; do
    report working
    say "reporter: noting \"$words\"" 5
    say "reporter: noted" 0
    report done "" "noted"
done
