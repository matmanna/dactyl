#!/bin/sh
# a world clock. options: {"zones": ["UTC", "Asia/Tokyo"]}
zones=$(printf %s "${DACTYL_BLOCK_OPTIONS:-}" | sed -n 's/.*"zones": *\[\([^]]*\)\].*/\1/p' | tr -d '"' | tr ',' ' ')
[ -n "$zones" ] || zones='UTC America/New_York Europe/London Asia/Kolkata Asia/Tokyo'

old=$(stty -g)
done_() { stty "$old"; printf '\033[?25h'; }
trap done_ EXIT
trap 'exit 0' INT HUP TERM
# one key at a time, giving up after a second
stty -icanon -echo min 0 time 10
printf '\033[?25l\033[2J'

while :; do
  printf '\033[H\033[1mWorld clock\033[0m\033[K\n\033[K\n'
  for zone in $zones; do
    printf '  %-12s %s\033[K\n' "$(printf %s "${zone##*/}" | tr _ ' ')" "$(TZ=$zone date '+%H:%M:%S  %a')"
  done
  printf '\033[K\n\033[2mq quit\033[0m\033[J'
  [ "$(dd bs=1 count=1 2>/dev/null)" = q ] && exit 0
done
