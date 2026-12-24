#!/usr/bin/env python3
"""Update an installed Dactyl: dactyl-core, the window app and Dactyl's files, together."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

SIGNER = "dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc"
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")


class Stop(Exception):
    pass


def order(version):
    """sort key with semver's rule that 1.0.0-beta.2 comes before 1.0.0"""
    m = VERSION.fullmatch(version)
    if not m:
        raise Stop(f"not a version: {version!r}")
    pre = m[4]
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")] if pre else []
    return tuple(int(m[i]) for i in (1, 2, 3)), pre is None, parts


def fetch(url, dest):
    done = subprocess.run(["curl", "-fsSL", "--max-time", "60", url, "-o", dest], stderr=subprocess.DEVNULL)
    if done.returncode != 0:
        raise Stop(f"cannot download {url}")


def where_from(root):
    """(kind, share folder, what the installer recorded)"""
    if root.startswith("/nix/store/"):
        return "nix", None, {}
    share = os.path.dirname(root)
    if os.path.basename(root) == "client":
        if os.path.isfile(os.path.join(share, "package")):
            with open(os.path.join(share, "package")) as f:
                owner = (f.read().split() or [""])[0]
            return owner if owner in ("apt", "dnf") else "package", None, {}
        try:
            with open(os.path.join(share, "release.json")) as f:
                return "release", share, json.load(f)
        except (OSError, ValueError):
            return "unknown", share, {}
    return "source", None, {}


def how_else(kind, root):
    return {
        "package": "pacman owns this copy: update the dactyl-bin package with pacman or your aur helper",
        "apt": "apt owns this copy: sudo apt update && sudo apt install --only-upgrade dactyl",
        "dnf": "dnf owns this copy: sudo dnf upgrade dactyl",
        "nix": "this copy came from nix: nix profile upgrade --refresh dactyl, or nix flake update when it is a flake input",
        "source": f"this copy runs from source in {root}: pull there, then run clients/linux/setup/install.sh",
        "unknown": "no record of the installed version. install again: curl -fsSL https://get.dactyl.fly | sh",
    }[kind]


def latest(releases, channel):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "client.json")
        fetch(f"{releases}/client/{channel}.json", path)
        try:
            with open(path) as f:
                version = json.load(f)["version"]
        except (ValueError, KeyError, TypeError):
            raise Stop(f"{releases} sent a release file that cannot be read")
    order(str(version))
    return version


def checksum(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def verified_installer(releases, channel, have, tmp):
    script = os.path.join(tmp, "install.sh")
    fetch(f"{releases}/install.sh", script)
    if os.environ.get("DACTYL_UNSIGNED") == "1":
        return script
    if not shutil.which("ssh-keygen"):
        raise Stop("needs ssh-keygen (openssh) to check the release signature. nothing was changed")
    sums, sig, signers = (os.path.join(tmp, n) for n in ("SHA256SUMS", "SHA256SUMS.sig", "signers"))
    fetch(f"{releases}/SHA256SUMS", sums)
    fetch(f"{releases}/SHA256SUMS.sig", sig)
    with open(signers, "w") as f:
        f.write(SIGNER + "\n")
    with open(sums, "rb") as f:
        check = subprocess.run(["ssh-keygen", "-Y", "verify", "-q", "-f", signers, "-I", "dactyl-release",
                                "-n", "dactyl-release", "-s", sig], stdin=f, capture_output=True)
    if check.returncode != 0:
        raise Stop("the release signature does not verify. nothing was changed")
    with open(sums) as f:
        want = dict(reversed(line.split(None, 1)) for line in f.read().splitlines() if line.strip())
    if want.get("install.sh") != checksum(script):
        raise Stop("install.sh does not match the signed checksum list. nothing was changed")
    # an older release is signed too: compare the version the signed files carry
    client = os.path.join(tmp, "client.json")
    fetch(f"{releases}/client/{channel}.json", client)
    if want.get(f"client/{channel}.json") != checksum(client):
        raise Stop(f"client/{channel}.json does not match the signed checksum list. nothing was changed")
    with open(client) as f:
        signed = str(json.load(f)["version"])
    if order(signed) <= order(have):
        raise Stop(f"the signed release is {signed}, older than or the same as {have}. nothing was changed")
    return script


def install(share, releases, channel, have):
    with open(os.path.join(share, "update.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("another update is running")
        with tempfile.TemporaryDirectory() as tmp:
            script = verified_installer(releases, channel, have, tmp)
            env = {**os.environ, "DACTYL_RELEASES_URL": releases, "DACTYL_CHANNEL": channel,
                   "XDG_DATA_HOME": os.path.dirname(share)}
            if os.environ.get("DACTYL_UNSIGNED") != "1":
                env["DACTYL_SUMS_DIR"] = tmp
            if subprocess.run(["sh", script], env=env).returncode != 0:
                raise Stop("the update did not finish. run it again")


def main():
    args = argparse.ArgumentParser(prog="dactyl update", description=__doc__)
    args.add_argument("--check", action="store_true", help="say whether an update exists, change nothing")
    args.add_argument("--installed", action="store_true", help="print the installed version without using the network")
    args.add_argument("--json", action="store_true", help="print json (with --check or --installed)")
    opts = args.parse_args()

    root = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))
    kind, share, record = where_from(root)
    have = record.get("version")
    info = {"kind": kind, "installed": have, "latest": None, "available": False}
    if kind != "release":
        if opts.json:
            return print(json.dumps(info))
        raise Stop(how_else(kind, root))
    if opts.installed:
        return print(json.dumps(info) if opts.json else have)

    releases = (os.environ.get("DACTYL_RELEASES_URL") or record["releases"]).rstrip("/")
    channel = os.environ.get("DACTYL_CHANNEL") or record["channel"]
    new = latest(releases, channel)
    info.update(latest=new, available=order(new) > order(have))
    if opts.check and opts.json:
        return print(json.dumps(info))
    if not info["available"]:
        return print(f"dactyl {have} is the latest")
    if opts.check:
        return print(f"dactyl {new} is available (installed: {have}). run: dactyl update")
    print(f"updating dactyl {have} to {new}", flush=True)
    install(share, releases, channel, have)


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        sys.exit(f"dactyl: {e}")
    except KeyboardInterrupt:
        sys.exit(130)
