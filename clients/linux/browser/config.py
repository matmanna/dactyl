"""what browser.json asks for, and the copy of the main browser's cookies that it can ask for"""
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time

BROWSERS = ("chrome", "chromium", "brave", "edge", "helium")
PRIMARY = {"chrome": "google-chrome", "chromium": "chromium", "brave": "BraveSoftware/Brave-Browser",
           "edge": "microsoft-edge", "helium": "net.imput.helium"}
SITE = re.compile(r"(\*\.)?([a-z0-9_-]+\.)+[a-z0-9_-]+|localhost|\*")
PARTS = ("", "-journal", "-wal")
# chromium counts microseconds from 1601
EPOCH = 11644473600


class Config:
    def __init__(self):
        self.browser = "auto"
        self.profile = "own"
        self.sites = []
        self.primary_profile = None
        self.problems = []


def home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def site(pattern):
    """the pattern in the form cookies use, or None when it is not one"""
    if not isinstance(pattern, str):
        return None
    try:
        name = pattern.strip().lower().encode("idna" if not pattern.isascii() else "ascii").decode()
    except UnicodeError:
        return None
    return name if SITE.fullmatch(name) else None


def load(path=None):
    path = path or os.path.join(home(), "dactyl", "browser.json")
    found = Config()
    unsure = False

    def bad(text):
        found.problems.append(f"browser.json: {text}")

    try:
        with open(path, encoding="utf-8") as f:
            asked = json.load(f)
    except FileNotFoundError:
        return found
    except OSError as e:
        bad(f"cannot be read ({e.strerror}), using the defaults")
        return found
    except (ValueError, RecursionError):
        bad("is not valid json, using the defaults")
        return found
    if not isinstance(asked, dict):
        bad("is not a json object, using the defaults")
        return found
    for key, value in asked.items():
        if key == "browser":
            if isinstance(value, str) and (value in ("auto", *BROWSERS) or os.path.isabs(value)):
                found.browser = value
            else:
                unsure = True
                bad(f"browser takes auto, {', '.join(BROWSERS)} or an absolute path, using auto and the pane's own profile")
        elif key == "profile":
            if value in ("own", "primary"):
                found.profile = value
            else:
                bad("profile takes own or primary, using own")
        elif key == "primary_profile":
            folder = os.path.expanduser(value) if isinstance(value, str) else ""
            if os.path.isabs(folder):
                found.primary_profile = folder
            else:
                unsure = True
                bad("primary_profile takes the path of a folder, using the pane's own profile")
        elif key == "sites":
            if not isinstance(value, list):
                bad("sites takes a list of host names, using none")
                continue
            for entry in value:
                name = site(entry)
                if name:
                    found.sites.append(name)
                else:
                    bad(f"sites: {json.dumps(entry)[:60]} is not a host name, left out")
        else:
            bad(f"{json.dumps(key)[:60]} is not a setting")
    # the defaults could copy from another browser than the one that was meant
    if unsure:
        found.profile = "own"
    return found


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
    if not found.sites:
        return 0, "browser.json: profile is primary but sites is empty, so nothing was copied"
    folder = found.primary_profile or (os.path.join(home(), PRIMARY[brand]) if brand else None)
    if not folder:
        return 0, "browser.json: set primary_profile, this browser's own folder is not known"
    source = cookie_file(folder)
    if not source:
        return 0, f"no cookies to copy in {folder}"
    work = tempfile.mkdtemp(prefix="cookies-", dir=scratch)
    try:
        copy = snapshot(source, work)
        count = keep_only(copy, found.sites)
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
