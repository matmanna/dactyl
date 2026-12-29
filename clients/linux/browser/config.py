"""what browser.json asks for, and the copy of the main browser's cookies that it can ask for"""
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time

import chrome

BROWSERS = ("chrome", "chromium", "brave", "edge", "helium")
PRIMARY = {"chrome": "google-chrome", "chromium": "chromium", "brave": "BraveSoftware/Brave-Browser",
           "edge": "microsoft-edge", "helium": "net.imput.helium"}
MAC_PRIMARY = {"chrome": "Google/Chrome", "chromium": "Chromium", "brave": "BraveSoftware/Brave-Browser",
               "edge": "Microsoft Edge", "helium": "net.imput.helium"}
TITLES = {"auto": "Automatic", "chrome": "Chrome", "chromium": "Chromium", "brave": "Brave", "edge": "Edge", "helium": "Helium"}
SITE = re.compile(r"(\*\.)?([a-z0-9_-]+\.)+[a-z0-9_-]+|localhost|\*")
PARTS = ("", "-journal", "-wal")
# chromium counts microseconds from 1601
EPOCH = 11644473600


class Config:
    def __init__(self):
        self.browser = "auto"
        self.profile = "own"
        self.scope = "listed"
        self.sites = []
        self.primary_profile = None
        self.problems = []
        # the same without what is used instead
        self.wrong = []

    @property
    def wanted(self):
        """the sites whose cookies primary copies"""
        return ["*"] if self.scope == "all" else self.sites


def home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def primary_folder(brand):
    """where the main browser of this brand keeps its profiles"""
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~/Library/Application Support"), MAC_PRIMARY[brand])
    return os.path.join(home(), PRIMARY[brand])


def site(pattern):
    """the pattern in the form cookies use, or None when it is not one"""
    if not isinstance(pattern, str):
        return None
    try:
        name = pattern.strip().lower().encode("idna" if not pattern.isascii() else "ascii").decode()
    except UnicodeError:
        return None
    return name if SITE.fullmatch(name) else None


def file():
    return os.path.join(home(), "dactyl", "browser.json")


def read(path):
    """the file's object, {} when there is no file. ValueError says why it has none"""
    try:
        with open(path, encoding="utf-8") as f:
            asked = json.load(f)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ValueError(f"cannot be read ({e.strerror})")
    except (ValueError, RecursionError):
        raise ValueError("is not valid json")
    if not isinstance(asked, dict):
        raise ValueError("is not a json object")
    return asked


def load(path=None):
    try:
        return parse(read(path or file()))
    except ValueError as e:
        found = Config()
        found.problems.append(f"browser.json: {e}, using the defaults")
        return found


def parse(asked):
    found = Config()
    unsure = False
    scoped = False

    def bad(text, instead=""):
        found.wrong.append(text)
        found.problems.append(f"browser.json: {text}{instead}")

    for key, value in asked.items():
        if key == "browser":
            if isinstance(value, str) and (value in ("auto", *BROWSERS) or os.path.isabs(value)):
                found.browser = value
            else:
                unsure = True
                bad(f"browser takes auto, {', '.join(BROWSERS)} or an absolute path", ", using auto and the pane's own profile")
        elif key == "profile":
            if value in ("own", "primary"):
                found.profile = value
            else:
                bad("profile takes own or primary", ", using own")
        elif key == "scope":
            if value in ("all", "listed"):
                found.scope = value
                scoped = True
            else:
                bad("scope takes all or listed")
        elif key == "primary_profile":
            folder = os.path.expanduser(value) if isinstance(value, str) else ""
            if os.path.isabs(folder):
                found.primary_profile = folder
            else:
                unsure = True
                bad("primary_profile takes the path of a folder", ", using the pane's own profile")
        elif key == "sites":
            if not isinstance(value, list):
                bad("sites takes a list of host names", ", using none")
                continue
            for entry in value:
                name = site(entry)
                if name:
                    found.sites.append(name)
                else:
                    bad(f"sites: {json.dumps(entry)[:60]} is not a host name", ", left out")
        else:
            bad(f"{json.dumps(key)[:60]} is not a setting")
    # a file written before scope listed its sites, and one with no list could only mean every site
    if not scoped:
        found.scope = "listed" if found.sites else "all"
    # the defaults could copy from another browser than the one that was meant
    if unsure:
        found.profile = "own"
    return found


def settings():
    """what a form for these settings needs: the schema with this machine's browsers, and the values in use"""
    now = load()
    installed = [b for b in BROWSERS if chrome.installed(b)]
    choices = ["auto", *installed]
    if now.browser not in choices:
        choices.append(now.browser)
    return {
        "schema": schema(choices),
        "values": {"browser": now.browser, "profile": now.profile, "scope": now.scope, "sites": now.sites, "primary_profile": now.primary_profile},
        "installed": installed,
        "problems": now.problems,
    }


def schema(browsers=("auto", *BROWSERS)):
    return {"type": "object", "properties": {
        "browser": {"type": "string", "title": "Browser", "description": "For new browser panes", "enum": list(browsers),
                    "enumNames": [TITLES.get(b) or os.path.basename(b) for b in browsers]},
        "profile": {"type": "string", "title": "Logins", "description": "From my browser copies its cookies each time a pane opens",
                    "enum": ["own", "primary"], "enumNames": ["Its own", "From my browser"]},
        "scope": {"type": "string", "title": "Sites", "enum": ["all", "listed"], "enumNames": ["All", "Only listed"],
                  "show_when": {"profile": "primary"}},
        "sites": {"type": "array", "items": {"type": "string"}, "title": "Listed sites", "description": "github.com also covers its subdomains",
                  "show_when": {"profile": "primary", "scope": "listed"}},
    }}


def put(key, text):
    """writes one key and keeps the others. ValueError says why nothing was written"""
    value = text
    if key == "sites":
        value = [s for s in re.split(r"[,\s]+", text) if s]
        if text.lstrip().startswith("["):
            try:
                value = json.loads(text)
            except (ValueError, RecursionError):
                raise ValueError("sites is not a valid json list")
    checked = parse({key: value})
    if checked.wrong:
        raise ValueError(checked.wrong[0])
    if key == "sites":
        value = checked.sites
    # a link to a file kept elsewhere stays a link
    path = os.path.realpath(file())
    try:
        asked = read(path)
    except ValueError as e:
        raise ValueError(f"{path} {e}")
    asked[key] = value
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, new = tempfile.mkstemp(prefix=".browser-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(asked, indent=2) + "\n")
        os.replace(new, path)
    except BaseException:
        os.unlink(new)
        raise


def allowed(host, sites):
    """example.com covers itself and every host under it, *.example.com only the hosts under it, * everything"""
    host = host.lstrip(".").lower()
    for name in sites:
        if name == "*" or host == name or host.endswith("." + name.removeprefix("*.")):
            return True
    return False


def cookie_file(folder):
    for inside in ("Cookies", "Network/Cookies", "Default/Cookies", "Default/Network/Cookies"):
        path = os.path.join(folder, inside)
        if os.path.isfile(path):
            return path
    return None


def snapshot(source, folder):
    """a copy of a database another program may be writing, taken without locking or opening it as a database"""
    def marks():
        out = []
        for part in PARTS:
            try:
                info = os.stat(source + part)
                out.append((info.st_ino, info.st_size, info.st_mtime_ns))
            except FileNotFoundError:
                out.append(None)
        return out

    target = os.path.join(folder, "Cookies")
    for _ in range(20):
        before = marks()
        try:
            for part, there in zip(PARTS, before):
                if os.path.exists(target + part):
                    os.unlink(target + part)
                if there:
                    with open(source + part, "rb") as a, open(os.open(target + part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as b:
                        shutil.copyfileobj(a, b)
        except FileNotFoundError:
            continue
        if marks() == before:
            return target
        time.sleep(0.05)
    raise OSError("the cookie file kept changing")


def keep_only(path, sites):
    """drops the rows of every other site, and those that ended, from a cookie database. the number left"""
    db = sqlite3.connect(path)
    try:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise sqlite3.DatabaseError("the copy is damaged")
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA temp_store=MEMORY")
        db.create_function("allowed", 1, lambda host: allowed(str(host), sites))
        # a cookie that ends with its browser's session has 0 here, and chromium drops it at start
        db.execute("DELETE FROM cookies WHERE NOT allowed(host_key) OR expires_utc <= ?", (int((time.time() + EPOCH) * 1e6),))
        db.commit()
        # the bytes of a deleted row stay in the file until this
        db.execute("VACUUM")
        return db.execute("SELECT count(*) FROM cookies").fetchone()[0]
    finally:
        db.close()


def bring(found, brand, profile, scratch):
    """puts the listed sites' cookies of the main browser in profile, in place of the last copy.
    returns how many, and what went wrong or None. scratch is a private folder, for the copy before it is filtered"""
    default = os.path.join(profile, "Default")
    for inside in ("Cookies", "Network/Cookies"):
        for part in PARTS:
            try:
                os.unlink(os.path.join(default, inside + part))
            except FileNotFoundError:
                pass
    if not found.wanted:
        return 0, "browser.json: scope is listed but sites is empty, so nothing was copied"
    folder = found.primary_profile or (primary_folder(brand) if brand else None)
    if not folder:
        return 0, "browser.json: set primary_profile, this browser's own folder is not known"
    source = cookie_file(folder)
    if not source:
        return 0, f"no cookies to copy in {folder}"
    work = tempfile.mkdtemp(prefix="cookies-", dir=scratch)
    try:
        copy = snapshot(source, work)
        count = keep_only(copy, found.wanted)
        target = os.path.join(default, "Network" if os.path.basename(os.path.dirname(source)) == "Network" else "")
        for path in (profile, default, target):
            os.makedirs(path, mode=0o700, exist_ok=True)
            os.chmod(path, 0o700)
        shutil.move(copy, os.path.join(target, "Cookies"))
        return count, None
    except (OSError, sqlite3.Error) as e:
        return 0, f"the main browser's cookies were not copied: {e}"
    finally:
        shutil.rmtree(work, ignore_errors=True)
