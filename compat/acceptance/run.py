#!/usr/bin/env python3
"""runs rex plugins against a dactyl checkout, each inside its own bubblewrap sandbox

  run.py WORKTREE [PLUGIN...]     test the named plugins, or the whole acceptance set
  run.py --fetch [PLUGIN...]      download the pinned sources and programs
  run.py --list                   print the plugin names
"""
import argparse, datetime, fcntl, hashlib, json, os, re, shutil, signal, subprocess, sys, tarfile, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
STORE = os.environ.get("DACTYL_ACCEPTANCE_DIR") or os.path.expanduser("~/.cache/dactyl/acceptance")
LOCK = os.environ.get("DACTYL_ACCEPTANCE_LOCK") or os.path.join(STORE, "lock")
PARTS = ("compat", "clients", "agents", "services", "VERSION")
ORDER = ("setup", "loads", "commands", "keys", "runs", "window")
LIMIT = 300


def plugins():
    with open(os.path.join(HERE, "plugins.json")) as f:
        return json.load(f)["plugins"]


def pick(names):
    known = plugins()
    if not names:
        return [p for p in known if not p.get("stretch")]
    by = {p["name"]: p for p in known} | {p["repo"]: p for p in known}
    missing = [n for n in names if n not in by]
    if missing:
        sys.exit("no plugin called %s, --list prints them" % ", ".join(missing))
    return [by[n] for n in names]


def source_of(plugin):
    return os.path.join(STORE, "src", plugin["repo"].replace("/", "__"))


def git(*args):
    env = {"PATH": os.environ["PATH"], "HOME": STORE, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.symlinks=false", *args], env=env, check=True)


def fetch_source(plugin):
    to = source_of(plugin)
    if os.path.isdir(to):
        return
    os.makedirs(to + ".part")
    git("-C", to + ".part", "init", "-q")
    git("-C", to + ".part", "remote", "add", "origin", "https://github.com/" + plugin["repo"])
    git("-C", to + ".part", "fetch", "-q", "--depth", "1", "--filter=blob:none", "--no-recurse-submodules", "origin", plugin["commit"])
    if plugin.get("paths"):
        git("-C", to + ".part", "sparse-checkout", "set", "--no-cone", *plugin["paths"])
    git("-C", to + ".part", "checkout", "-q", "FETCH_HEAD")
    os.rename(to + ".part", to)


def fetch_program(program):
    to = os.path.join(STORE, "bin", program["name"])
    if os.path.isdir(to):
        return
    part = to + ".part"
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    held = os.path.join(part, program["url"].rsplit("/", 1)[1])
    with urllib.request.urlopen(program["url"], timeout=120) as r, open(held, "wb") as f:
        shutil.copyfileobj(r, f)
    with open(held, "rb") as f:
        got = hashlib.sha256(f.read()).hexdigest()
    if got != program["sha256"]:
        shutil.rmtree(part)
        sys.exit("%s: expected sha256 %s, got %s" % (program["url"], program["sha256"], got))
    if ".tar." in held:
        with tarfile.open(held) as t:
            t.extractall(part, filter="data")
        os.unlink(held)
    else:
        os.chmod(held, 0o755)
    os.rename(part, to)


def fetch(chosen):
    os.makedirs(os.path.join(STORE, "src"), exist_ok=True)
    for p in chosen:
        print("fetching", p["name"], flush=True)
        fetch_source(p)
        for program in p.get("programs", []):
            fetch_program(program)


def commit_of(tree):
    """the commit and branch a checkout is on, read from git's files so nothing runs in it"""
    def read(*parts):
        try:
            with open(os.path.join(*parts)) as f:
                return f.read().strip()
        except OSError:
            return ""
    dot = os.path.join(tree, ".git")
    folder = dot if os.path.isdir(dot) else os.path.join(tree, read(dot).removeprefix("gitdir: "))
    head = read(folder, "HEAD")
    if not head.startswith("ref: "):
        return head, "detached"
    ref = head[5:]
    shared = os.path.normpath(os.path.join(folder, read(folder, "commondir") or "."))
    found = read(shared, ref)
    if not found:
        found = next((l.split()[0] for l in read(shared, "packed-refs").splitlines() if l.endswith(" " + ref)), "")
    return found, ref.removeprefix("refs/heads/")


def snapshot(tree, to):
    """a copy, so an edit made during the run cannot mix two states"""
    os.makedirs(to)
    digest = hashlib.sha256()
    for part in PARTS:
        held = os.path.join(tree, part)
        if os.path.isdir(held):
            shutil.copytree(held, os.path.join(to, part), symlinks=True, ignore=shutil.ignore_patterns("node_modules", "__pycache__", "target", ".git"))
        elif os.path.exists(held):
            shutil.copy2(held, to)
    for root, dirs, names in os.walk(to):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(root, name)
            digest.update(os.path.relpath(path, to).encode())
            if not os.path.islink(path):
                with open(path, "rb") as f:
                    digest.update(f.read())
    return digest.hexdigest()[:12]


# rex's own server, for the sandboxes that stand in for a cloud's. without it dactyl's server for rex's apps answers there
REX = os.environ.get("REX_BIN") or os.path.expanduser("~/.local/opt/rex/1.0.1/rex")


def program(name, env):
    found = os.environ.get(env) or shutil.which(name) or os.path.expanduser("~/.local/bin/" + name)
    found = os.path.realpath(found)
    if not os.access(found, os.X_OK):
        sys.exit("no %s: set %s to one" % (name, env))
    return found


def sandbox(tree, scratch, plugin, argv):
    """only the scratch folder can be written. no network, no home, no sockets of the running session"""
    args = ["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", "/var/tmp", "--tmpfs", "/root"]
    for more in ("/mnt", "/media", "/srv"):
        if os.path.isdir(more) and not os.path.islink(more):
            args += ["--tmpfs", more]
    args += ["--bind", scratch, "/tmp/w", "--ro-bind", tree, "/tmp/dactyl", "--ro-bind", HERE, "/tmp/acceptance",
             "--ro-bind", program("dactyl-core", "DACTYL_CORE"), "/tmp/bin/dactyl-core",
             "--ro-bind", program("herdr-app", "DACTYL_HERDR_APP"), "/tmp/bin/herdr-app"]
    if os.access(REX, os.X_OK):
        args += ["--ro-bind", os.path.realpath(REX), "/tmp/real-rex/rex"]
    if plugin:
        args += ["--ro-bind", source_of(plugin), "/tmp/plugin"]
        for p in plugin.get("programs", []):
            args += ["--ro-bind", os.path.join(STORE, "bin", p["name"]), "/tmp/programs/" + p["name"]]
    args += ["--dev", "/dev"]
    # the window draws with vulkan. a render node can draw but not read the screen
    for node in sorted(os.listdir("/dev/dri")) if os.path.isdir("/dev/dri") else []:
        if node.startswith("renderD"):
            args += ["--dev-bind", "/dev/dri/" + node, "/dev/dri/" + node]
    return args + ["--proc", "/proc", "--unshare-net", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--hostname", "accept", "--die-with-parent",
                   "--new-session", "--cap-drop", "ALL", "--clearenv", "--setenv", "HOME", "/tmp/w/home", "--setenv", "PATH", "/usr/bin:/bin",
                   "--setenv", "LANG", "C.UTF-8", "--chdir", "/tmp/w", "--", *argv]


class Turn:
    """the shared lock, given back every few minutes so others waiting for it get a turn"""
    def __init__(self):
        self.file, self.since = open(LOCK, "a"), None

    def take(self):
        if self.since and time.monotonic() - self.since > 180:
            fcntl.flock(self.file, fcntl.LOCK_UN)
            self.since = None
            time.sleep(2)
        if not self.since:
            fcntl.flock(self.file, fcntl.LOCK_EX)
            self.since = time.monotonic()


def test(plugin, tree, out, keep):
    scratch = tempfile.mkdtemp(prefix="run.", dir=STORE)
    held = {}
    try:
        argv = sandbox(tree, scratch, plugin, ["python3", "-I", "/tmp/acceptance/drive.py", plugin["name"]])
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        try:
            said, _ = p.communicate(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            p.kill()
            said, _ = p.communicate()
            said += "\nstopped after %d seconds" % LIMIT
        except BaseException:
            p.kill()
            p.wait()
            raise
        try:
            with open(os.path.join(scratch, "checks.jsonl")) as f:
                for line in f:
                    c = json.loads(line)
                    held[c["check"]] = c
        except OSError:
            pass
        wanted = [c for c in ORDER if c in plugin["checks"]]
        for name in wanted:
            held.setdefault(name, {"check": name, "ok": False, "detail": "not reached: " + (said.strip().splitlines() or ["no output"])[-1][:300]})
        shots = os.path.join(scratch, "shots")
        for shot in sorted(os.listdir(shots)) if os.path.isdir(shots) else []:
            os.makedirs(out, exist_ok=True)
            shutil.copy(os.path.join(shots, shot), os.path.join(out, plugin["name"] + "-" + shot))
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, plugin["name"] + ".log"), "w") as f:
            f.write(said)
        return [held[name] for name in wanted]
    finally:
        if keep:
            print("kept", scratch)
        else:
            shutil.rmtree(scratch, ignore_errors=True)


def table(rows, names):
    mark = lambda r, c: next(("pass" if x["ok"] else "fail" for x in r["checks"] if x["check"] == c), "-")
    lines = ["| plugin | %s | first failure |" % " | ".join(names), "| --- |" + " --- |" * (len(names) + 1)]
    for r in rows:
        first = next((x for x in r["checks"] if not x["ok"]), None)
        why = "%s: %s" % (first["check"], first["detail"]) if first else ""
        lines.append("| %s | %s | %s |" % (r["plugin"], " | ".join(mark(r, c) for c in names), re.sub(r"\s+", " ", why).replace("|", "\\|")[:240]))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("worktree", nargs="?")
    ap.add_argument("plugin", nargs="*")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep the scratch folders")
    ap.add_argument("--shell", action="store_true", help="open a shell in the sandbox of one plugin")
    ap.add_argument("--window", action="store_true", help="with --shell: open the hidden window first")
    a = ap.parse_args()
    if a.list:
        print("\n".join(p["name"] for p in plugins()))
        return 0
    os.makedirs(STORE, exist_ok=True)
    if a.fetch:
        fetch(pick([x for x in [a.worktree, *a.plugin] if x]))
        return 0
    if not a.worktree or not os.path.isdir(os.path.join(a.worktree, "compat/rex-lua")):
        ap.error("name a dactyl checkout")
    if not shutil.which("bwrap"):
        sys.exit("needs bwrap (bubblewrap): plugins are only run inside it")
    # so a stopped run also clears its folders
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    chosen = pick(a.plugin)
    for p in chosen:
        for path in [source_of(p)] + [os.path.join(STORE, "bin", x["name"]) for x in p.get("programs", [])]:
            if not os.path.isdir(path):
                sys.exit("%s is not here: run --fetch %s first" % (path, p["name"]))
    tree = os.path.realpath(a.worktree)
    commit, branch = commit_of(tree)
    held = tempfile.mkdtemp(prefix="tree.", dir=STORE)
    try:
        content = snapshot(tree, os.path.join(held, "dactyl"))
        if a.shell:
            scratch = tempfile.mkdtemp(prefix="run.", dir=STORE)
            argv = sandbox(os.path.join(held, "dactyl"), scratch, chosen[0], ["python3", "-I", "/tmp/acceptance/drive.py", chosen[0]["name"], "--shell", *(["--window"] if a.window else [])])
            argv.remove("--new-session")
            try:
                return subprocess.run(argv).returncode
            finally:
                if a.keep:
                    print("kept", scratch)
                else:
                    shutil.rmtree(scratch, ignore_errors=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        base = os.path.join(STORE, "results-%s-%s" % (branch.replace("/", "-"), stamp))
        print("testing %s at %s, content %s" % (branch, commit[:12], content), flush=True)
        rows, turn = [], Turn()
        for p in chosen:
            turn.take()
            checks = test(p, os.path.join(held, "dactyl"), base, a.keep)
            for c in checks:
                print("%s | %s | %s | %s" % (p["name"], c["check"], "pass" if c["ok"] else "fail", re.sub(r"\s+", " ", c["detail"])), flush=True)
            rows.append({"plugin": p["name"], "repo": p["repo"], "commit": p["commit"], "works": all(c["ok"] for c in checks), "checks": checks})
            works = sum(r["works"] for r in rows)
            with open(base + ".json", "w") as f:
                json.dump({"branch": branch, "commit": commit, "content": content, "at": stamp, "works": works, "tested": len(rows), "plugins": rows}, f, indent=1)
            with open(base + ".md", "w") as f:
                f.write("%s at %s: %d of %d work\n\n%s" % (branch, commit[:12], works, len(rows), table(rows, ORDER)))
        print("%d of %d tested plugins work. results: %s.md" % (works, len(rows), base))
        return 0 if works == len(rows) else 1
    finally:
        shutil.rmtree(held, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
