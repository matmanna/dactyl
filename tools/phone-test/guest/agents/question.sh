app=codex
. /opt/kit/agents/lib.sh
while :; do
    clear
    report working
    say "planner: setting up teapot-web" 6
    say "  created package.json" 6
    say "  picked a test runner" 8
    say ""
    say "  which colour should the main button be?" 0
    say "    1) green    2) blue    3) you pick" 0
    printf '  > '
    report blocked question "which colour should the main button be?"
    read -r answer
    report working
    case $answer in
        1) choice=green ;;
        2) choice=blue ;;
        *) choice="${answer:-green}" ;;
    esac
    say "  using: $choice" 4
    say "  styled the button"
    report done "" "button is $choice"
    say "(press enter to run again, or wait 90 seconds)" 0
    read -r -t 90 || true
done
