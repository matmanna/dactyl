"""where a web link opens: links.json, the panes that show pages, and what they are asked over their sockets"""
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys

STARTER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "pagestart.py")
BUILT_IN = "dev.dactyl.browser"
OUTSIDE = "outside"
KEYS = ("click", "new", "pane", "outside", "open")
# the links a click may open in a pane. only-listed is what "open": "outside" beside a list of sites has always meant
CLICKS = ("none", "localhost", "listed", "all", "only-listed")
SWITCH = {"on": True, "yes": True, "true": True, "off": False, "no": False, "false": False}
SITE = re.compile(r"(\*\.)?([a-z0-9_-]+\.)+[a-z0-9_-]+|localhost|\*")
WEB = re.compile(r"https?://", re.I)
LABEL = "dactyl.page"


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "dactyl", "links.json")


def read(name):
    """the file's object, {} when there is no file. ValueError says why it has none"""
    try:
        with open(name, encoding="utf-8") as f:
            found = json.load(f)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ValueError(f"cannot be read ({e.strerror})")
    except (ValueError, RecursionError):
        raise ValueError("is not valid json")
    if not isinstance(found, dict):
        raise ValueError("is not a json object")
    return found


def site(pattern):
    """the host pattern in the form a url has it, or None when it is not one"""
    if not isinstance(pattern, str):
        return None
    try:
        name = pattern.strip().lower().encode("ascii" if pattern.isascii() else "idna").decode()
    except UnicodeError:
        return None
    return name if SITE.fullmatch(name) else None


def is_command(value):
    return "{url}" in value or any(c.isspace() for c in value)


def words(value):
    """a command's words, or None when it is not a command line"""
    try:
        return shlex.split(value) or None
    except ValueError:
        return None


def settings(app_home):
    """what links.json asks for, with what is wrong in it"""
    try:
        return meaning(read(path()), app_home)
    except ValueError as e:
        now = meaning({}, app_home)
        now["problems"].append(f"links.json {e}, so it is not used")
        return now


def meaning(asked, app_home):
    now = {"click": None, "new": True, "pane": [], "outside": [], "open": None, "problems": []}
    for key, value in asked.items():
        if key == "open":
            if isinstance(value, str) and value.strip() and (not is_command(value) or words(value)):
                now["open"] = value.strip()
                if is_command(now["open"]) and "{url}" not in value:
                    now["open"] += " {url}"
            else:
                now["problems"].append("links.json: open takes outside, a block type or a command with {url}")
        elif key == "click":
            if value in CLICKS:
                now["click"] = value
            else:
                now["problems"].append(f"links.json: click is one of {', '.join(CLICKS)}")
        elif key == "new":
            if isinstance(value, bool):
                now["new"] = value
            else:
                now["problems"].append("links.json: new is true or false")
        elif key in KEYS:
            for entry in value if isinstance(value, list) else [value]:
                name = site(entry)
                if name:
                    now[key].append(name)
                else:
                    now["problems"].append(f"links.json: {key}: {json.dumps(entry)[:60]} is not a host name")
        else:
            now["problems"].append(f"links.json: {json.dumps(key)[:60]} is not a setting")
    if "open" not in asked and "click" not in asked:
        # the switch this setting used to be
        try:
            if read(os.path.join(app_home, "shared.json")).get("dactyl.links.pane") is False:
                now["open"] = OUTSIDE
        except ValueError:
            pass
    if not now["click"]:
        # before click was a setting, open and the lists decided what a click does
        if now["open"] == OUTSIDE:
            now["click"] = "only-listed" if now["pane"] else "none"
        elif now["open"] or now["outside"]:
            now["click"] = "all"
        else:
            now["click"] = "listed" if now["pane"] else "localhost"
    now["open"] = now["open"] or BUILT_IN
    return now


def one_of(names):
    return f"{', '.join(names[:-1])} or {names[-1]}"


def put(key, text, choices, app_home):
    """writes one key and keeps what the others mean. ValueError says why nothing was written"""
    text = text.strip()
    if key == "open":
        value = text
        if value not in [c["value"] for c in choices]:
            found = words(value)
            if not found or not program(found[0]):
                raise ValueError(f"{found[0] if found else value or 'nothing'} is not a block type that opens pages, or a program on this computer")
            if "{url}" not in value:
                value += " {url}"
    elif key == "click":
        value = text
        if value not in CLICKS:
            raise ValueError(f"click is {one_of(CLICKS)}, not {value[:60] or 'nothing'}")
    elif key == "new":
        value = SWITCH.get(text.lower())
        if value is None:
            raise ValueError(f"new is on or off, not {text[:60] or 'nothing'}")
    else:
        value = []
        for entry in filter(None, re.split(r"[,\s]+", text)):
            name = site(entry)
            if not name:
                raise ValueError(f"{entry[:60]} is not a host name, such as example.com")
            value.append(name)
    # a link to a file kept elsewhere stays a link
    target = os.path.realpath(path())
    try:
        asked = read(target)
    except ValueError as e:
        raise ValueError(f"{target} {e}")
    was = meaning(asked, app_home)
    click = was["click"]
    asked[key] = value
    if key == "click":
        click = value
        if was["open"] == OUTSIDE:
            asked["open"] = OUTSIDE if value in ("none", "only-listed") else BUILT_IN
    elif key == "open" and value == OUTSIDE:
        click = "only-listed" if was["pane"] and click not in ("none", "localhost") else "none"
    elif key == "pane":
        # a list that is written down is there to be used
        click = {"localhost": "listed", "none": "only-listed"}.get(click, click) if value else "none" if click == "only-listed" else click
    if key == "click" or "click" in asked or meaning(asked, app_home)["click"] != click:
        asked["click"] = click
    import tempfile
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    fd, new = tempfile.mkstemp(prefix=".links-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(asked, indent=2) + "\n")
        os.replace(new, target)
    except BaseException:
        os.unlink(new)
        raise


def host_of(url):
    """the url's host, in the form site() gives a rule"""
    from urllib.parse import urlsplit
    try:
        # a browser reads a backslash as a slash, so what follows one is no host
        host = (urlsplit(url.replace("\\", "/")).hostname or "").rstrip(".").lower()
    except ValueError:
        return ""
    try:
        return host if host.isascii() else host.encode("idna").decode()
    except UnicodeError:
        return host


def closest(host, sites):
    """how exactly the best pattern names the host, -1 when none does"""
    best = -1
    for name in sites:
        under = name.removeprefix("*.")
        if name == "*":
            best = max(best, 0)
        elif host == name or host.endswith("." + under):
            best = max(best, len(under))
    return best


def goes(url, now):
    """outside, pane, or None when no rule names the url's host. the closer rule wins, and outside a tie"""
    host = host_of(url)
    out, into = closest(host, now["outside"]), closest(host, now["pane"])
    if max(out, into) < 0:
        return None
    return OUTSIDE if out >= into else "pane"


def is_local(host):
    """whether the host is this computer by name or by a loopback address"""
    if host in ("localhost", "0.0.0.0") or host.endswith(".localhost"):
        return True
    import ipaddress
    try:
        at = ipaddress.ip_address(host)
    except ValueError:
        return False
    return at.is_loopback if at.version == 4 else at in (ipaddress.IPv6Address("::1"), ipaddress.IPv6Address("::"))


def asked_for(url, now):
    """where a page opens that a person or an agent asked for by command"""
    return goes(url, now) or now["open"]


def clicked(url, now):
    """where a link opens that was clicked, or that a script or a program opened: outside, or pane"""
    if now["click"] == "none":
        return OUTSIDE
    host = host_of(url)
    into = closest(host, now["pane"]) if now["click"] != "localhost" else -1
    if now["click"] == "all" or now["click"] != "only-listed" and is_local(host):
        into = max(into, 0)
    return "pane" if into > closest(host, now["outside"]) else OUTSIDE


def program(name):
    """the program's path. the window's PATH can lack the folder people install their own programs in"""
    return shutil.which(name) or shutil.which(name, path=os.path.expanduser("~/.local/bin"))


def command_argv(value, url):
    """the argv of a command from the setting, or None when its program is not here. without a url, the words that held it go"""
    found = words(value)
    first = found and program(found[0])
    if not first:
        return None
    return [first] + [w.replace("{url}", url) if url else w for w in found[1:] if url or "{url}" not in w]


def open_outside(url):
    """hands the url to the system's opener. False when there is none, or it failed"""
    opener = os.environ.get("REX_OPENER") or shutil.which("open" if sys.platform == "darwin" else "xdg-open")
    if not opener:
        return False
    env = dict(os.environ)
    named = words(env.get("BROWSER", "")) or [""]
    # xdg-open runs $BROWSER, which would ask here again
    if os.path.basename(named[0]) in ("rex-open", "dactyl", "rex"):
        del env["BROWSER"]
    try:
        return subprocess.run([opener, url], env=env).returncode == 0
    except OSError:
        return False


# ---- the panes that show pages

def sockets():
    """{process id: path} for each page program that listens"""
    # where dactyl-browser puts them
    state = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "dactyl", "browser")
    folder = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or state, "dactyl-browser")
    try:
        info = os.lstat(folder)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            return {}
        return {int(n[:-5]): os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".sock") and n[:-5].isdigit()}
    except OSError:
        return {}


def parent(pid):
    try:
        if sys.platform == "darwin":
            import macproc
            return macproc.process(pid).ppid
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            return int(f.read().rpartition(")")[2].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def socket_of(rec, socks):
    """the socket of the page program that is in front in this terminal"""
    front = (rec.get("foreground") or {}).get("pid") or rec.get("pid")
    # a process id of another machine means nothing here
    if not front or "/" in str(rec.get("address")) or rec.get("remote"):
        return None
    for pid, name in socks.items():
        at = pid
        while at > 1 and at != front:
            at = parent(at)
        if at == front:
            return name
    return None


def page_behind(rec, socks):
    """the socket of the page that this terminal shows the devtools of"""
    argv = rec.get("argv") or []
    if len(argv) == 3 and os.path.basename(argv[0]) == "dactyl-browser" and argv[1] == "devtools" and re.fullmatch("[0-9]{1,10}", argv[2]) and "/" not in str(rec.get("address")):
        return socks.get(int(argv[2]))
    return None


# bytes of an answer. the browser's pagelog.py keeps its own below that
MOST = 4 << 20


def ask(name, request, wait=3):
    """the program's reply, None when it gave none. it has that many seconds, or as long as it takes with None"""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        try:
            s.connect(name)
            s.sendall(json.dumps(request).encode() + b"\n")
            s.settimeout(wait)
            with s.makefile("rb") as f:
                reply = json.loads(f.readline(MOST) or b"null")
        except (OSError, ValueError):
            return None
    return reply if isinstance(reply, dict) else None


# what a script's first line names. any other program's first argument is a file it has open
INTERPRETER = re.compile(r"([Pp]ython|pypy|ruby|perl|php|lua|luajit|node|nodejs|bun|deno|tsx|Rscript|julia|tclsh|wish|guile|racket|raku|elixir|escript|swift|osascript|pwsh|env|(ba|da|z|fi|k|c|tc)?sh)[\d.]*")


def names(argv):
    """what a command line may be called: its program, and the script when that is an interpreter"""
    first = os.path.basename(argv[0]) if argv else ""
    return [first] + ([os.path.basename(argv[1])] if len(argv) > 1 and INTERPRETER.fullmatch(first) else [])


def runs(rec, value, flavor):
    """whether the terminal runs the program the setting names"""
    front = rec.get("foreground") or {}
    if not is_command(value):
        # on macos the program in front has the interpreter's name
        own = [front.get("name"), *names(front.get("argv") or [])]
        return flavor == value or value == BUILT_IN and "dactyl-browser" in own
    name = os.path.basename((words(value) or [""])[0])
    began = rec.get("argv") or []
    if STARTER in began:
        began = began[began.index(STARTER) + 1:]
    return name in [*names(began), *names(front.get("argv") or []), os.path.basename(front.get("name") or "")]


def project(folder):
    """the worktree the folder is in, else the folder. None for the home folder, which is no project"""
    if not folder:
        return None
    home = os.path.expanduser("~")
    at = folder
    while at != os.path.dirname(at):
        if os.path.exists(os.path.join(at, ".git")):
            return at
        at = os.path.dirname(at)
    return None if folder in (home, "/") else folder
