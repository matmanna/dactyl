app=claude
. /opt/kit/agents/lib.sh
round=1
while :; do
    report working
    for step in "reading screens" "drawing the list view" "writing tests" "running tests" \
        "fixing a failing test" "running tests" "updating notes" "tidying imports"; do
        say "runner: round $round, $step" 6
    done
    report done "" "round $round finished"
    say "runner: round $round finished" 40
    round=$((round + 1))
done
