"""block plugins and reloading for dactyl.

a plugin is a program in any language, declared with rex.plugin in init.lua. each of its blocks is one run of
the program in the block's terminal, under `plugins.py run`, which restarts it. that contract is dactyl's own.
a command plugin written for rex speaks another one over two pipes, see rexplugin.py.

usage (called by rex, dactyl-lua and dactyl-block):
  plugins.py run FLAVOR --config FILE --id ID [--options JSON]
  plugins.py report FILE     what a configuration file declares, as json
"""
import base64
import contextlib
import fcntl
import hashlib
import json
import os
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import tty
import uuid

import hostos

HERE = os.path.dirname(os.path.realpath(__file__))
ME = os.path.join(HERE, "plugins.py")
POLL, DEBOUNCE, GRACE = 0.25, 0.3, 2.0
BACKOFF, STABLE = (1.0, 2.0, 4.0, 8.0, 16.0), 60.0
# the reasons rex 1.1.0-preview.4 gives
REASONS = {"crashed": "plugin_crashed", "gave_up": "plugin_failed", "disabled": "plugin_disabled"}
MESSAGES = {"plugin_crashed": "the program stopped and will be started again",
            "plugin_failed": "it kept failing, so it is not started again",
            "plugin_disabled": "the configuration file turns it off"}
# leave the alternate screen and the modes a killed program leaves on
RESET = "\x1b[?1047l\x1b[?25h\x1b[0m\x1b[?7h\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?2004l"


class Error(Exception):
    pass



def lua():
    """the host, imported late: it imports this file too"""
    import luahost
    return luahost


# ---- what the file declares

EMPTY = {"plugins": [], "broken": [], "block_types": [], "files": [], "settings": [], "issues": [], "bindings": [],
         "unbinds": [], "actions": [], "managed": []}


def report(config):
    """load a configuration file in a process of its own and return what it declares"""
    if not config or not os.path.isfile(config):
        return dict(EMPTY)
    try:
        r = subprocess.run([sys.executable, "-B", ME, "report", config], capture_output=True, text=True, timeout=20)
        found = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        why = r.stderr.strip().splitlines()[-1:] if isinstance(e, ValueError) else [str(e)]
        return dict(EMPTY, issues=[{"level": "error", "at": os.path.basename(config), "text": " ".join(why) or "did not load"}])
    out = dict(EMPTY)
    # an empty lua table arrives as {}
    out.update({k: v for k, v in found.items() if isinstance(v, list)})
    import rexplugin
    rexplugin.read_contracts(out, config)
    remember_types(config, out)
    return out


def remember_types(config, found):
    """keep which plugin declares each lua block type, for owner_of"""
    config = os.path.abspath(config)
    entry = {"files": [[f, stamp(f)] for f in watched(config, found)],
             "types": {t["flavor"]: t.get("plugin") for t in found["block_types"]}}
    try:
        with locked():
            kept = read("types.json")
            if kept.get(config) != entry:
                kept[config] = entry
                write("types.json", {k: v for k, v in kept.items() if os.path.isfile(k)})
    except (OSError, Error):
        pass


def owner_of(config, flavor):
    """the plugin whose lua module declares the block type, or None. the file is only run when it changed"""
    try:
        kept = read("types.json").get(os.path.abspath(config))
    except (OSError, Error):
        return None
    if kept and flavor in kept["types"] and all(stamp(f) == was for f, was in kept["files"]):
        return kept["types"][flavor]
    return next((t.get("plugin") for t in report(config)["block_types"] if t["flavor"] == flavor), None)


def error_of(found):
    """the first error, short enough for one line of a block"""
    for i in found["issues"]:
        if i["level"] == "error":
            text = re.sub(r"(?:[^\s:]*/)+(?=[^\s/:]+\.lua)", "", i["text"])
            return text if re.match(r"[^\s:]+\.lua:\d+", text) else "%s: %s" % (i["at"], text)


def setting(found, key, default):
    values = [s.get("value") for s in found["settings"] if s.get("key") == key]
    return values[-1] if values else default


def timing(found):
    try:
        text = setting(found, "dactyl.plugin_backoff", None)
        delays = tuple(float(x) for x in str(text).split(",")) if text else BACKOFF
        return delays, float(setting(found, "dactyl.plugin_stable", STABLE))
    except ValueError:
        return BACKOFF, STABLE


def declarations(found):
    return {p["name"]: p for p in found["plugins"]}


def flavors(found):
    """flavor -> (declaration, flavor entry). a lua block type of the same name wins"""
    taken = {t["flavor"] for t in found["block_types"]}
    out = {}
    for decl in found["plugins"]:
        for entry in decl.get("flavors") or []:
            if entry["flavor"] not in taken:
                out.setdefault(entry["flavor"], (decl, entry))
    return out


def fingerprint(decl):
    keys = ("command", "module", "env", "settings", "enabled", "flavors")
    return hashlib.sha256(json.dumps([decl.get(k) for k in keys], sort_keys=True).encode()).hexdigest()[:16]


def stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size, st.st_ino]


def program_stamp(decl, config):
    """changes when the program, or a file named in its arguments, is replaced"""
    base = os.path.dirname(os.path.abspath(config))
    command = decl.get("command") or []
    if decl.get("module_file"):
        return [stamp(decl["module_file"])]
    paths = command[:1] + [p for p in (os.path.join(base, a) for a in command[1:]) if os.path.isfile(p)]
    return [stamp(p) for p in paths]


def digest(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


# ---- state shared by the blocks and the command line

def runtime_dir():
    path = os.path.join(hostos.runtime_dir(), "dactyl-plugins")
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.lstat(path)
    if st.st_uid != os.getuid() or os.path.islink(path):
        raise Error(path + " is not a folder of yours")
    return path


def read(name):
    try:
        with open(os.path.join(runtime_dir(), name)) as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write(name, value):
    path = os.path.join(runtime_dir(), name)
    tmp = "%s.%d" % (path, os.getpid())
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(value, f)
    os.replace(tmp, path)


@contextlib.contextmanager
def locked(name="lock"):
    fd = os.open(os.path.join(runtime_dir(), name), os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def changes():
    value = read("changes.json")
    return {"plugins_changed": value.get("plugins_changed", 0), "block_creators_changed": value.get("block_creators_changed", 0)}


def bump(*names):
    value = read("changes.json")
    for name in names:
        value[name] = value.get(name, 0) + 1
    write("changes.json", value)


def generation():
    return read("reload.json").get("generation", 0)


def state_file(name):
    return "plugin-%s.json" % name


def state_of(decl):
    """a plugin's state now: ready, crashed, gave_up or disabled, with its crash count"""
    st = read(state_file(decl["name"]))
    if st.get("hash") != fingerprint(decl):
        st = {"asked": st.get("asked", 0)}
    state = st.get("state") or "ready"
    if state == "crashed" and time.time() >= st.get("retry_at", 0):
        state = "ready"
    if not decl.get("enabled", True):
        state = "disabled"
    return dict(st, state=state, crashes=st.get("crashes", 0))


def change_state(decl, edit):
    with locked():
        before = state_of(decl)
        st = dict(before, hash=fingerprint(decl))
        edit(st)
        write(state_file(decl["name"]), st)
        if (st["state"], st["crashes"]) != (before["state"], before["crashes"]):
            bump("plugins_changed", *(["block_creators_changed"] if REASONS.get(st["state"]) != REASONS.get(before["state"]) else []))
    return st


def crashed(decl, found, ran, why, built, once=None):
    """count a crash. several that saw the same one give it the same name in once"""
    delays, stable = timing(found)

    def edit(st):
        if once and st.get("once") == once:
            return
        st["once"] = once
        st["crashes"] = (0 if ran >= stable else st["crashes"]) + 1
        st["exit"], st["program"] = why, built
        st["count"] = st.get("count", 0) + 1
        st["last_error"] = {"message": why, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if st["crashes"] > len(delays):
            st["state"] = "gave_up"
        else:
            st["state"], st["retry_at"] = "crashed", time.time() + delays[st["crashes"] - 1]

    return change_state(decl, edit)


def healthy(st):
    st.update(state="ready", crashes=0)


def availability(decl):
    st = state_of(decl)
    reason = REASONS.get(st["state"])
    if not reason:
        return None
    out = {"state": "unavailable", "reason": reason, "message": MESSAGES[reason]}
    if reason == "plugin_crashed":
        out["retry_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(st["retry_at"]))
    return out


def plugins_status(found):
    out = []
    for decl in found["plugins"]:
        st = state_of(decl)
        entry = {"name": decl["name"]}
        if availability(decl):
            entry["availability"] = availability(decl)
        if st.get("count"):
            entry.update(restarts=st["count"], last_error=st.get("last_error"))
        names = [c["name"] for c in creators(found) if c.get("plugin") == decl["name"]]
        if names and not entry.get("availability"):
            entry["creators"] = names
        out.append(entry)
    return out


def status_lines(entries):
    out = []
    for p in entries:
        a = p.get("availability")
        line = "plugin: %s: %s" % (p["name"], "unavailable: " + a["reason"] if a else "running")
        if a and a.get("retry_at"):
            wait = time.mktime(time.strptime(a["retry_at"][:19], "%Y-%m-%dT%H:%M:%S")) - time.time()
            line += ", retry in %ds" % max(1, round(wait))
        out.append(line)
        if p.get("creators"):
            out.append("  creators: " + ", ".join(p["creators"]))
        if p.get("restarts"):
            out.append("  restarts: %d" % p["restarts"])
        if p.get("last_error"):
            out.append("  last error: " + p["last_error"]["message"])
    return out


def creator_of(flavor):
    """a flavor is its creator's name and one more label"""
    head, _, last = flavor.rpartition(".")
    return (head, last) if "." in head else (flavor, last)


def block_api(entry):
    """a lua block type's default keys and method actions, as block_creator.list shows them"""
    out = {}
    if entry.get("keys"):
        out["keys"] = entry["keys"]
    if entry.get("events"):
        out["events"] = entry["events"]
    methods = {}
    for name, method in (entry.get("methods") or {}).items():
        shown = methods[name] = {}
        if method.get("title"):
            shown["action"] = {"title": method["title"]}
        if method.get("description"):
            shown["description"] = method["description"]
        args = method.get("args")
        if isinstance(method.get("input_schema"), dict):
            shown["input_schema"] = method["input_schema"]
        elif isinstance(args, dict):
            if "type" in args:
                shown["input_schema"] = args
            else:
                shown["input_schema"] = {
                    "type": "object", "additionalProperties": False,
                    "properties": {k: {} if v.rstrip("?") == "any" else {"type": v.rstrip("?")} for k, v in args.items()},
                    "required": sorted(k for k, v in args.items() if not v.endswith("?"))}
    if methods:
        out["methods"] = methods
    return out


def creators(found):
    out = {"com.superlogical.terminal": {
        "name": "com.superlogical.terminal", "title": "Terminal", "api": {}, "flavors": [{
            "name": "shell", "flavor": "com.superlogical.terminal.shell", "title": "Shell",
            "description": "a terminal that runs a shell or a command", "options_schema": {
                "type": "object", "properties": {"command": {"type": "array", "items": {"type": "string"}},
                                                 "cwd": {"type": "string"}, "env": {"type": "object"}}}}]}}
    offered = [(t, t.get("plugin"), None) for t in found["block_types"]]
    offered += [(entry, decl["name"], decl) for decl, entry in flavors(found).values()]
    for entry, plugin, decl in offered:
        name, short = creator_of(entry["flavor"])
        title = entry.get("title") if entry.get("title") != entry["flavor"] else None
        flavor = {"name": short, "flavor": entry["flavor"], "title": title or short.replace("_", " ").capitalize(),
                  "description": entry.get("description") or "", "options_schema": entry.get("options_schema") or True}
        if entry.get("open"):
            flavor["open"] = entry["open"]
        if entry.get("problem"):
            flavor["availability"] = dict(zip(("state", "reason", "message"), ("unavailable", *entry["problem"])))
        creator = out.setdefault(name, {"name": name, "title": entry.get("creator_title") or flavor["title"],
                                        "flavors": [], "api": {}})
        if entry.get("creator_description"):
            creator["description"] = entry["creator_description"]
        creator["flavors"].append(flavor)
        creator["api"].update(block_api(entry))
        if plugin:
            creator["plugin"] = plugin
        if decl and availability(decl):
            creator["availability"] = availability(decl)
    return sorted(out.values(), key=lambda c: c["name"])


def restart(config, name):
    import rexplugin
    if name in declarations(report(config)):
        rexplugin.forget(name)
    found = report(config)
    decl = declarations(found).get(name)
    if not decl:
        raise Error("plugin_not_found: no plugin named " + str(name))
    if not decl.get("enabled", True):
        raise Error("plugin_disabled: %s is disabled in the configuration file" % name)

    def edit(st):
        healthy(st)
        st.pop("count", None)
        st.pop("last_error", None)
        st["asked"] = st.get("asked", 0) + 1

    change_state(decl, edit)
    with locked():
        bump("plugins_changed")
    return {}


def reload(config):
    """rex config reload: check the file and tell every running block to look again"""
    found = report(config)
    with locked():
        value = read("reload.json")
        value["generation"] = value.get("generation", 0) + 1
        listed = json.dumps([[p["name"], fingerprint(p)] for p in found["plugins"]] +
                            [t["flavor"] for t in found["block_types"]])
        if not error_of(found):
            if value.get("listed", "[]") != listed:
                bump("plugins_changed", "block_creators_changed")
            value["listed"] = listed
        write("reload.json", value)
    for decl in found["plugins"]:
        built = read(state_file(decl["name"])).get("program")
        # a fixed program gets a fresh start
        if state_of(decl)["state"] in ("crashed", "gave_up") and built != program_stamp(decl, config):
            change_state(decl, healthy)
    diagnostics = [{"severity": i["level"], "source": i["at"], "message": i["text"]} for i in found["issues"]]
    return {"generation": value["generation"], "diagnostics": diagnostics}


def title_of(flavor, entry):
    title = entry.get("title")
    return title if title and title != flavor else flavor.rpartition(".")[2].replace("_", " ").capitalize()


def command(found, config, flavor, options):
    """the program and arguments of a block's terminal, or None when no plugin offers the flavor"""
    offer = flavors(found).get(flavor)
    if not offer:
        return None
    decl = offer[0]
    reason = REASONS.get(state_of(decl)["state"])
    if reason:
        raise Error('block_unavailable: cannot create a block of flavor "%s": unavailable: %s (%s)' % (flavor, reason, MESSAGES[reason]))
    import blockapi
    bad = decl.get("contract") == "rex" and blockapi.mismatch(options, offer[1].get("options_schema"), empty=True)
    if bad:
        raise Error("bad_request: options: " + bad)
    if offer[1].get("problem"):
        raise Error('block_unavailable: cannot create a block of flavor "%s": unavailable: %s (%s)' % (flavor, *offer[1]["problem"]))
    # the window reads --title from the terminal's arguments, before the block has labelled itself
    return [sys.executable, "-B", ME, "run", flavor, "--title", title_of(flavor, offer[1]),
            "--config", os.path.abspath(config), "--id", flavor[:55] + "-" + uuid.uuid4().hex[:8], "--options", json.dumps(options)]


# ---- noticing a change

class Watch:
    """poll() says "reload" after rex config reload, "files" once a watched file has changed and settled"""

    def __init__(self, files, enabled=True):
        self.files, self.enabled = list(files), enabled
        self.generation = generation()
        self.seen = self.stamps()
        self.settle = None
        self.due = time.monotonic() + POLL

    def stamps(self):
        return [stamp(p) for p in self.files]

    def poll(self):
        now = time.monotonic()
        if now < self.due:
            return None
        self.due = now + POLL
        number = generation()
        if number != self.generation:
            self.generation, self.seen, self.settle = number, self.stamps(), None
            return "reload"
        if not self.enabled:
            return None
        seen = self.stamps()
        if seen != self.seen:
            self.seen, self.settle = seen, now + DEBOUNCE
        elif self.settle and now >= self.settle:
            self.settle = None
            return "files"
        return None


def watched(config, found):
    return sorted({os.path.abspath(config), *(os.path.abspath(f) for f in found["files"])})


# ---- one block of a plugin

def spawn_program(argv, env):
    """the one place a plugin's program starts, in the foreground of the block's terminal"""
    def foreground():
        os.setpgrp()
        signal.signal(signal.SIGTTOU, signal.SIG_IGN)
        os.tcsetpgrp(0, os.getpgrp())
        signal.signal(signal.SIGTTOU, signal.SIG_DFL)

    return subprocess.Popen(argv, env=env, preexec_fn=foreground)


def resume_report(argv):
    """OSC 7577: after a server restart dactyl-core runs this block again instead of a shell"""
    token = os.environ.get("OSC7577_TOKEN")
    if not token:
        return ""
    words = ",".join(base64.b64encode(a.encode()).decode() for a in argv)
    body = "pid=%d:time=%d:argv=%s" % (os.getpid(), time.time(), words)
    return "\x1b]7577;%s:mac=%s\x1b\\" % (body, hashlib.sha256(("%s:%s" % (body, token)).encode()).hexdigest())


class Block:
    def __init__(self, flavor, config, ident, options, found=None):
        self.flavor, self.config, self.ident, self.options = flavor, config, ident, options
        self.found = found or report(config)
        offer = flavors(self.found).get(flavor)
        if not offer:
            raise Error(error_of(self.found) or "no plugin offers " + flavor)
        self.decl = offer[0]
        self.title = title_of(flavor, offer[1])
        self.built = program_stamp(self.decl, config)
        self.gone = False
        self.child = None
        self.code = None
        self.started = 0.0
        self.asked = 0
        self.shown = None
        self.leaving = False
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
        self.folder = os.path.join(base, "dactyl", "blocks")
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        address = os.environ.get("DC_TERMINAL_ID")
        self.block_id = "block:" + address if address else ident
        try:
            host = lua().Host({"block": self.block_id if address else None})
            self.session_id = host.session_id
        except (Exception, SystemExit):
            host, self.session_id = None, ""
        # the window sees the plugin's program, so the block says its own name
        if host and address:
            try:
                host.label(address, {"dactyl.block": self.title})
            except (Exception, SystemExit):
                pass

    def environment(self):
        decl = self.decl
        env = dict(os.environ)
        env.update({k: str(v) for k, v in (decl.get("env") or {}).items()})
        env.update(
            DACTYL_PLUGIN=decl["name"], DACTYL_BLOCK_FLAVOR=self.flavor, DACTYL_BLOCK_ID=self.block_id,
            DACTYL_SESSION_ID=self.session_id, DACTYL_BLOCK_OPTIONS=json.dumps(self.options),
            DACTYL_PLUGIN_SETTINGS=json.dumps(decl.get("settings") or {}),
            DACTYL_BLOCK_STATE=os.path.join(self.folder, self.ident + ".state"))
        return env

    def argv(self):
        words = {"{flavor}": self.flavor, "{id}": self.block_id, "{session}": self.session_id,
                 "{options}": json.dumps(self.options)}
        return self.decl["command"][:1] + [words.get(a, a) for a in self.decl["command"][1:]]

    def say(self, text):
        os.write(1, text.encode("utf-8", "replace"))

    def note(self, text):
        """a line under whatever the program has drawn"""
        try:
            rows, cols = struct.unpack("HHHH", fcntl.ioctl(1, termios.TIOCGWINSZ, b"\0" * 8))[:2]
        except OSError:
            rows, cols = 24, 80
        text = "".join(c if c.isprintable() else "?" for c in text)[:cols or 80]
        self.say("\x1b7\x1b[%d;1H\x1b[0;7m%s\x1b[0m\x1b[K\x1b8" % (rows or 24, text))

    def message(self, text):
        if text != self.shown:
            self.shown = text
            self.say("\r\n\x1b[7m%s\x1b[0m\x1b[K\r\n" % "".join(c if c.isprintable() else "?" for c in text))

    def start(self):
        self.say("\x1b]2;%s\x07" % self.decl["name"])
        self.asked = state_of(self.decl).get("asked", 0)
        if state_of(self.decl)["crashes"]:
            change_state(self.decl, lambda st: st.update(state="ready"))
        self.shown, self.code, self.started = None, None, time.monotonic()
        termios.tcsetattr(0, termios.TCSADRAIN, self.tty)
        try:
            self.child = spawn_program(self.argv(), self.environment())
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            self.take_terminal()
            self.failed("cannot start: " + (getattr(e, "strerror", None) or str(e)))

    def take_terminal(self):
        try:
            os.tcsetpgrp(0, os.getpgrp())
            tty.setraw(0)
        except (OSError, termios.error):
            pass

    def signal_child(self, sig):
        try:
            os.killpg(self.child.pid, sig)
        except OSError:
            pass

    def stop(self):
        if not self.child:
            return
        self.signal_child(signal.SIGTERM)
        self.signal_child(signal.SIGCONT)
        end = time.monotonic() + GRACE
        while self.child.poll() is None and time.monotonic() < end:
            time.sleep(0.02)
        self.signal_child(signal.SIGKILL)
        self.child.wait()
        self.child = None
        self.take_terminal()
        self.say(RESET)

    def reap(self):
        pid, status = os.waitpid(self.child.pid, os.WNOHANG | os.WUNTRACED)
        if not pid:
            return
        if os.WIFSTOPPED(status):
            self.signal_child(signal.SIGCONT)
            return
        self.child.returncode = code = os.waitstatus_to_exitcode(status)
        self.signal_child(signal.SIGTERM)
        self.child = None
        self.take_terminal()
        # ctrl+c, a closing pane and status 0 are the person ending the block
        if code in (0, 130, -signal.SIGINT, -signal.SIGHUP):
            self.leaving = True
            return
        self.say(RESET)
        self.failed("exited with status %d" % code if code > 0 else "killed by signal %d" % -code)

    def failed(self, why):
        crashed(self.decl, self.found, time.monotonic() - self.started, why, self.built)

    def fds(self):
        """what to wait on: with a program running, the terminal is its own"""
        return [] if self.child else [0]

    def pump(self, ready):
        pass

    def idle(self):
        """with no program running: say why, and start one when it may"""
        name, st = self.decl["name"], state_of(self.decl)
        if self.gone:
            self.message("%s is no longer declared in %s." % (name, os.path.basename(self.config)))
        elif st["state"] == "disabled":
            self.message("%s is disabled in %s." % (name, os.path.basename(self.config)))
        elif st["state"] == "gave_up":
            self.message("%s gave up after %d crashes (%s). r tries again, q closes." % (name, st["crashes"], st.get("exit")))
        elif st["state"] == "crashed":
            left = max(1, round(st["retry_at"] - time.time()))
            if self.shown is None or "crashed" not in self.shown:
                self.message("%s crashed (%s). Starting again in %d s." % (name, st.get("exit"), left))
        else:
            self.start()

    def look(self, why):
        found = report(self.config)
        broken = error_of(found) or (self.decl["name"] in found["broken"] and "the entry for %s has a mistake" % self.decl["name"])
        if broken:
            self.note(("Still running the old version. " if self.child else "The configuration was not loaded. ") + broken)
            return
        self.found = found
        self.watch.files = watched(self.config, found)
        self.watch.enabled = setting(found, "dactyl.watch", True) is not False
        self.watch.seen = self.watch.stamps()
        offer = flavors(found).get(self.flavor)
        if not offer:
            self.gone = True
            self.stop()
            return
        built = program_stamp(offer[0], self.config)
        changed = self.gone or fingerprint(offer[0]) != fingerprint(self.decl) or (why == "reload" and built != self.built)
        self.decl, self.gone = offer[0], False
        if changed:
            self.built = built
            self.stop()
            self.shown = None

    def run(self):
        self.tty = termios.tcgetattr(0)
        signal.signal(signal.SIGTTOU, signal.SIG_IGN)
        wake, write_end = os.pipe()
        os.set_blocking(write_end, False)
        signal.set_wakeup_fd(write_end)
        signal.signal(signal.SIGCHLD, lambda *_: None)
        signal.signal(signal.SIGINT, lambda *_: None)

        def leave(*_):
            self.leaving = True

        signal.signal(signal.SIGTERM, leave)
        signal.signal(signal.SIGHUP, leave)
        self.watch = Watch(watched(self.config, self.found), setting(self.found, "dactyl.watch", True) is not False)
        self.asked = state_of(self.decl).get("asked", 0)
        self.take_terminal()
        try:
            while not self.leaving:
                if self.child:
                    self.reap()
                elif not self.leaving:
                    self.idle()
                if self.leaving:
                    break
                running = self.child
                ready = select.select([wake] + self.fds(), [], [], POLL)[0]
                if wake in ready:
                    os.read(wake, 64)
                self.pump(ready)
                if 0 in ready and not running:
                    data = os.read(0, 64)
                    if not data or b"q" in data or b"\x03" in data:
                        break
                    if b"r" in data and state_of(self.decl)["state"] in ("gave_up", "crashed"):
                        try:
                            restart(self.config, self.decl["name"])
                        except Error:
                            self.look("reload")
                why = self.watch.poll()
                if why:
                    self.look(why)
                if not self.gone and state_of(self.decl).get("asked", 0) != self.asked:
                    self.asked = state_of(self.decl).get("asked", 0)
                    self.stop()
                    self.shown = None
                # a run this long clears the count
                if self.child and time.monotonic() - self.started >= timing(self.found)[1] and state_of(self.decl)["crashes"]:
                    change_state(self.decl, healthy)
        finally:
            try:
                self.stop()
                termios.tcsetattr(0, termios.TCSADRAIN, self.tty)
            except (OSError, termios.error):
                pass
        return 0


def main(argv):
    if len(argv) == 2 and argv[0] == "report":
        def show(summary):
            sys.stdout.write(json.dumps(summary))
            sys.stdout.flush()

        lua().run_report(argv[1], show)
        return 0
    if len(argv) < 2 or argv[0] != "run":
        sys.stderr.write(__doc__)
        return 2
    given = dict(zip(argv[2::2], argv[3::2]))
    if not os.isatty(0) or not os.isatty(1):
        sys.stderr.write("Error: a plugin block needs a terminal\n")
        return 1
    try:
        options = json.loads(given.get("--options") or "{}")
        found = report(given["--config"])
        kind = Block
        offer = flavors(found).get(argv[1])
        if offer and offer[0].get("contract") == "rex":
            import pluginpane
            kind = pluginpane.Block
        return kind(argv[1], given["--config"], given["--id"], options, found).run()
    except (Error, ValueError, KeyError) as e:
        sys.stderr.write("Error: %s\n" % e)
        return 1


if __name__ == "__main__":
    # rexplugin imports this file by name, and has to get this copy of it
    sys.modules["plugins"] = sys.modules[__name__]
    sys.exit(main(sys.argv[1:]))
