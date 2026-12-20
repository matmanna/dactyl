#!/bin/sh
# The mechanical half of the dactyl-core fork: run it on a fresh herdr-core
# checkout (no .git needed) to rename everything two cores on one machine
# could share. The hand-written half is listed in UPSTREAM.md.
#
#   sh dactyl-rename.sh /path/to/herdr-core-checkout
set -eu
root=${1:?usage: dactyl-rename.sh <herdr-core checkout>}
cd "$root"
[ -d crates/herdr-core ] || { echo "error: $root is not an unrenamed herdr-core checkout" >&2; exit 1; }

# Left alone: licenses and notices, upstream's changelog, the Ghostty submodule, build output.
find . -type f \
    ! -path './.git/*' ! -path './vendor/*' ! -path './target/*' \
    ! -path './distribution/notices/*' ! -path './distribution/windows/*' \
    ! -name LICENSE ! -name CHANGELOG.md ! -name THIRD-PARTY-NOTICES ! -name UPSTREAM.md \
    ! -name dactyl-rename.sh ! -name '*.png' ! -name '*.icns' ! -name '*.ico' \
    -print0 | xargs -0 perl -pi -e '
    # upstream links keep pointing upstream
    s{(?<!herdrdev/)herdr-core}{dactyl-core}g;
    s{herdr_core}{dactyl_core}g;
    # the peer-to-peer protocol name is wire format
    s{b"dactyl-core/1"}{b"herdr-core/1"}g;
    s{(?<![A-Za-z0-9])HC_}{DC_}g;
    s{HERDR_RELEASES_URL}{DACTYL_RELEASES_URL}g;
    s{Herdr Core}{Dactyl Core}g;
    s{dev\.herdr\.(core|test)}{dev.dactyl.$1}g;
    # the command name; [hc] and <hc> tags, hc.openrpc.json and the hc-tcp1 endpoint format stay
    s{(?<![\w\-.\[<])(?<!</)hc(?![\w\]>(]|-tcp1|\.openrpc)}{dcore}g;
    # after an escaped newline or tab in a string literal
    s{(?<=\\[ntr])hc(?![\w\]>(]|-tcp1|\.openrpc)}{dcore}g;
    s{\b([Aa])n dcore\b}{$1 dcore}g;
'

mv crates/herdr-core crates/dactyl-core
mv skills/herdr-core skills/dactyl-core
