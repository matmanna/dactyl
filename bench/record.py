"""what goes into every benchmark result file beside the numbers: date, machine, settings and tool versions"""
import datetime
import hashlib
import json
import os
import platform
import subprocess
import time

HERE = os.path.dirname(os.path.realpath(__file__))
RESULTS = os.path.join(HERE, "results")


def first(path, prefix):
    try:
        with open(path) as f:
            return next((line.split(":", 1)[1].strip() for line in f if line.startswith(prefix)), None)
    except OSError:
        return None


def machine():
    """no host name, user name or paths, since the file is public once committed"""
    try:
        system = platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        system = None
    memory = first("/proc/meminfo", "MemTotal")
    return {
        "cpu": first("/proc/cpuinfo", "model name"), "cpus": os.cpu_count(),
        "memory_mb": int(memory.split()[0]) // 1024 if memory else None,
        "kernel": os.uname().release, "arch": os.uname().machine, "system": system,
        "python": platform.python_version(),
    }


def commit(folder=HERE):
    """the checkout's commit, with -dirty when tracked files differ from it"""
    try:
        return subprocess.run(["git", "-C", folder, "describe", "--always", "--abbrev=40", "--exclude=*", "--dirty"],
                              check=True, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def binary(path, args=("--version",), env=None):
    """version text, size and hash of one program. the hash tells apart builds that print the same version"""
    path = os.path.realpath(path)
    with open(path, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    found = {"version": None, "sha256": digest, "bytes": os.path.getsize(path)}
    if args:
        try:
            p = subprocess.run([path, *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
            found["version"] = "\n".join((p.stdout or p.stderr).strip().splitlines()[:2]) or None
        except (OSError, subprocess.SubprocessError):
            pass
    return found


def scripts(folder):
    """one hash over the python and lua files of a runtime folder"""
    digest = hashlib.sha256()
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and (name.endswith((".py", ".lua")) or "." not in name):
            with open(path, "rb") as f:
                digest.update(name.encode() + b"\0" + f.read())
    return {"commit": commit(folder), "sha256": digest.hexdigest()}


def start(kind, mode, settings):
    return {
        "kind": kind, "mode": mode, "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "suite_commit": commit(), "machine": machine(), "load_before": list(os.getloadavg()), "settings": settings, "versions": {},
    }


def write(report, out=None):
    """only *-full.json is tracked by git; see bench/.gitignore"""
    report["load_after"] = list(os.getloadavg())
    out = out or os.path.join(RESULTS, f"{time.strftime('%Y%m%d-%H%M%S')}-{report['kind']}-{report['mode']}.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    return out
