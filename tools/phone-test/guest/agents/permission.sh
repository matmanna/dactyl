app=claude
. /opt/kit/agents/lib.sh
while :; do
    clear
    report working
    say "builder: reading the lantern-api sources" 3
    say "  read src/routes.ts (84 lines)" 2
    say "  edited src/routes.ts: added a health check" 3
    say ""
    say "  i want to run: rm -rf build && npm run build" 0
    printf '  allow it? (y/n) '
    report blocked permission "allow rm -rf build && npm run build?"
    while :; do
        read -r answer
        case $answer in
            y | yes) verdict=yes; break ;;
            n | no) verdict=no; break ;;
            *) printf '  please answer y or n: ' ;;
        esac
    done
    report working
    if [ "$verdict" = yes ]; then
        say "  running the build (pretend)" 3
        say "  build finished, 12 tests passed"
        report done "" "build passed"
    else
        say "  ok, skipping the build" 2
        say "  done without building"
        report done "" "skipped the build"
    fi
    say "(press enter to run again, or wait 90 seconds)" 0
    read -r -t 90 || true
done
