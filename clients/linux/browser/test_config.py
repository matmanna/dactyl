#!/usr/bin/env python3
"""run: python3 -B clients/linux/browser/test_config.py
browser.json, which program it picks, and the cookie copy, on files made here. no browser is started"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import chrome  # noqa: E402
import config  # noqa: E402

bad = 0
scratch = tempfile.mkdtemp(prefix="dactyl-browser-config-")
os.environ.clear()
os.environ.update(HOME=scratch, XDG_CONFIG_HOME=scratch + "/config", PATH=scratch + "/bin")


def check(name, got, want):
    global bad
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {got!r}, wanted {want!r}"))
    bad += not ok


def asked(text):
    path = os.path.join(scratch, "config", "dactyl", "browser.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else json.dumps(text).encode())
    c = config.load()
    return c.browser, c.profile, c.sites, c.primary_profile, len(c.problems)


def tool(*args):
    """dactyl-browser config, as another program runs it"""
    program = os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-browser")
    return subprocess.run([sys.executable, "-B", program, "config", *args], capture_output=True, text=True, timeout=30)


def refused(*args):
    """exit status, lines on stderr, and whether the file stayed as it was"""
    path = os.path.join(scratch, "config", "dactyl", "browser.json")
    with open(path, "rb") as f:
        was = f.read()
    r = tool(*args)
    with open(path, "rb") as f:
        return r.returncode, len(r.stderr.splitlines()), f.read() == was


def cookies(folder, rows, mode="DELETE"):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "Cookies")
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA journal_mode={mode}")
    db.execute("CREATE TABLE IF NOT EXISTS cookies (host_key TEXT, name TEXT, encrypted_value BLOB, expires_utc INTEGER)")
    db.executemany("INSERT INTO cookies VALUES (?, ?, ?, ?)", rows)
    db.commit()
    return db


def hosts(path):
    db = sqlite3.connect(path)
    try:
        return [r[0] for r in db.execute("SELECT host_key FROM cookies ORDER BY host_key")]
    finally:
        db.close()


try:
    c = config.load()
    check("no file means the defaults", (c.browser, c.profile, c.sites, c.primary_profile, c.problems), ("auto", "own", [], None, []))
    check("a file is read", asked({"browser": "helium", "profile": "primary", "sites": ["GitHub.com", "*.x.org"], "primary_profile": "~/p"}),
          ("helium", "primary", ["github.com", "*.x.org"], scratch + "/p", 0))
    check("a path for the browser", asked({"browser": "/opt/b"})[0], "/opt/b")
    for name, text in (("text that is not json", b"{nope"), ("bytes that are not utf-8", b"\xff\xfe"), ("a list", [1])):
        check(f"{name}: the defaults and one line", asked(text), ("auto", "own", [], None, 1))
    check("a bad site is left out, the rest stays", asked({"profile": "primary", "sites": ["a.com", 3, "com", "https://b.com/"]}),
          ("auto", "primary", ["a.com"], None, 3))
    check("sites that is not a list is none", asked({"profile": "primary", "sites": "a.com"}), ("auto", "primary", [], None, 1))
    check("a bad profile is the pane's own", asked({"profile": True, "browser": "brave"}), ("brave", "own", [], None, 1))
    check("a bad browser copies from no other one", asked({"profile": "primary", "browser": "netscape"}), ("auto", "own", [], None, 1))
    check("a bad folder does too", asked({"primary_profile": 1, "profile": "primary"}), ("auto", "own", [], None, 1))
    check("an unknown key is named", asked({"site": ["a.com"]}), ("auto", "own", [], None, 1))

    os.makedirs(scratch + "/bin")
    for name in ("chromium", "helium", "mine"):
        with open(f"{scratch}/bin/{name}", "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(f"{scratch}/bin/{name}", 0o755)
    found = lambda *a: os.path.basename(chrome.find(*a) or "none")  # noqa: E731
    # this machine's own apps are left out
    apps, chrome.APP_FOLDERS = chrome.APP_FOLDERS, ()
    check("auto takes the first installed", found(), "chromium")
    check("a name takes that browser", found("helium"), "helium")
    check("a name that is not installed is none", found("brave"), "none")
    check("a path takes that program", found(scratch + "/bin/mine"), "mine")
    os.environ["DACTYL_BROWSER_CHROME"] = "mine"
    check("the environment wins over the file", found("helium"), "mine")
    del os.environ["DACTYL_BROWSER_CHROME"]
    check("a program's brand", [chrome.brand(b) for b in ("/usr/bin/helium-browser", "/usr/bin/brave", "/opt/mine")], ["helium", "brave", None])
    check("every brand has names and a folder", (set(chrome.NAMES), set(config.PRIMARY)), (set(config.BROWSERS),) * 2)
    check("on macos too", (set(chrome.APPS), set(config.MAC_PRIMARY)), (set(config.BROWSERS),) * 2)
    platform, chrome.APP_FOLDERS, sys.platform = sys.platform, (scratch + "/Applications",), "darwin"
    try:
        program = scratch + "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
        os.makedirs(os.path.dirname(program))
        shutil.copy(scratch + "/bin/mine", program)
        check("macos finds a browser inside its app", chrome.find("brave"), program)
        check("and still a command", found("helium"), "helium")
        check("one that is not installed is none there", found("edge"), "none")
        check("an app's brand", chrome.brand(program), "brave")
        check("where it keeps its profiles", config.primary_folder("brave"), os.path.expanduser("~/Library/Application Support/BraveSoftware/Brave-Browser"))
    finally:
        chrome.APP_FOLDERS, sys.platform = apps, platform

    folder = scratch + "/config/dactyl"
    path = folder + "/browser.json"
    shutil.rmtree(folder)
    said = json.loads(tool().stdout)
    check("the command prints the defaults", said["values"], {"browser": "auto", "profile": "own", "scope": "all", "sites": [], "primary_profile": None})
    chrome.APP_FOLDERS = apps
    here = [b for b in config.BROWSERS if chrome.installed(b)]
    check("and what is installed", (said["installed"], said["schema"]["properties"]["browser"]["enum"], said["schema"]["properties"]["browser"]["enumNames"]),
          (here, ["auto", *here], ["Automatic", *map(str.capitalize, here)]))
    check("reading makes no file", os.path.exists(folder), False)
    check("set makes the folder and the file", (tool("set", "browser", "helium").returncode, os.stat(path).st_mode & 0o777, os.listdir(folder)), (0, 0o600, ["browser.json"]))
    asked({"later": {"a": 1}, "browser": "/opt/b", "primary_profile": "~/p"})
    check("a browser that is not in the list is still a choice", json.loads(tool().stdout)["schema"]["properties"]["browser"]["enumNames"][-1], "b")
    check("sites split at commas and spaces", tool("set", "sites", "GitHub.com, *.x.org b.com").returncode, 0)
    with open(path) as f:
        check("the other keys stay", json.load(f), {"later": {"a": 1}, "browser": "/opt/b", "primary_profile": "~/p", "sites": ["github.com", "*.x.org", "b.com"]})
    check("sites as a list", (tool("set", "sites", '["a.com"]').returncode, config.load().sites), (0, ["a.com"]))
    for args in (("browser", "netscape"), ("profile", "mine"), ("sites", "a.com https://b.com/"), ("sites", "[1"), ("primary_profile", "p"), ("site", "a.com")):
        check(f"{args} is refused", refused("set", *args), (1, 1, True))
    check("set without a value is refused", refused("set", "browser"), (2, 1, True))
    check("no sites", (tool("set", "sites", "").returncode, config.load().sites), (0, []))
    os.rename(path, scratch + "/kept.json")
    os.symlink(scratch + "/kept.json", path)
    check("a link to the file stays a link", (tool("set", "profile", "primary").returncode, os.path.islink(path), config.load().profile), (0, True, "primary"))
    os.unlink(path)
    with open(path, "w") as f:
        f.write("{nope")
    check("a file that is not json is not written over", refused("set", "profile", "own"), (1, 1, True))
    os.unlink(path)

    for host, sites, want in [
        ("example.com", ["example.com"], True), (".example.com", ["example.com"], True), ("a.example.com", ["example.com"], True),
        ("badexample.com", ["example.com"], False), ("example.com.evil.org", ["example.com"], False),
        (".example.com", ["a.example.com"], False), ("example.com", ["*.example.com"], False),
        ("a.b.example.com", ["*.example.com"], True), ("anything.net", ["*"], True), ("example.com", [], False),
    ]:
        check(f"{host} with {sites}", config.allowed(host, sites), want)

    later = int((time.time() + config.EPOCH + 9999) * 1e6)
    rows = [(".github.com", "a", b"1", later), ("github.com", "session", b"2", 0), ("gist.github.com", "b", b"3", later),
            ("bank.example", "c", b"SECRETBANK", later), ("github.com", "old", b"4", 5)]
    main, pane, run = scratch + "/main", scratch + "/pane", scratch + "/run"
    os.makedirs(run)
    cookies(main + "/Default", rows).close()
    c = config.Config()
    c.sites, c.primary_profile = ["github.com"], main
    before = os.stat(main + "/Default/Cookies")
    check("the listed site's cookies are brought in", config.bring(c, None, pane, run), (2, None))
    copy = pane + "/Default/Cookies"
    check("and no other", hosts(copy), [".github.com", "gist.github.com"])
    with open(copy, "rb") as f:
        check("nor its bytes", b"SECRETBANK" in f.read(), False)
    check("private modes", [os.stat(p).st_mode & 0o777 for p in (pane, pane + "/Default", copy)], [0o700, 0o700, 0o600])
    check("the main file is as it was", (os.stat(main + "/Default/Cookies").st_mtime_ns, len(hosts(main + "/Default/Cookies"))), (before.st_mtime_ns, 5))
    check("nothing unfiltered is left", os.listdir(run), [])

    writing = cookies(main + "/Default", [])
    writing.execute("BEGIN EXCLUSIVE")
    check("a database its browser has locked is copied", config.bring(c, None, pane, run), (2, None))
    writing.close()
    wal = cookies(scratch + "/wal", rows, "WAL")
    c.primary_profile = scratch + "/wal"
    check("rows still in a write-ahead log are copied", config.bring(c, None, pane, run), (2, None))
    wal.close()

    c.sites = []
    count, said = config.bring(c, None, pane, run)
    wide = config.parse({"profile": "primary", "scope": "all", "sites": ["a.test"]})
    check("scope all copies every site and keeps the list for later", (wide.wanted, wide.sites, wide.problems), (["*"], ["a.test"], []))
    check("a scope that is neither is named", config.parse({"scope": "some"}).wrong, ["scope takes all or listed"])
    check("no scope and no list is every site", config.parse({"profile": "primary"}).wanted, ["*"])
    check("no scope and a list is the list", config.parse({"profile": "primary", "sites": ["a.test"]}).wanted, ["a.test"])
    check("no sites copies nothing, says so, and drops the last copy", (count, "sites is empty" in said, os.path.exists(copy)), (0, True, False))
    c.sites = ["*"]
    with open(scratch + "/wal/Cookies", "wb") as f:
        f.write(b"not a database" * 100)
    count, said = config.bring(c, None, pane, run)
    check("a file that is no database is a line, not a crash", (count, "were not copied" in said, os.path.exists(copy), os.listdir(run)), (0, True, False, []))
    c.primary_profile = scratch + "/nowhere"
    check("nor is a folder that is not there", config.bring(c, None, pane, run)[0], 0)
    c.primary_profile = None
    check("a program with no known folder asks for one", "primary_profile" in config.bring(c, None, pane, run)[1], True)
    cookies(config.primary_folder("helium") + "/Default", rows).close()
    check("helium's own folder", config.bring(c, "helium", pane, run), (3, None))
finally:
    shutil.rmtree(scratch, ignore_errors=True)

print("passed" if not bad else f"{bad} failed")
sys.exit(1 if bad else 0)
