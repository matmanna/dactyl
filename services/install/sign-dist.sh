#!/bin/sh
# Checks dist/releases as build-dist.sh left it, then signs it.
#   services/install/sign-dist.sh <the folder build-dist.sh was given>
# RELEASE_SIGNING_KEY_FILE: an ssh private key. With it, SHA256SUMS is signed.
# RELEASE_GPG_KEY_FILE: an armored gpg private key. With it, the packages and the apt and dnf repositories are signed.
set -eu
[ "$#" -eq 1 ] || { echo "usage: sign-dist.sh <folder with dactyl-core archives>" >&2; exit 2; }
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
built=$(CDPATH= cd -- "$1" && pwd)
version=$(tr -d ' \n' < "$root/VERSION")
out=$here/dist/releases

fail() { echo "sign-dist: $*" >&2; exit 1; }
files() { (cd "$out" && find . -type f ! -name 'SHA256SUMS*' | sed 's#^\./##' | LC_ALL=C sort); }
same() { cmp -s "$1" "$2" || fail "$1 is not the same as $2"; }

[ -n "${RELEASE_SIGNING_KEY_FILE:-}${RELEASE_GPG_KEY_FILE:-}" ] || fail "set RELEASE_SIGNING_KEY_FILE or RELEASE_GPG_KEY_FILE"

# every file is listed and unchanged, and what can be compared with the builds and this checkout is
[ "$(files)" = "$(sed 's/^[0-9a-f]*  //' "$out/SHA256SUMS")" ] || fail "SHA256SUMS does not list the files in $out"
(cd "$out" && sha256sum --quiet --strict -c SHA256SUMS) || fail "the files do not match SHA256SUMS"
for f in "$out"/core/*/dactyl-core-*; do same "$f" "$built/${f##*/}"; done
for f in "$out"/app/*/dactyl-notifier-*; do [ ! -e "$f" ] || same "$f" "$built/${f##*/}"; done
for f in install.sh uninstall.sh install.ps1 uninstall.ps1 update.ps1; do same "$out/$f" "$here/$f"; done
for f in install.sh install.ps1; do same "$out/core/$f" "$root/core/distribution/$f"; done
work=$(mktemp -d "${TMPDIR:-/var/tmp}/dactyl-sign-dist.XXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
# shellcheck disable=SC2046
git -C "$root" archive --format=tar -o "$work/client.tar" HEAD $(cat "$here/client.files")
gzip -dc "$out/client/dactyl-client-$version.tar.gz" | cmp -s - "$work/client.tar" || fail "the client archive is not the one this checkout makes"

if [ -n "${RELEASE_GPG_KEY_FILE:-}" ]; then
    sh "$root/packaging/linux/sign.sh" "$out"
    (cd "$out" && files | xargs sha256sum > SHA256SUMS)
fi
if [ -n "${RELEASE_SIGNING_KEY_FILE:-}" ]; then
    rm -f "$out/SHA256SUMS.sig"
    ssh-keygen -Y sign -q -f "$RELEASE_SIGNING_KEY_FILE" -n dactyl-release "$out/SHA256SUMS"
    ssh-keygen -Y verify -q -f "$here/release-key.pub" -I dactyl-release -n dactyl-release -s "$out/SHA256SUMS.sig" < "$out/SHA256SUMS" \
        || fail "the signature does not verify against release-key.pub"
fi
echo "sign-dist: signed $out"
