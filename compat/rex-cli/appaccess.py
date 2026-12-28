"""dactyl apps: which apps may use the mcp server in services/bridge, and for what"""

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
SERVER = os.path.realpath(os.path.join(HERE, "..", "..", "services", "bridge", "dactyl-mcp.py"))
LEVELS = {"read": "read only", "type": "read and type", "full": "everything"}
TOKEN = "DACTYL_APP_TOKEN"
NO_TOKEN = "apps without a token"


class AccessError(Exception):
    pass


def store_path():
    return os.path.expanduser("~/.config/dactyl/apps.json")


def load():
    """the saved list, or AccessError when it cannot be trusted. a missing file is an empty list"""
    path = store_path()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {"apps": []}
    except OSError as e:
        raise AccessError(f"cannot read {path}: {e.strerror}")
    with os.fdopen(fd, encoding="utf-8") as f:
        st = os.fstat(f.fileno())
        if st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) & 0o022:
            raise AccessError(f"{path} can be changed by another user, so no app is let in")
        try:
            got = json.load(f)
        except ValueError:
            raise AccessError(f"{path} is damaged, so no app is let in")
    if not isinstance(got, dict) or not isinstance(got.get("apps"), list) or not all(map(sound, got["apps"])) \
            or got.get("without_token", "off") not in ("off", *LEVELS):
        raise AccessError(f"{path} is damaged, so no app is let in")
    return got


def sound(app):
    return (isinstance(app, dict) and app.get("allow") in LEVELS
            and all(isinstance(app.get(k), str) and app[k] for k in ("id", "name", "token_sha256"))
            and all(isinstance(app.get(k), list) for k in ("sessions", "folders")))


@contextlib.contextmanager
def editing():
    """the saved list, written back when the block ends"""
    folder = os.path.dirname(store_path())
    os.makedirs(folder, 0o700, exist_ok=True)
    lock = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        got = load()
        yield got
        fd, new = tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(got, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(new, store_path())
        except BaseException:
            os.unlink(new)
            raise
    finally:
        os.close(lock)


def private_dir(path):
    os.makedirs(path, 0o700, exist_ok=True)
    st = os.lstat(path)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid():
        raise AccessError(f"{path} is not a folder of yours")
    os.chmod(path, 0o700)
    return path


def token_file(ident, token):
    """the token in a new file only this user can read. returns its path"""
    path = os.path.join(private_dir(os.path.join(os.path.dirname(store_path()), "new-tokens")), ident)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"{TOKEN}={token}\n")
    return path


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def find(saved, token):
    want = digest(token)
    return next((a for a in saved["apps"] if hmac.compare_digest(a["token_sha256"], want)), None)


def used_before(log):
    """whether the server ran here before tokens existed: lines written since then name the app"""
    try:
        with open(log, encoding="utf-8") as f:
            rows = f.read().split("\n")
        return "app" not in json.loads(next(r for r in reversed(rows) if r.strip()))
    except (OSError, ValueError, StopIteration, TypeError):
        return False


def without_token(saved, used):
    """what an app that sends no token may do"""
    return saved.get("without_token") or ("full" if used else "off")


def settle(used):
    """keep that answer, so the audit log this server is about to write does not change it"""
    if "without_token" not in load():
        with editing() as saved:
            saved.setdefault("without_token", without_token(saved, used))


def inside(path, folders):
    path = os.path.realpath(path)
    return any(path == f or path.startswith(f.rstrip("/") + "/") for f in folders)


def reaches(app, rec, session):
    """whether an app may see this terminal. session: the raw id of the one it is in"""
    if not app["sessions"] and not app["folders"]:
        return True
    if "/" in rec["address"]:
        return False
    if session and any(s["id"] == session for s in app["sessions"]):
        return True
    # where it started and where it is now
    places = [rec.get("cwd"), (rec.get("foreground") or {}).get("cwd") or rec.get("cwd")]
    return bool(app["folders"]) and all(p and inside(p, app["folders"]) for p in places)


# ---- the command line

def places(app):
    return ", ".join([f"session {s['label']}" for s in app["sessions"]] + app["folders"]) or "everywhere"


def given(rex, ctx, opts):
    """the sessions and folders on the command line"""
    sessions = []
    for text in opts.get("session") or []:
        s = rex.need("session", text, ctx.world.sessions)
        sessions.append({"id": s["raw"], "label": s["label"]})
    folders = []
    for text in opts.get("folder") or []:
        path = os.path.realpath(os.path.expanduser(text))
        if not os.path.isdir(path):
            raise AccessError(f"{text} is not a folder")
        folders.append(path)
    return sessions, folders


def allowed(level):
    if level not in LEVELS:
        raise AccessError("--allow is read, type or full")
    return level


def check(app):
    if app["allow"] == "full" and (app["sessions"] or app["folders"]):
        raise AccessError("an app that may run anything cannot be kept to a session or folder. use --allow read or type")


def warn(rex, level):
    if level != "read":
        rex.emit("it can run commands as you: anything typed into a shell runs" if level == "type"
                 else "it can run commands and read and change files as you")


def command(rex, verb, ctx, opts, pos):
    try:
        run(rex, verb, ctx, opts, pos)
    except AccessError as e:
        raise rex.Fail(rex.FAILED, f"rex: {e}")
    except OSError as e:
        raise rex.Fail(rex.FAILED, f"rex: {e.filename}: {e.strerror}")


def run(rex, verb, ctx, opts, pos):
    if verb == "ls":
        saved = load()
        bare = without_token(saved, used_before(os.path.expanduser("~/.local/state/dactyl/bridge-audit.jsonl")))
        if opts.get("json"):
            return rex.emit_json({"without_token": bare, "apps": [
                {k: a.get(k) for k in ("id", "name", "allow", "sessions", "folders", "added_ms")} for a in saved["apps"]]})
        rows = [[a["name"], LEVELS[a["allow"]], places(a)] for a in saved["apps"]]
        return rex.table(["APP", "MAY", "WHERE"], rows + [[NO_TOKEN, LEVELS.get(bare, "nothing"), "everywhere" if bare != "off" else "-"]])

    bare = opts.get("without_token")
    if len(pos) != (0 if bare else 1):
        raise rex.Fail(rex.USAGE, f"rex: apps {verb} takes one NAME" + ("" if verb == "add" else ", or --without-token"))
    name = pos[0] if pos else NO_TOKEN
    if verb == "add":
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}", name) or name.lower() == NO_TOKEN:
            raise AccessError("a name is up to 40 letters, digits, spaces, dots, dashes and underscores")
        sessions, folders = given(rex, ctx, opts)
        token = "dactyl_" + secrets.token_urlsafe(32)
        app = {"id": secrets.token_hex(6), "name": name, "token_sha256": digest(token),
               "allow": allowed(opts.get("allow") or "read"), "sessions": sessions, "folders": folders,
               "added_ms": int(time.time() * 1000)}
        check(app)
        held = None
        with editing() as saved:
            if any(a["name"].lower() == name.lower() for a in saved["apps"]):
                raise AccessError(f"{name} is already in the list. change or revoke it")
            # a terminal keeps what it shows, and other programs can read that
            if sys.stdout.isatty():
                held = token_file(app["id"], token)
            saved["apps"].append(app)
        if opts.get("json"):
            shown = {"token_file": held} if held else {"token": token}
            return rex.emit_json({"name": name, "allow": app["allow"], **shown, "server": SERVER if os.path.isfile(SERVER) else None})
        rex.emit(f"added {name}: {LEVELS[app['allow']]}, {places(app)}")
        warn(rex, app["allow"])
        rex.emit()
        if held:
            rex.emit(f"its token is in {held}")
            rex.emit("read that file, put the line in the app's settings for this server, then delete the file")
        else:
            rex.emit(f"{TOKEN}={token}")
            rex.emit()
            rex.emit("put that in the app's settings for this server. it is not shown again")
        if os.path.isfile(SERVER):
            rex.emit(f"the server's command: python3 {SERVER}")
        return

    if bare:
        if verb == "change" and (opts.get("session") or opts.get("folder") or opts.get("anywhere")):
            raise AccessError("apps without a token cannot be kept to a session or folder. add the app instead")
        level = "off" if verb == "revoke" else allowed(opts.get("allow"))
        with editing() as saved:
            saved["without_token"] = level
        rex.emit(f"{NO_TOKEN}: {LEVELS.get(level, 'nothing')}")
        return warn(rex, level) if level != "off" else None

    sessions, folders = given(rex, ctx, opts) if verb == "change" else ([], [])
    with editing() as saved:
        app = next((a for a in saved["apps"] if a["name"].lower() == name.lower()), None)
        if not app:
            raise rex.Fail(rex.NOT_FOUND, f"rex: no app called {name}")
        if verb == "revoke":
            saved["apps"].remove(app)
        else:
            if not (opts.get("allow") or sessions or folders or opts.get("anywhere")):
                raise rex.Fail(rex.USAGE, "rex: apps change takes --allow, --session, --folder or --anywhere")
            if sessions or folders or opts.get("anywhere"):
                app["sessions"], app["folders"] = sessions, folders
            if opts.get("allow"):
                app["allow"] = allowed(opts["allow"])
            check(app)
    if verb == "revoke":
        return rex.emit(f"{app['name']} no longer has access")
    rex.emit(f"{app['name']}: {LEVELS[app['allow']]}, {places(app)}")
    warn(rex, app["allow"])
