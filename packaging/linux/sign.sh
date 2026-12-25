#!/bin/sh
# signs the packages and the apt and dnf repositories that build.sh made with PACKAGE_REPOSITORY=1
#   RELEASE_GPG_KEY_FILE=<key> packaging/linux/sign.sh <release folder>
# RELEASE_GPG_KEY_FILE: an armored gpg private key with no passphrase
# RELEASES_URL: the address the release folder is served at
# PACKAGE_XZ_LEVEL: as for build.sh. below 9 the size cap is not checked
set -eu
export LC_ALL=C
umask 022

fail() { echo "sign.sh: $*" >&2; exit 1; }
[ "$#" -eq 1 ] || { echo "usage: sign.sh <release folder>" >&2; exit 2; }

rel=$(CDPATH= cd -- "$1" && pwd)
base=${RELEASES_URL:-https://get.dactyl.fly/releases}
base=${base%/}
key=${RELEASE_GPG_KEY_FILE:-}
# worker assets refuse a larger file
cap=26214400

[ -f "$key" ] || fail "RELEASE_GPG_KEY_FILE names no file"
for tool in gpg rpmsign python3; do command -v "$tool" >/dev/null 2>&1 || fail "$tool is not installed"; done
[ -f "$rel/apt/dists/stable/Release" ] || fail "no apt repository in $rel"

work=$(mktemp -d "${TMPDIR:-/var/tmp}/dactyl-sign.XXXXXX")
cleanup() {
  gpgconf --homedir "$work/gnupg" --kill all >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
# rpm and gpg must not read the caller's own settings
mkdir -p "$work/home" "$work/gnupg"
chmod 700 "$work/gnupg"
export HOME="$work/home" GNUPGHOME="$work/gnupg"

gpg --batch --quiet --import "$key" || fail "cannot import $key"
fpr=$(gpg --batch --list-secret-keys --with-colons | awk -F: '$1 == "fpr" { print $10; exit }')
[ -n "$fpr" ] || fail "$key holds no private key"

sign() { gpg --batch --yes --local-user "$fpr" --digest-algo SHA256 "$@"; }
gpg --batch --armor --export "$fpr" >"$rel/dactyl.asc"
gpg --batch --export "$fpr" >"$rel/dactyl.gpg"

for dir in "$rel"/rpm/*/; do
  dir=${dir%/}
  rpmsign --define "_gpg_name $fpr" --define "_openpgp_sign_id $fpr" --define "_gpg_path $GNUPGHOME" \
    --define "_gpg_digest_algo sha256" --addsign "$dir"/*.rpm >"$work/rpmsign.log" 2>&1 \
    || { cat "$work/rpmsign.log" >&2; fail "rpmsign failed for ${dir##*/}"; }
  for f in "$dir"/*.rpm; do
    [ "${PACKAGE_XZ_LEVEL:-9}" != 9 ] || [ "$(wc -c <"$f")" -le "$cap" ] || fail "$f is over the 25 MiB asset cap"
  done
  # a signature changes a package's checksum, size and header offsets, which createrepo_c listed before it
  python3 -I - "$dir" <<'PY' || fail "cannot update the repository metadata of ${dir##*/}"
import gzip, hashlib, pathlib, re, struct, subprocess, sys

folder = pathlib.Path(sys.argv[1])
sha256 = lambda data: hashlib.sha256(data).hexdigest()

def replace(pattern, value, text):
    text, count = re.subn(pattern, lambda m: m[1] + str(value) + m[2], text)
    if count != 1:
        sys.exit(f"{pattern} matched {count} times, not once")
    return text

def codec(path, data, unpack):
    if path.suffix == ".gz":
        return gzip.decompress(data) if unpack else gzip.compress(data, mtime=0)
    if path.suffix == ".zst":
        return subprocess.run(["zstd", "-q", "-c", *(["-d"] if unpack else [])], input=data, stdout=subprocess.PIPE, check=True).stdout
    sys.exit(f"{path.name}: unknown compression")

signed, sums = set(), {}

def package(match):
    block = match[0]
    name = re.search(r'<location href="([^"/]+)"/>', block)[1]
    data = (folder / name).read_bytes()
    # the lead and the start of the signature header are 112 bytes, and the main header starts on a multiple of 8
    entries, size = struct.unpack(">II", data[104:112])
    start = 112 + entries * 16 + size
    start += -start % 8
    entries, size = struct.unpack(">II", data[start + 8:start + 16])
    signed.add(name)
    sums[re.search(r'pkgid="YES">([0-9a-f]{64})<', block)[1]] = sha256(data)
    block = replace(r'(<time file=")\d+(")', int((folder / name).stat().st_mtime), block)
    block = replace(r'(<size package=")\d+(")', len(data), block)
    block = replace(r'(<rpm:header-range start=")\d+(")', start, block)
    return replace(r'(<rpm:header-range start="\d+" end=")\d+(")', start + 16 + entries * 16 + size, block)

def entry(match):
    block, kind = match[0], match[1]
    path = folder / re.search(r'<location href="(repodata/[^"/]+)"/>', block)[1]
    text = codec(path, path.read_bytes(), True).decode()
    if kind == "primary":
        text = re.sub(r"<package .*?</package>", package, text, flags=re.S)
    for old, new in sums.items():
        if text.count(old) != 1:
            sys.exit(f"{path.name} does not list each package once")
        text = text.replace(old, new)
    data = codec(path, text.encode(), False)
    path.unlink()
    path = path.with_name(re.sub(r"^[0-9a-f]{64}", sha256(data), path.name))
    path.write_bytes(data)
    block = replace(r'(<checksum type="sha256">)[0-9a-f]+(<)', sha256(data), block)
    block = replace(r'(<open-checksum type="sha256">)[0-9a-f]+(<)', sha256(text.encode()), block)
    block = replace(r'(<location href=")[^"]+(")', f"repodata/{path.name}", block)
    block = replace(r"(<size>)\d+(<)", len(data), block)
    return replace(r"(<open-size>)\d+(<)", len(text.encode()), block)

repomd = folder / "repodata/repomd.xml"
text = repomd.read_text()
kinds = re.findall(r'<data type="([^"]+)">', text)
if kinds != ["primary", "filelists", "other"]:
    sys.exit(f"repomd.xml lists {kinds}")
repomd.write_text(re.sub(r'<data type="([^"]+)">.*?</data>', entry, text, flags=re.S))
if signed != {path.name for path in folder.glob("*.rpm")}:
    sys.exit("the metadata and the folder hold different packages")
PY
  sign --armor --detach-sign -o "$dir/repodata/repomd.xml.asc" "$dir/repodata/repomd.xml"
done

release=$rel/apt/dists/stable
sign --clearsign -o "$release/InRelease" "$release/Release"
sign --armor --detach-sign -o "$release/Release.gpg" "$release/Release"

# the key is inside the file, so adding the repository is one download
debarches=$(sed -n 's/^Architectures: //p' "$release/Release")
[ -n "$debarches" ] || fail "the apt Release file names no architecture"
{
  printf 'Types: deb\nURIs: %s/apt\nSuites: stable\nComponents: main\n' "$base"
  printf 'Architectures: %s\nSigned-By:\n' "$debarches"
  sed 's/^$/./; s/^/ /' "$rel/dactyl.asc"
} >"$rel/apt/dactyl.sources"

cat >"$rel/rpm/dactyl.repo" <<REPO
[dactyl]
name=Dactyl
baseurl=$base/rpm/\$basearch
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=$base/dactyl.asc
REPO

echo "packages and repositories signed by $fpr -> $rel/apt and $rel/rpm"
