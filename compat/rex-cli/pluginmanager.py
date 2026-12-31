"""dactyl plugin: installs lua plugins from git repositories. compat/rex-lua/pluginstore.py says where they are kept.

installing only fetches files. nothing of a plugin runs until it is turned on, and nothing is fetched
unless a command asks for it.
"""
import configparser
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [p for p in [os.path.join(HERE, "..", "rex-lua")] if p not in sys.path]
import plugincheck  # noqa: E402
import plugins  # noqa: E402
import pluginstore as store  # noqa: E402

TRIED = os.path.join(HERE, "tried-plugins.json")
MORE = "https://github.com/beejmaxx/awesome-rex"
MAX_FILES, MAX_BYTES, FETCH_SECONDS = 5000, 100 * 1024 * 1024, 120
COMMIT = re.compile(r"[0-9a-f]{40}")
REF = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/+-]*")
BUILD = ("Makefile", "makefile", "Cargo.toml", "go.mod", "package.json", "build.zig", "CMakeLists.txt", "build.sh", "install.sh")
READMES = ("README.md", "readme.md", "Readme.md", "README", "README.markdown")
MARKER = ".staging-"
NEEDS_LUA = "Plugins need LuaJIT or Lua 5.1, and neither is installed"


class Stop(Exception):
    pass


# ---- what a link names

class Source:
    def __init__(self, name, url, ref=None, commit=None, sub="", tree=None):
        self.name, self.url, self.ref, self.commit, self.sub, self.tree = name, url, ref, commit, sub, tree
        self.near = bool(url) and url.startswith("/")


def file_urls():
    """only the tests set this: a file: link would copy from any folder it names"""
    return os.environ.get("DACTYL_PLUGIN_TEST_FILE_URLS") == "1"


def parse(text):
    text = text.strip()
    if re.search(r"[\s\x00-\x1f\x7f?#\\]", text):
        raise Stop("that is not a link to a repository")
    ref = tree = None
    if "://" not in text:
        first = text.split("/", 1)[0]
        text = "https://" + text if "." in first and text.count("/") >= 2 else "https://github.com/" + text
    scheme, rest = text.split("://", 1)
    if scheme != "https" and not (scheme == "file" and file_urls()):
        raise Stop("use an https link, or owner/repo")
    host, _, path = rest.partition("/")
    if "@" in host:
        raise Stop("leave the user name or token out of the link")
    if scheme == "https" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*(\.[A-Za-z0-9-]+)*(:\d+)?", host):
        raise Stop("that is not a link to a repository")
    if "@" in path:
        path, ref = path.split("@", 1)
        if not REF.fullmatch(ref) or ".." in ref:
            raise Stop("%s is not a branch, tag or commit" % ref)
    parts = [p for p in path.split("/") if p]
    if "tree" in parts[2:] or "blob" in parts[2:]:
        at = next(i for i, p in enumerate(parts) if i >= 2 and p in ("tree", "blob"))
        if parts[at] == "blob" or not parts[at + 1:]:
            raise Stop("use the link of the repository or of a folder in it, not of a file")
        if ref:
            raise Stop("the link already names a branch")
        tree, parts = parts[at + 1:], parts[:at - 1 if parts[at - 1] == "-" else at]
        if not all(store.PART.fullmatch(p) for p in tree):
            raise Stop("that folder's name cannot be used")
    if parts and parts[-1].endswith(".git"):
        parts[-1] = parts[-1][:-4]
    if len(parts) == 1 and scheme == "https" and host != "github.com":
        parts = [host.split(":")[0], *parts]
    # any deeper folder but the last two only says where a server keeps the repository
    name = "/".join(parts[-2:])
    if not store.valid(name) or "github.com" == host and len(parts) != 2:
        raise Stop("that is not a link to a repository. use owner/repo or https://github.com/owner/repo")
    url = "%s://%s/%s" % (scheme, host, "/".join(parts) if host != parts[0] else parts[-1])
    commit = ref if ref and COMMIT.fullmatch(ref) else None
    if ref and not commit and re.fullmatch(r"[0-9a-f]{7,39}", ref):
        raise Stop("give the whole commit, all 40 characters of it")
    return Source(name, url, ref, commit, "", tree)


def bare_repository(folder):
    return os.path.isfile(folder + "/HEAD") and os.path.isdir(folder + "/objects") and os.path.isdir(folder + "/refs")


def address(source):
    """what git is given. of a bare path it also tries path.git, which is another folder"""
    inner = source.url + "/.git"
    return inner if source.near and os.path.exists(inner) else source.url


def local(text):
    """a repository of this computer, named by its path"""
    folder = os.path.realpath(os.path.expanduser(text))
    if not folder.isprintable() or not os.path.isdir(folder):
        raise Stop("there is no folder %s" % ascii(text)[1:-1])
    if not os.path.exists(os.path.join(folder, ".git")) and not bare_repository(folder):
        raise Stop("%s is not a git repository. run git init and commit there first" % folder)
    name = "local/" + re.sub(r"\.git$", "", os.path.basename(folder))
    if not store.valid(name):
        raise Stop("that folder's name cannot be used")
    return Source(name, folder)


def source_of(text):
    return local(text) if text.startswith(("/", "./", "../", "~")) or text in (".", "..") else parse(text)


# ---- git, with nothing of the user's own setup and no hook of anyone's

def git(args, cwd=None, seconds=30, watch=None, near=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "SSH_ASKPASS"}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
               GIT_ALLOW_PROTOCOL="file" if near else "https:file" if file_urls() else "https", GIT_ASKPASS="true", LC_ALL="C")
    argv = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", "-c", "credential.helper=",
            "-c", "submodule.recurse=false", "-c", "gc.auto=0", *args]
    try:
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
    except FileNotFoundError:
        raise Stop("git is not installed")
    end = time.monotonic() + seconds
    while True:
        try:
            out, err = p.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            why = "it took more than %d seconds" % seconds if time.monotonic() > end else watch and watch()
            if why:
                with contextlib.suppress(OSError):
                    os.killpg(p.pid, 9)
                p.communicate()
                raise Stop(why)
    if p.returncode:
        lines = [l for l in err.decode("utf-8", "replace").splitlines() if l.strip()]
        said = next((l for l in lines if l.startswith(("fatal:", "error:"))), lines[-1] if lines else "git failed")
        if "could not read Username" in said or "Authentication failed" in said or "not found" in said:
            raise Stop("no public repository there")
        raise Stop(re.sub(r"^(fatal|error): ", "", said))
    return out


def resolve(source):
    """fills in the commit, and what of a tree link is the branch and what is the folder"""
    if source.tree and COMMIT.fullmatch(source.tree[0]):
        source.ref = source.commit = source.tree[0]
        source.sub = "/".join(source.tree[1:])
    if source.commit:
        return
    refs = {}
    # not where the person is: a repository there can have settings that change addresses
    for line in git(["ls-remote", "--", address(source), "HEAD", "refs/heads/*", "refs/tags/*"], os.path.sep,
                    near=source.near).decode("utf-8", "replace").splitlines():
        commit, _, ref = line.partition("\t")
        refs[ref] = commit
    def of(name):
        return refs.get("refs/heads/" + name) or refs.get("refs/tags/%s^{}" % name) or refs.get("refs/tags/" + name)
    if source.tree:
        n = next((n for n in range(len(source.tree), 0, -1) if of("/".join(source.tree[:n]))), 0)
        if not n:
            raise Stop("%s has no branch or tag called %s" % (source.name, source.tree[0]))
        source.ref, source.sub = "/".join(source.tree[:n]), "/".join(source.tree[n:])
    source.commit = of(source.ref) if source.ref else refs.get("HEAD")
    if not source.commit:
        raise Stop("%s has no branch or tag called %s" % (source.name, source.ref) if source.ref else "the repository is empty")


def size_of(folder):
    total = 0
    for base, _, names in os.walk(folder):
        for name in names:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(base, name)).st_size
    return total


def check_tree(folder, commit):
    """refuses what should not reach the disk, before anything is checked out"""
    count = total = 0
    for entry in git(["ls-tree", "-r", "-l", "-z", commit], folder).split(b"\0"):
        if not entry:
            continue
        head, _, path = entry.partition(b"\t")
        mode, _, blob, size = head.split()
        count += 1
        total += int(size) if size.isdigit() else 0
        if mode == b"120000":
            path = os.fsdecode(path)
            target = os.fsdecode(git(["cat-file", "blob", blob.decode()], folder))
            inside = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if os.path.isabs(target) or inside.split("/")[0] in ("..", ".git"):
                raise Stop("%s is a link to a place outside the repository" % path)
    if count > MAX_FILES:
        raise Stop("it has %d files, more than the %d a plugin may have" % (count, MAX_FILES))
    if total > MAX_BYTES:
        raise Stop("it is larger than the %d MB a plugin may be" % (MAX_BYTES >> 20))


def fetch(source, into):
    git(["init", "-q", "--template=", into])
    big = "it is larger than the %d MB a plugin may be" % (MAX_BYTES >> 20)
    git(["fetch", "-q", "--depth", "1", "--no-tags", "--no-recurse-submodules", "--", address(source), source.commit], into, FETCH_SECONDS,
        lambda: big if size_of(into) > MAX_BYTES else None, source.near)
    check_tree(into, source.commit)
    git(["checkout", "-q", "--detach", source.commit], into)
    if source.sub and not os.path.isdir(os.path.join(into, source.sub)):
        raise Stop("%s has no folder %s" % (source.name, source.sub))


@contextlib.contextmanager
def staging():
    """a folder beside the plugins, so that putting a finished one in place is one rename"""
    root = store.root()
    os.makedirs(root, exist_ok=True)
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if name.startswith(MARKER) and time.time() - os.lstat(path).st_mtime > 3600:
            shutil.rmtree(path, ignore_errors=True)
    folder = tempfile.mkdtemp(prefix=MARKER, dir=root)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        tidy()


def tidy():
    """no folder of ours stays once there is nothing in it"""
    root = store.root()
    if not store_safe(store.locked):
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(root, store.STUB))
    with contextlib.suppress(OSError):
        os.rmdir(root)


def store_safe(read):
    """a file the user broke is reported, never written over"""
    try:
        return read()
    except ValueError as e:
        raise Stop(str(e))


# ---- reading a plugin without running it

def lua_files(folder):
    out = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in store.ASIDE and d != "node_modules")
        out += [os.path.join(base, n) for n in sorted(names) if n.endswith(".lua")]
    return out[:500]


def text_of(path, limit=1 << 20):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def bare(text):
    """lua without its comments. a string that holds two dashes loses its end, which only hides a name"""
    return re.sub(r"--[^\n]*", "", re.sub(r"--\[(=*)\[.*?\]\1\]", "", text, flags=re.S))


def field(text, name):
    m = re.search(r"\b%s\s*=\s*(['\"])((?:(?!\1)[^\\\n])*)\1" % name, text)
    return m[2] if m else None


def declared(folder):
    """what the files say they add, as far as it is written out in them"""
    actions, blocks, keys, calls, drawn = {}, {}, {}, {}, {}
    for path in lua_files(folder):
        text = bare(text_of(path))
        found = [(m.start(), m[1]) for m in re.finditer(r"\brex\.(action|block_type)\s*[({]", text)]
        for n, (start, kind) in enumerate(found):
            part = text[start:found[n + 1][0] if n + 1 < len(found) else len(text)]
            name = field(part[:4000], "name")
            if not name:
                continue
            if kind == "action":
                actions[name] = {"name": name, "title": field(part[:4000], "title") or name}
                for call in plugincheck.calls_in(part):
                    calls.setdefault(call, set()).add(name)
            else:
                blocks[name] = {"flavor": name, "title": field(part[:4000], "title") or name}
                for call in plugincheck.calls_in(part):
                    drawn.setdefault(call, set()).add(name)
        for m in re.finditer(r"\brex\.bind\s*\(\s*(['\"])([^'\"\n]+)\1\s*,\s*(?:(['\"])([\w.]+)\3)?", text):
            keys[m[2]] = {"key": m[2], "action": m[4]}
    return list(actions.values()), list(blocks.values()), list(keys.values()), calls, drawn


def spoken(call):
    """a name from plugincheck.py as a sentence takes it: "action pane.x" is the pane.x action"""
    kind, _, name = call.partition(" ")
    return {"action": "the %s action", "event": "the %s event", "call": 'rex.call("%s")'}[kind] % name if name else call


def about(folder, sub):
    """the first plain sentence of the readme"""
    for place in dict.fromkeys((os.path.join(folder, sub), folder)):
        for name in READMES:
            fenced = False
            for line in text_of(os.path.join(place, name), 20000).splitlines():
                line = line.strip()
                if line.startswith("```"):
                    fenced = not fenced
                if fenced or not re.match(r"[A-Za-z0-9*_`\[]", line) or line.startswith("[!"):
                    continue
                line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)
                line = re.sub(r"[*`]|<[^>]*>", "", line).strip()
                if len(line) > 20:
                    return line if len(line) <= 200 else line[:197].rstrip() + "..."
    return ""


def entry_hints(folder):
    """folders that would load if the link named them"""
    out = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in store.ASIDE and d != "node_modules")
        rel = os.path.relpath(base, folder)
        if rel.count("/") > 2:
            dirs[:] = []
        text = bare(text_of(os.path.join(base, "init.lua"))) if "init.lua" in names else ""
        if rel != "." and re.search(r"\brex\.(action|block_type|plugin|bind)\b", text):
            out.append(rel)
    return out[:3]


def needs():
    """what this computer lacks before any plugin can load"""
    return None if plugins.lua().has_lua() else NEEDS_LUA


def facts(folder, source, main=None):
    """everything the question before an install says"""
    place = os.path.join(folder, source.sub) if source.sub else folder
    found = store.layout(place, source.name.split("/")[-1], main)
    actions, blocks, keys, calls, drawn = declared(place)
    seen = plugincheck.scan(place)
    ran = next((t for t in tried()[1] if source.url == "https://github.com/" + t["name"]), None)
    known = ran["programs"] if ran and ran["commit"] == source.commit else []
    home = source.url if source.url and "://" in source.url else None
    return {
        "name": source.name, "source": source.url, "ref": source.ref, "path": source.sub or None, "commit": source.commit,
        "needs": needs(), "description": about(folder, source.sub), "readme": home + "#readme" if home else None,
        "loads": os.path.relpath(found["entry"], folder) if found else None,
        "actions": actions, "blocks": blocks, "keys": keys,
        "missing": [{"call": spoken(c), "actions": sorted(calls.get(c, ())), "blocks": sorted(drawn.get(c, ()))} for c in seen["missing"]],
        "partial": [spoken(c) for c in seen["partial"]],
        "mac_only": seen["mac_only"] if sys.platform != "darwin" else [],
        "programs": programs(seen["programs"]) + [dict(p, unnamed=True) for p in known if p["name"] not in seen["programs"]],
        "tried": ran["commit"] if ran else None,
        "build": [n for n in BUILD if os.path.isfile(os.path.join(place, n))],
    }


def refuse_empty(found, folder):
    if found["loads"]:
        return
    hints = entry_hints(folder)
    if hints and (found["source"] or "").startswith("/"):
        raise Stop("no plugin at the top of %s. there is one in %s, and a path takes only the top of a repository" % (found["name"], hints[0]))
    if hints:
        at = "%s/tree/%s/%s" % (found["source"], found["ref"] or found["commit"], hints[0])
        raise Stop("no plugin at the top of %s. there is one in %s: use %s" % (found["name"], hints[0], at))
    raise Stop("no plugin found in %s. if it has its own installer, follow its readme" % found["name"])


def lines(found, blocks=True):
    """the facts as text"""
    def names(things, key):
        return ", ".join(t[key] for t in things)
    out = ["%s, commit %s" % (found["name"], (found["commit"] or "none")[:12])]
    if found["description"]:
        out.append(found["description"])
    if found["needs"]:
        out.append(found["needs"])
    if found["source"]:
        out.append("from: " + found["source"])
    if found["actions"]:
        out.append("commands: " + names(found["actions"], "title"))
    if found["blocks"]:
        out.append("blocks: " + names(found["blocks"], "title"))
    if found["keys"]:
        out.append("asks for keys: " + names(found["keys"], "key"))
    named = [p for p in found["programs"] if not p.get("unnamed")]
    if named:
        out.append("programs named in its source: %s. it may run others" % names(named, "name"))
    gone = [p for p in found["programs"] if not p["installed"]]
    if gone:
        out.append("not installed: %s%s" % (names(gone, "name"), ". see " + found["readme"] if found["readme"] else ""))
    if found["build"]:
        out.append("has a build or install step, which dactyl runs only when you give its command: " + ", ".join(found["build"]))
    if found["mac_only"]:
        out.append("made for macos only: " + ", ".join(found["mac_only"]))
    for m in found["missing"]:
        hit = m["actions"] + m["blocks"]
        out.append("uses %s, which dactyl does not have%s" % (m["call"], ". affects: " + ", ".join(hit) if hit else ""))
    if found["partial"]:
        out.append("works in part: " + ", ".join(found["partial"]))
    return out


# ---- the files

def write(path, value):
    path = os.path.realpath(path)
    if not value:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, new = tempfile.mkstemp(prefix=".plugins-", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f, indent=2)
        f.write("\n")
    os.replace(new, path)


def save(name, lock=None, wish=None):
    """changes a plugin's two entries. False removes one, None leaves it"""
    if lock is not None:
        entries = store_safe(store.locked)
        put_entry(entries, name, lock)
        write(store.lock_file(), {"version": 1, "plugins": entries} if entries else {})
    if wish is not None:
        entries = store_safe(lambda: store.read(store.settings_file()))
        put_entry(entries, name, wish)
        write(store.settings_file(), entries)


def put_entry(entries, name, entry):
    entries.pop(name, None) if entry is False else entries.update({name: {k: v for k, v in entry.items() if v is not None}})


def known(text, rex):
    lock = store_safe(store.locked)
    if text in lock:
        return text, lock[text]
    low = text.lower().strip("/")
    found = [n for n in lock if n.lower() == low] or [n for n in lock if low in (n.lower().split("/", 1)[1], n.lower().rsplit("/", 1)[1])]
    if len(found) == 1:
        return found[0], lock[found[0]]
    raise rex.Fail(rex.NOT_FOUND, "dactyl: %s" % ("%s could be %s" % (text, " or ".join(found)) if found else "no plugin called " + text))


def wishes():
    return store_safe(store.settings)


def config_file():
    return plugins.lua().config_file()


def loaded():
    return plugins.report(config_file())


def failure(found, name):
    """why a plugin did not load. a file that does not report at all was stopped by the last thing turned on"""
    mine = next((m for m in found["managed"] if m["name"] == name), None)
    if mine:
        return mine.get("error")
    return plugins.error_of(found) or "it did not load"


def added(found, name):
    return {
        "actions": [{"name": a["name"], "title": a["title"]} for a in found["actions"] if a.get("managed") == name],
        "blocks": [{"flavor": b["flavor"], "title": b["title"]} for b in found["block_types"] if b.get("managed") == name],
        "keys": [{"key": b["key"], "action": b.get("action")} for b in found["bindings"] if b.get("managed") == name],
    }


def turn(name, on):
    """turns a plugin on or off, and off again when it does not load. gives (what it added, error).
    with no lua nothing can be tried, so it stays as it was"""
    wish = wishes().get(name) or {}
    lacking = needs() if on else None
    if lacking:
        on = wish.get("enabled") is True
    save(name, wish=dict(wish, enabled=on))
    lock = store_safe(store.locked)[name]
    error, new = None, {"actions": [], "blocks": [], "keys": []}
    if on and not lacking:
        path = os.path.join(store.root(), store.STUB)
        if not os.path.exists(path):
            open(path, "w").close()
        found = loaded()
        error = failure(found, name)
        new = added(found, name)
        if error:
            save(name, wish=dict(wish, enabled=False))
            new = {"actions": [], "blocks": [], "keys": []}
    if not lacking:
        save(name, lock=dict(lock, error=error))
    plugins.reload(config_file())
    return new, lacking or error


def is_on(name):
    return (wishes().get(name) or {}).get("enabled") is True


def build_step(rex, source, stage, found, kept):
    """the command a person gave to build a plugin with, run once they said yes to it. kept is the one from before"""
    if not (found["build"] or kept):
        return None
    if kept:
        command = kept
    else:
        sys.stderr.write("build command, as its readme gives it (empty for none): ")
        sys.stderr.flush()
        command = sys.stdin.readline().strip()
    if not command:
        return None
    if len(command) > 1000 or not command.isprintable():
        raise Stop("a build command is one line of plain text")
    where = os.path.join(stage, source.sub or "")
    rex.emit("build step: " + command)
    rex.emit("it runs in a new copy of the plugin's folder, with your full access")
    if not ask("run it?", False):
        if kept:
            raise Stop("the plugin was built with that command, so it is left as it is")
        return None
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    code = subprocess.run(["sh", "-c", command], cwd=where, env=env, stdin=subprocess.DEVNULL).returncode
    if code:
        raise Stop("the build step ended with code %d, so nothing was changed" % code)
    hide_built(stage)
    return command


def hide_built(folder):
    """what a build made or changed is not the person's own change, which would stop the next update"""
    made = git(["ls-files", "-z", "--others", "--exclude-standard", "--directory"], folder).split(b"\0")
    changed = [n for n in git(["ls-files", "-z", "--modified"], folder).split(b"\0") if n]
    if changed:
        git(["update-index", "--skip-worktree", "--", *changed], folder)
    os.makedirs(os.path.join(folder, ".git", "info"), exist_ok=True)
    with open(os.path.join(folder, ".git", "info", "exclude"), "ab") as f:
        f.writelines(b"/" + re.sub(rb"([\\*?\[\]!# ])", rb"\\\1", n) + b"\n" for n in made if n and b"\n" not in n)


def put_in_place(source, stage, build=None):
    """moves a checked out plugin to its folder and writes where it came from"""
    name = source.name
    place = store.folder(name)
    os.makedirs(os.path.dirname(place), exist_ok=True)
    old = stage + ".old"
    if os.path.lexists(place):
        os.rename(place, old)
    os.rename(stage, place)
    shutil.rmtree(old, ignore_errors=True)
    save(name, lock={"source": source.url, "ref": source.ref, "path": source.sub or None, "commit": source.commit, "build": build})


# ---- plugins that rex's own managers keep

def origin(folder):
    """(link, commit) of a clone, read from its files: running git there would use its configuration"""
    base = os.path.join(folder, ".git")
    if os.path.isfile(base):
        base = os.path.join(folder, text_of(base).partition("gitdir:")[2].strip())
    config = configparser.RawConfigParser(strict=False, allow_no_value=True, interpolation=None)
    with contextlib.suppress(configparser.Error):
        config.read_string("\n".join(l.strip() for l in text_of(os.path.join(base, "config")).splitlines()))
    link = config.get('remote "origin"', "url", fallback=None) if config.has_section('remote "origin"') else None
    m = re.fullmatch(r"(?:ssh://)?git@([^:/]+)[:/](.+)", link or "")
    link = "https://%s/%s" % (m[1], m[2]) if m else re.sub(r"^https://[^/@]*@", "https://", link or "")
    head = text_of(os.path.join(base, "HEAD")).strip()
    if head.startswith("ref: "):
        ref = head[5:]
        head = text_of(os.path.join(base, ref)).strip()
        if not head and ".." not in ref:
            packed = re.search(r"^([0-9a-f]{40}) %s$" % re.escape(ref), text_of(os.path.join(base, "packed-refs")), re.M)
            head = packed[1] if packed else ""
    return link or None, head if COMMIT.fullmatch(head) else None


def from_rex(found):
    """what a rex setup brought: the plugins of amber, lazy.rex and clutch.rex, and what its own files declare"""
    base = os.path.join(store.data_home(), "rex")
    out, folders = [], []
    for manager, below, deep in (("Amber", "plugins", 2), ("lazy.rex", "lazy", 1), ("clutch.rex", "clutch", 1)):
        level = [os.path.join(base, below)]
        for _ in range(deep):
            level = [os.path.join(p, n) for p in level if os.path.isdir(p) for n in sorted(os.listdir(p)) if not n.startswith(".")]
        folders += [(manager, p) for p in level if os.path.isdir(p)]
    read = [os.path.realpath(f) for f in (found or {}).get("files") or []]
    for manager, folder in folders:
        link, commit = origin(folder)
        try:
            source = parse(link) if link else None
        except Stop:
            source = None
        # the manager itself is a clone in its own folder
        if source and source.name.lower() in ("rawnly/amber", "taterdoge/lazy.rex", "kevinswiber/clutch.rex"):
            continue
        out.append({"name": source.name if source else os.path.basename(folder), "manager": manager, "commit": commit,
                    "source": source.url if source else None, "loaded": any(f.startswith(os.path.realpath(folder) + "/") for f in read)})
    config = config_file()
    rex_home = os.path.join(store.config_home(), "rex")
    if config and os.path.dirname(os.path.abspath(config)) == rex_home:
        kept = [os.path.realpath(p) + "/" for _, p in folders]
        entries = [d["name"] for d in found["plugins"] if not d.get("managed") and not any(
            os.path.realpath(d.get("module_file") or "").startswith(p) for p in kept)]
        for file in read:
            rel = os.path.relpath(file, os.path.realpath(rex_home))
            declares = re.search(r"\brex\.(action|block_type|plugin|bind)\b", bare(text_of(file)))
            if not rel.startswith("..") and rel.count("/") < 2 and file != os.path.realpath(config) and declares:
                entries.append(re.sub(r"(/init)?\.lua$", "", rel))
        out += [{"name": n, "manager": None, "commit": None, "source": None, "loaded": True} for n in dict.fromkeys(entries)]
    return out


# ---- the plugins of compat/acceptance that passed every check

def programs(names):
    """"a or b" is there when one of them is"""
    return [{"name": n, "installed": any(shutil.which(p) for p in n.split(" or "))} for n in names]


def tried():
    """(the day, the plugins). own_setup is one that its own program adds, so there is nothing here to load"""
    with open(TRIED, encoding="utf-8") as f:
        kept = json.load(f)
    return kept["tried_on"], [{"name": e["name"], "about": e.get("about"), "source": e["source"], "commit": e["commit"], "programs": programs(e["programs"]),
                               "readme": "https://github.com/%s#readme" % e["name"], "note": e.get("note"), "own_setup": bool(e.get("own_setup"))}
                              for e in kept["plugins"]]


# ---- the command line

def ask(question, default):
    sys.stderr.write("%s [%s] " % (question, "Y/n" if default else "y/N"))
    sys.stderr.flush()
    answer = sys.stdin.readline()
    if not answer:
        return False
    return answer.strip().lower() in ("y", "yes") if answer.strip() else default


def terminal():
    return sys.stdin.isatty() and sys.stderr.isatty()


RUNS = "it runs with your full access. dactyl does not limit it"


def tell_added(rex, name, new, error):
    if error == NEEDS_LUA:
        if not is_on(name):
            rex.emit("%s is installed and off. install one, then: dactyl plugin enable %s" % (name, name))
        raise rex.Fail(rex.FAILED, "dactyl: %s" % error)
    if error:
        rex.emit("%s did not load, so it is off: %s" % (name, error))
        raise rex.Fail(rex.FAILED, "dactyl: %s did not load" % name)
    rex.emit("%s is on" % name)
    if new["actions"]:
        rex.emit("commands: " + ", ".join(a["title"] for a in new["actions"]))
    if new["blocks"]:
        rex.emit("blocks: " + ", ".join(b["title"] for b in new["blocks"]))
    if new["keys"]:
        rex.emit("asks for keys: " + ", ".join(k["key"] for k in new["keys"]))


def outcome(rex, opts, name, found, on, new, error):
    if opts.get("json"):
        rex.emit_json({"plugin": found, "enabled": is_on(name), "added": new, "error": error})
        if error:
            sys.exit(rex.FAILED)
        return
    if on:
        return tell_added(rex, name, new, error)
    rex.emit("%s is installed and off. turn it on with: dactyl plugin enable %s" % (name, name))


def add(rex, opts, text):
    source = source_of(text)
    want = opts.get("commit")
    if want and not COMMIT.fullmatch(want):
        raise Stop("give the whole commit, all 40 characters of it")
    lock = store_safe(store.locked)
    resolve(source)
    source.commit = want or source.commit
    if source.sub:
        source.name += "/" + source.sub
    if not store.valid(source.name):
        raise Stop("that folder's name cannot be used")
    same = next((n for n in lock if store.folder(n).lower() == store.folder(source.name).lower()), None)
    if same and lock[same].get("source") != source.url:
        raise Stop("%s is already installed from %s. remove it first" % (same, lock[same].get("source")))
    if same and os.path.isdir(store.folder(same)):
        raise Stop("%s is already installed. dactyl plugin update %s fetches a newer one" % (same, same))
    if same:
        # the lock file came from another computer, and says which commit was in use there
        source.name, source.commit = same, want or lock[same].get("commit") or source.commit
    with staging() as folder:
        stage = os.path.join(folder, "new")
        fetch(source, stage)
        found = facts(stage, source)
        refuse_empty(found, stage)
        on = not opts.get("off")
        if not opts.get("json"):
            for line in [*lines(found), RUNS]:
                rex.emit(line)
        if on and not opts.get("yes"):
            if not terminal():
                on = False
            elif not ask("add it, switched off?" if found["needs"] else "add and turn it on?", not found["mac_only"]):
                raise Stop("nothing was added")
            elif found["needs"]:
                on = False
        build = lock[same].get("build") if same else None
        if terminal() and not opts.get("yes") and not opts.get("json"):
            build = build_step(rex, source, stage, found, build)
        elif build and not opts.get("json"):
            rex.emit("not built. it was built with `%s` before, and only a terminal without --yes asks to run that" % build)
        with plugins.locked("plugin-manager"):
            put_in_place(source, stage, build)
            new, error = turn(source.name, on)
    outcome(rex, opts, source.name, found, on, new, error)


def current(name, entry):
    source = Source(name, entry.get("source"), entry.get("ref"), entry.get("commit"), entry.get("path") or "")
    return source, facts(store.folder(name), source, (wishes().get(name) or {}).get("main"))


def update(rex, opts, name, entry):
    """True when there was something newer"""
    kept = entry.get("source") or ""
    source = local(kept) if kept.startswith("/") else parse(kept)
    if source.near and source.url != kept:
        raise Stop("%s leads to %s now. to use that one, remove %s and add it again" % (kept, source.url, name))
    source.name, source.sub, source.ref = name, entry.get("path") or "", entry.get("ref")
    place, old = store.folder(name), entry.get("commit") or ""
    if source.ref and COMMIT.fullmatch(source.ref):
        source.commit = source.ref
    resolve(source)
    source.commit = opts.get("commit") or source.commit
    if not COMMIT.fullmatch(source.commit):
        raise Stop("give the whole commit, all 40 characters of it")
    if source.commit == old and os.path.isdir(place):
        if opts.get("json"):
            rex.emit_json({"name": name, "old": old, "new": old, "updated": False})
        else:
            rex.emit("%s is up to date at %s" % (name, old[:12]))
        return
    if os.path.isdir(place) and git(["status", "--porcelain"], place).strip():
        raise Stop("%s has changes of your own in %s. move them, or remove the plugin and add it again" % (name, place))
    with staging() as folder:
        stage = os.path.join(folder, "new")
        fetch(source, stage)
        wish = wishes().get(name) or {}
        found = facts(stage, source, wish.get("main"))
        refuse_empty(found, stage)
        go = opts.get("yes") and not opts.get("check")
        if not opts.get("json"):
            rex.emit("%s: %s -> %s" % (name, old[:12] or "nothing", source.commit[:12]))
            for line in lines(found)[1:]:
                rex.emit(line)
            if not go and not opts.get("check") and terminal():
                go = ask("update?", not found["mac_only"])
        new, error, on = None, None, wish.get("enabled") is True
        if go:
            build = entry.get("build")
            if build and (opts.get("yes") or opts.get("json") or not terminal()):
                raise Stop("%s was built with `%s`. dactyl plugin update %s, in a terminal and without --yes, asks before it runs that again" % (name, build, name))
            build = build_step(rex, source, stage, found, build) if build else None
            with plugins.locked("plugin-manager"):
                put_in_place(source, stage, build)
                new, error = turn(name, on)
    if error == NEEDS_LUA:
        error = None
    if opts.get("json"):
        rex.emit_json({"name": name, "old": old, "new": source.commit, "updated": bool(go), "plugin": found,
                       "enabled": is_on(name), "added": new, "error": error})
        if error:
            sys.exit(rex.FAILED)
    elif not go:
        rex.emit("not updated" + ("" if terminal() or opts.get("check") else ". add --yes to update"))
    elif on and found["needs"]:
        rex.emit("updated")
    elif on:
        tell_added(rex, name, new, error)
    else:
        rex.emit("updated. %s is off" % name)


def remove(rex, name):
    with plugins.locked("plugin-manager"):
        place = store.folder(name)
        if os.path.lexists(place):
            gone = tempfile.mkdtemp(prefix=MARKER, dir=store.root())
            os.rename(place, os.path.join(gone, "old"))
            shutil.rmtree(gone, ignore_errors=True)
        with contextlib.suppress(OSError):
            os.rmdir(os.path.dirname(place))
        save(name, lock=False, wish=False)
        tidy()
        plugins.reload(config_file())


def listing():
    lock, wish, lacking = store_safe(store.locked), wishes(), needs()
    found = loaded()
    out = []
    for name, entry in lock.items():
        mine = wish.get(name) or {}
        on, there = mine.get("enabled") is True, os.path.isdir(store.folder(name))
        stopped = "its files are gone. add it again" if not there else lacking
        error = stopped or (failure(found, name) if on else entry.get("error"))
        out.append({"name": name, "source": entry.get("source"), "ref": entry.get("ref"), "path": entry.get("path"), "commit": entry.get("commit"),
                    "enabled": on, "error": error, "failed": bool(error and not stopped), "description": about(store.folder(name), entry.get("path") or ""),
                    "options": mine.get("options") or {}, **added(found, name)})
    day, ran = tried()
    # one in a folder of its repository is installed as owner/repo/folder
    have = {"/".join(n.lower().split("/")[:2]) for n in lock}
    return {"plugins": out, "needs": lacking, "from_rex": from_rex(found), "tried_on": day,
            "tried": [t for t in ran if t["name"].lower() not in have and not t["own_setup"]], "more": MORE}


def tell_tried(rex, opts):
    day, ran = tried()
    if opts.get("json"):
        return rex.emit_json({"tried_on": day, "plugins": ran})
    rex.emit("written for rex by other people. each one's main action worked here on %s. not a security review" % day)
    for t in ran:
        gone = [p["name"] for p in t["programs"] if not p["installed"]]
        rex.emit("\n" + t["name"] + (": " + t["about"][0].lower() + t["about"][1:] if t["about"] else ""))
        rex.emit("  " + ("its own program sets it up: see " + t["readme"] if t["own_setup"] else "dactyl plugin add %s --commit %s" % (
            t["source"] if "/tree/" in t["source"] else t["name"], t["commit"])))
        if t["note"]:
            rex.emit("  " + t["note"][0].lower() + t["note"][1:])
        if gone:
            rex.emit("  not installed: " + ", ".join(gone))


def command(rex, verb, ctx, opts, pos):
    if ctx.machine:
        raise rex.unsupported("plugin on another machine")
    try:
        run(rex, verb, opts, pos)
    except Stop as e:
        raise rex.Fail(rex.FAILED, "dactyl: %s" % e)
    except plugins.Error as e:
        raise rex.Fail(rex.FAILED, "dactyl: %s" % e)
    except BrokenPipeError:
        raise
    except OSError as e:
        raise rex.Fail(rex.FAILED, "dactyl: %s: %s" % (e.filename, e.strerror))


def run(rex, verb, opts, pos):
    def one(what="one NAME"):
        if len(pos) != 1:
            raise rex.Fail(rex.USAGE, "dactyl: plugin %s takes %s" % (verb, what))
        return pos[0]

    if verb == "add":
        return add(rex, opts, one("one link, or owner/repo"))
    if verb == "check":
        return check(rex, opts, one("a folder, a link or owner/repo"))
    if verb == "list":
        if opts.get("tried"):
            return tell_tried(rex, opts)
        now = listing()
        if opts.get("json"):
            return rex.emit_json(now)
        rows = [[p["name"], (p["commit"] or "")[:12], "failed" if p["error"] else "on" if p["enabled"] else "off", p["source"]] for p in now["plugins"]]
        rows += [[p["name"], (p["commit"] or "")[:12], "from your rex setup" + ("" if p["loaded"] else ", not loaded"), p["source"] or p["manager"]] for p in now["from_rex"]]
        rex.table(["PLUGIN", "COMMIT", "STATE", "FROM"], rows)
        for p in now["plugins"]:
            if p["error"]:
                rex.emit("%s: %s" % (p["name"], p["error"]))
        return
    if verb == "update" and not pos:
        if opts.get("commit") or opts.get("json"):
            raise rex.Fail(rex.USAGE, "dactyl: --commit and --json go with one NAME")
        failed = False
        for name, entry in store_safe(store.locked).items():
            try:
                update(rex, opts, name, entry)
            except Stop as e:
                failed = True
                sys.stderr.write(rex.shown("dactyl: %s: %s" % (name, e)) + "\n")
            except rex.Fail as e:
                failed = True
                sys.stderr.write(rex.shown(e.message) + "\n")
        if failed:
            sys.exit(rex.FAILED)
        return

    if verb == "options" and len(pos) not in (1, 2):
        raise rex.Fail(rex.USAGE, "dactyl: plugin options takes NAME, or NAME and a json object")
    name, entry = known(pos[0] if verb == "options" else one(), rex)
    if verb == "update":
        return update(rex, opts, name, entry)
    if verb == "remove":
        remove(rex, name)
        return rex.emit("removed %s" % name)
    if verb == "options":
        wish = wishes().get(name) or {}
        if len(pos) == 2:
            try:
                value = json.loads(pos[1])
            except (ValueError, RecursionError) as e:
                raise Stop("the options are not valid json: %s" % e)
            if not isinstance(value, dict):
                raise Stop("the options are a json object, such as {\"key\": \"ctrl+o\"}")
            with plugins.locked("plugin-manager"):
                save(name, wish=dict(wish, options=value or None))
                if wish.get("enabled") is True:
                    _, error = turn(name, True)
                    if error and error != NEEDS_LUA:
                        raise Stop("%s did not load with these options, so it is off: %s" % (name, error))
            return
        return rex.emit(json.dumps(wish.get("options") or {}, indent=2))
    if not os.path.isdir(store.folder(name)):
        raise Stop("the files of %s are gone. dactyl plugin add %s fetches them again"
                   % (name, shlex.quote(entry["source"]) if str(entry.get("source")).startswith("/") else name))
    if verb in ("enable", "disable"):
        with plugins.locked("plugin-manager"):
            new, error = turn(name, verb == "enable")
        if verb == "disable" and not opts.get("json"):
            return rex.emit("%s is off" % name)
        if not opts.get("json"):
            rex.emit("%s from %s, added at commit %s" % (name, entry.get("source"), (entry.get("commit") or "")[:12]))
        return outcome(rex, opts, name, current(name, entry)[1] if opts.get("json") else None, verb == "enable", new, error)
    if verb == "info":
        source, found = current(name, entry)
        wish = wishes().get(name) or {}
        found.update(enabled=wish.get("enabled") is True, error=entry.get("error"), options=wish.get("options") or {}, folder=store.folder(name))
        if opts.get("json"):
            return rex.emit_json(found)
        for line in lines(found):
            rex.emit(line)
        rex.emit("loads: " + str(found["loads"]))
        rex.emit("folder: " + found["folder"])
        rex.emit("state: " + ("off, it did not load: " + found["error"] if found["error"] else "on" if found["enabled"] else "off"))


def check(rex, opts, text):
    if text.startswith((".", "/", "~")):
        folder = os.path.realpath(os.path.expanduser(text))
        if not os.path.isdir(folder):
            raise Stop("%s is not a folder" % text)
        found = facts(folder, Source("this/" + os.path.basename(folder), None))
        found["name"] = os.path.basename(folder)
    else:
        source = parse(text)
        resolve(source)
        source.commit = opts.get("commit") or source.commit
        if source.sub:
            source.name += "/" + source.sub
        with staging() as folder:
            stage = os.path.join(folder, "new")
            fetch(source, stage)
            found = facts(stage, source)
            refuse_empty(found, stage)
    if opts.get("json"):
        rex.emit_json(found)
    else:
        for line in lines(found):
            rex.emit(line)
        rex.emit("loads: " + (found["loads"] or "nothing. no lua file where a plugin has one"))
    if found["missing"] or not found["loads"]:
        sys.exit(rex.FAILED)
