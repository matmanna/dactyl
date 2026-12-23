app=claude
. /opt/kit/agents/lib.sh
size() { printf '\nhelper: this terminal is now %s (rows cols)\n> ' "$(stty size)"; }
trap size WINCH
clear
say "helper: type something and press enter, i will repeat it." 0
say "helper: rotate the phone to see the size change." 0
say "helper: attach a photo to me and i will tell you its size." 0
size
report done "" "waiting for you"
while :; do
    read -r words
    status=$?
    [ "$status" -le 128 ] || continue
    [ "$status" = 0 ] || break
    report working
    found=
    for word in $words; do
        word=${word#[\'\"]}
        word=${word%[\'\"]}
        if [[ $word == /* && -f $word ]]; then
            say "helper: got a file, $(wc -c < "$word") bytes" 1
            found=1
        fi
    done
    [ -n "$found" ] || say "helper: you said: $words" 1
    printf '> '
    report done "" "replied"
done
