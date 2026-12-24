#!/bin/sh
# Points release.json at a release.
#   sh update.sh v<version> [release folder]
# With no folder it reads the signed list from get.dactyl.fly, or DACTYL_RELEASES_URL.
# A folder needs SHA256SUMS, SHA256SUMS.sig and client/<channel>.json.
# DACTYL_RELEASE_KEY_FILE and DACTYL_REF: another public key and git ref, for test builds.
# DACTYL_UNSIGNED=1 skips the signature. DACTYL_NIX_RELEASE writes another file.
set -eu
case $# in 1 | 2) ;; *) echo "usage: update.sh <tag> [release folder]" >&2; exit 2 ;; esac
tag=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo=$here/../..
key=${DACTYL_RELEASE_KEY_FILE:-$repo/services/install/release-key.pub}
releases=${DACTYL_RELEASES_URL:-https://get.dactyl.fly/releases}
channel=${DACTYL_CHANNEL:-beta}
version=${tag#v}
fail() { echo "update: $*" >&2; exit 1; }
if [ "$#" -eq 2 ]; then
  dir=$(CDPATH= cd -- "$2" && pwd)
else
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  mkdir "$dir/client"
  for f in SHA256SUMS SHA256SUMS.sig "client/$channel.json"; do
    curl -fsSL "$releases/$f" -o "$dir/$f" || fail "cannot download $f"
  done
fi

if [ "${DACTYL_UNSIGNED:-}" != 1 ]; then
  ssh-keygen -Y verify -q -f "$key" -I dactyl-release -n dactyl-release -s "$dir/SHA256SUMS.sig" <"$dir/SHA256SUMS" \
    || fail "the release signature does not verify"
fi

# app.lock as the release had it, since it picks the herdr-app that release was tested with
lock=$(git -C "$repo" show "${DACTYL_REF:-$tag}:services/install/app.lock") || fail "no ${DACTYL_REF:-tag $tag} in this checkout"

LOCK=$lock python3 -I - "$dir" "$version" "$channel" "$releases" "${DACTYL_NIX_RELEASE:-$here/release.json}" <<'PY'
import hashlib, json, os, pathlib, re, sys

folder, version, channel, releases, out = sys.argv[1:]
folder = pathlib.Path(folder)

def stop(message):
    sys.exit(f"update: {message}")

sums = {}
for line in (folder / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split()
    sums[name] = digest

def listed(name):
    if name not in sums:
        stop(f"SHA256SUMS does not list {name}")
    # github keeps every release, get.dactyl.fly only the newest
    return {
        "urls": [
            f"https://github.com/matmanna/dactyl/releases/download/v{version}/{name.rsplit('/', 1)[-1]}",
            f"{releases.rstrip('/')}/{name}",
        ],
        "sha256": sums[name],
    }

# an older release is signed too: the list must carry the version asked for
pointer = folder / "client" / f"{channel}.json"
if sums.get(f"client/{channel}.json") != hashlib.sha256(pointer.read_bytes()).hexdigest():
    stop(f"client/{channel}.json does not match SHA256SUMS")
if json.loads(pointer.read_text())["version"] != version:
    stop(f"this release folder is not {version}")

lock = dict(line.split("=", 1) for line in os.environ["LOCK"].splitlines() if "=" in line)
core = {m[1] for name in sums if (m := re.fullmatch(r"core/([^/]+)/dactyl-core-linux-[^/]+\.tar\.gz", name))}
if len(core) != 1:
    stop("SHA256SUMS does not say which dactyl-core this is")
core = core.pop()

systems = {}
for arch in ("x86_64", "aarch64"):
    name = f"herdr-app-linux-{arch}.tar.gz"
    # a platform whose dactyl-core did not build is left out, as in the release
    if f"core/{core}/dactyl-core-linux-{arch}.tar.gz" not in sums:
        continue
    systems[f"{arch}-linux"] = {
        "core": {**listed(f"core/{core}/dactyl-core-linux-{arch}.tar.gz"), "name": f"dactyl-core-{core}-{arch}.tar.gz"},
        "herdr-app": {
            "url": f"{lock['source']}/{lock['version']}/{name}",
            "sha256": lock[f"linux-{arch}"],
            "name": f"herdr-app-{lock['version']}-{arch}.tar.gz",
        },
    }
if not systems:
    stop("no linux build in this release")

release = {"version": version, "client": listed(f"client/dactyl-client-{version}.tar.gz"), "systems": systems}
pathlib.Path(out).write_text(json.dumps(release, indent=2) + "\n")
PY
echo "release.json is at $tag"
