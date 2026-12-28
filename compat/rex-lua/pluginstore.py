"""the plugins `dactyl plugin` manages: where they are, which are on, and which of a repo's lua files is loaded.

  $XDG_DATA_HOME/dactyl/plugins/OWNER/REPO     a clone, REPO+sub+folder for a plugin in a subfolder
  $XDG_CONFIG_HOME/dactyl/plugins.json         {"OWNER/REPO": {"enabled": true, "options": {}, "main": "name"}}
  $XDG_CONFIG_HOME/dactyl/plugins.lock.json    where each came from, and its commit
"""
import json
import os
import re

PART = re.compile(r"\.?[A-Za-z0-9_][A-Za-z0-9._-]*")
ASIDE = ("test", "tests", "spec", "types", "examples", "example")
STUB = "init.lua"


def data_home():
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def root():
    return os.path.join(data_home(), "dactyl", "plugins")


def settings_file():
    return os.path.join(config_home(), "dactyl", "plugins.json")


def lock_file():
    return os.path.join(config_home(), "dactyl", "plugins.lock.json")


def valid(name):
    """a name is a path below the plugins folder, so each part has to be plain"""
    parts = name.split("/") if isinstance(name, str) else []
    return len(parts) >= 2 and all(PART.fullmatch(p) and len(p) <= 100 and p.lower() != ".git" for p in parts)


def folder(name):
    owner, repo, *sub = name.split("/")
    return os.path.join(root(), owner, "+".join([repo, *sub]))


def read(path):
    """the file's object, {} when there is none. ValueError says what is wrong with it"""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ValueError("%s cannot be read (%s)" % (path, e.strerror))
    except (ValueError, RecursionError) as e:
        raise ValueError("%s is not valid json: %s" % (path, e))
    if not isinstance(value, dict):
        raise ValueError("%s is not a json object" % path)
    return value


def locked():
    """name -> {source, ref, path, commit} of every installed plugin"""
    found = read(lock_file()).get("plugins")
    return {n: e for n, e in found.items() if valid(n) and isinstance(e, dict)} if isinstance(found, dict) else {}


def settings():
    return {n: e for n, e in read(settings_file()).items() if valid(n) and isinstance(e, dict)}


def plain(name):
    """a repo or module name without what people add around it: rex-notes.nvim and notes.rex are notes"""
    text = re.sub(r"[._-]?(lua|rex|nvim)$", "", name.lower())
    return re.sub(r"[._-]", "", re.sub(r"^(rex|lua)[._-]", "", text))


def modules(where):
    """name -> file of the lua modules directly in a folder"""
    out = {}
    try:
        entries = sorted(os.scandir(where), key=lambda e: e.name)
    except OSError:
        return out
    for entry in entries:
        inner = os.path.join(entry.path, "init.lua")
        if entry.name.endswith(".lua") and entry.is_file():
            out[entry.name[:-4]] = entry.path
        elif entry.is_dir() and not entry.name.startswith(".") and entry.name not in ASIDE and os.path.isfile(inner):
            out.setdefault(entry.name, inner)
    out.pop("init", None)
    return out


def layout(where, repo, main=None):
    """{roots, main, entry}: what is loaded from a plugin's folder, or None when nothing in it can be"""
    kept = [d for d in (os.path.join(where, "rex", "lua"), os.path.join(where, "lua")) if os.path.isdir(d)][:1]
    top = os.path.join(where, "init.lua")
    for base in [*kept, os.path.join(where, "rex"), where]:
        found = modules(base)
        roots = [*kept, *([] if base in kept else [base])]
        if main:
            path = [os.path.join(base, *main.split(".")) + end for end in (".lua", "/init.lua")]
            entry = next((p for p in path if os.path.isfile(p)), None)
            if entry:
                return {"roots": roots, "main": main, "entry": entry}
            continue
        wanted = [n for n in (repo, re.sub(r"\.(rex|nvim|lua)$", "", repo)) if n in found]
        wanted += [n for n in found if plain(n) == plain(repo)]
        if base == where and os.path.isfile(top) and not wanted:
            # some of these files require themselves by the repo's name
            return {"roots": [where, os.path.dirname(where)], "main": None, "entry": top}
        wanted += list(found) if len(found) == 1 else []
        if wanted:
            return {"roots": roots, "main": wanted[0], "entry": found[wanted[0]]}
    return None


def describe(name, lock, wish):
    """what rex.lua is told about one plugin, or None when its files are gone"""
    sub = lock.get("path") or ""
    place = folder(name)
    found = layout(os.path.join(place, *sub.split("/")) if sub else place, name.split("/")[-1], wish.get("main"))
    if not found:
        return None
    options = wish.get("options")
    return dict(found, name=name, dir=place, module_dir=os.path.join(place, sub) if sub else place,
                commit=lock.get("commit"), options=options if isinstance(options, dict) else {})


def enabled():
    """the plugins to load, in the order they were added"""
    try:
        lock, wishes = locked(), settings()
    except ValueError:
        return []
    found = [describe(n, lock[n], wishes.get(n) or {}) for n in lock if (wishes.get(n) or {}).get("enabled") is True]
    return [p for p in found if p]


def stub():
    """an empty configuration file for someone who has plugins and no init.lua of their own"""
    path = os.path.join(root(), STUB)
    return path if os.path.isfile(path) and enabled() else None
