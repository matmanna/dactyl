"""command plugins written for rex: json lines over the two descriptors named in REX_PLUGIN_PIPES.

rex has not published this protocol, STREAM.md says what is known of it. this file starts such a program and reads
what it offers. pluginhost.py serves its blocks and pluginpane.py is what runs in each one's terminal.
"""
import contextlib
import fcntl
import json
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time

import blockapi
import plugins

API_REVISION = 69
PROBE, CLOSE = 5.0, 1.0
MAX_LINE = 4 << 20
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*$")
CREATOR = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+$")


class Pipes:
    """one running program and the two pipes to it"""

    def __init__(self, argv, env, cwd, **more):
        theirs_in, self.wfd = os.pipe()
        self.rfd, theirs_out = os.pipe()

        def place():
            # clear of 3 and 4 first, in case a pipe already sits there
            a, b = fcntl.fcntl(theirs_in, fcntl.F_DUPFD, 10), fcntl.fcntl(theirs_out, fcntl.F_DUPFD, 10)
            os.dup2(a, 3)
            os.dup2(b, 4)
            os.close(a)
            os.close(b)

        env = dict(env, REX_PLUGIN_PIPES="3,4")
        try:
            self.process = subprocess.Popen(argv, env=env, cwd=cwd, preexec_fn=place, close_fds=False,
                                            stdin=subprocess.DEVNULL, start_new_session=True, **more)
        except BaseException:
            self.close()
            raise
        finally:
            os.close(theirs_in)
            os.close(theirs_out)
        os.set_blocking(self.wfd, False)
        self.buffer, self.eof = b"", False

    def send(self, message):
        data = json.dumps(message).encode() + b"\n"
        end = time.monotonic() + 1
        while data and time.monotonic() < end:
            try:
                data = data[os.write(self.wfd, data):]
            except BlockingIOError:
                select.select([], [self.wfd], [], 0.05)
            except OSError:
                return

    def read(self):
        """the messages that have arrived. a line that is not a json object is dropped"""
        while not self.eof and select.select([self.rfd], [], [], 0)[0]:
            data = os.read(self.rfd, 65536)
            self.eof = not data
            self.buffer += data
        *lines, self.buffer = self.buffer.split(b"\n")
        if len(self.buffer) > MAX_LINE:
            self.buffer = b""
        out = []
        for line in lines:
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                out.append(value)
        return out

    def close(self):
        for fd in (self.rfd, self.wfd):
            try:
                os.close(fd)
            except OSError:
                pass

    def end(self, grace):
        self.send({"type": "shutdown", "grace_ms": int(grace * 1000)})
        try:
            self.process.wait(grace)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except OSError:
            pass
        self.process.wait()
        self.close()


def state_dir(name):
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = os.path.join(base, "dactyl", "plugins", name)
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def environment(decl):
    env = dict(os.environ)
    env.update({k: str(v) for k, v in (decl.get("env") or {}).items()})
    return env


def hello(decl, scratch, endpoint):
    message = {"type": "hello", "api_revision": API_REVISION, "rex_version": "1.1.0-preview.4", "name": decl["name"],
               "state_dir": state_dir(decl["name"]), "scratch_dir": scratch, "host_id": "dactyl", "sessions_saved": True,
               "data_endpoint": endpoint}
    if decl.get("settings"):
        message["settings"] = decl["settings"]
    return message


# ---- which contract a program speaks

def ask(decl):
    """start the program once, without a terminal, and return its welcome, or None"""
    folder = tempfile.mkdtemp(prefix="probe-", dir=plugins.runtime_dir())
    env = dict(environment(decl), TERM="dumb", REX_SERVER="unix://" + blockapi.core_path())
    # nothing dials it, a program may still refuse to start without one
    data = socket.socket(socket.AF_UNIX)
    pipes = None
    try:
        data.bind(os.path.join(folder, "d"))
        data.listen(1)
        pipes = Pipes(decl["command"], env, state_dir(decl["name"]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pipes.send(hello(decl, folder, os.path.join(folder, "d")))
        end = time.monotonic() + PROBE
        while time.monotonic() < end:
            select.select([pipes.rfd], [], [], 0.05)
            for message in pipes.read():
                if message.get("type") == "welcome":
                    return message
            if pipes.eof or pipes.process.poll() is not None:
                return None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    finally:
        if pipes:
            pipes.end(CLOSE)
        data.close()
        shutil.rmtree(folder, ignore_errors=True)


def cache_file(name):
    return "contract-%s.json" % name


def forget(name):
    with contextlib.suppress(OSError):
        os.unlink(os.path.join(plugins.runtime_dir(), cache_file(name)))


def welcome_of(decl, config):
    """the welcome of a rex plugin, or None for a program that speaks dactyl's contract. asked once per program"""
    key = [plugins.fingerprint(decl), plugins.program_stamp(decl, config)]
    name = cache_file(decl["name"])
    with plugins.locked(name + ".lock"):
        seen = plugins.read(name)
        if seen.get("key") != key:
            welcome = ask(decl)
            seen = {"key": key, "contract": "rex" if welcome else "dactyl", "welcome": welcome}
            plugins.write(name, seen)
    return seen.get("welcome")


def revision_problem(welcome):
    """why the program's revision cannot be served, or None. a missing one reads as 0"""
    theirs = welcome.get("api_revision")
    if isinstance(theirs, int) and theirs > API_REVISION:
        return "the host speaks revisions 0 to %d and the plugin chose %d" % (API_REVISION, theirs)


def problem_of(flavor, ui, revision):
    """[reason, message] for a flavor dactyl cannot show, or None"""
    if revision:
        return ["plugin_failed", revision]
    if ui and "terminal" not in ui:
        return ["ui_unsupported", "%s draws with the ui %s, and dactyl shows only the ui terminal" % (
            flavor, ", ".join(map(str, ui)))]


def method_entries(api, flavor):
    """the methods of one flavor: all of its creator's, or the ones the flavor names"""
    only, out = flavor.get("methods"), {}
    for key, method in (api.get("methods") or {}).items():
        if isinstance(only, list) and key not in only:
            continue
        method = method if isinstance(method, dict) else {}
        action = method.get("action") if isinstance(method.get("action"), dict) else {}
        out[key] = {"description": method.get("description"), "title": method.get("title") or action.get("title")}
        if isinstance(method.get("input_schema"), dict):
            out[key]["input_schema"] = method["input_schema"]
    return out


def flavor_entries(welcome, issues, at):
    """the block types a welcome offers, shaped as a declaration's flavors"""
    out, revision = [], revision_problem(welcome)
    for creator in welcome.get("creators") or []:
        if not isinstance(creator, dict):
            continue
        name, flavors = creator.get("name"), creator.get("flavors")
        why = None
        if not isinstance(name, str) or not CREATOR.match(name):
            why = "the creator name needs two or more labels"
        elif not creator.get("title") or not creator.get("description"):
            why = "a creator needs a title and a description"
        elif not isinstance(flavors, list) or not flavors:
            why = "the creator offers no flavors"
        elif not all(isinstance(f, dict) and NAME.match(str(f.get("name") or "")) for f in flavors):
            why = "a flavor name is not valid"
        if why:
            issues.append({"level": "warning", "at": at, "text": "left out the creator %s: %s" % (name, why)})
            continue
        api = creator.get("api") if isinstance(creator.get("api"), dict) else {}
        for f in flavors:
            flavor, ui = "%s.%s" % (name, f["name"]), f.get("ui")
            ui = [ui] if isinstance(ui, str) else ui if isinstance(ui, list) else []
            entry = {"flavor": flavor, "title": f.get("title"), "description": f.get("description"),
                     "options_schema": f.get("options_schema"), "methods": method_entries(api, f), "events": api.get("events"),
                     "creator": name, "creator_title": creator["title"], "creator_description": creator["description"],
                     "short": f["name"], "ui": ui}
            if isinstance(f.get("open"), list):
                entry["open"] = [c for c in f["open"] if isinstance(c, dict)]
            problem = problem_of(flavor, ui, revision)
            if problem:
                entry["problem"] = problem
            out.append(entry)
    return out


def read_contracts(found, config):
    """give each rex plugin in a report the flavors its program offers"""
    default = plugins.setting(found, "dactyl.plugin_probe", True) is not False
    for decl in found["plugins"]:
        if not decl.get("command") or not decl.get("enabled", True) or not decl.get("probe", default):
            continue
        welcome = welcome_of(decl, config)
        if welcome:
            decl["contract"] = "rex"
            decl["flavors"] = flavor_entries(welcome, found["issues"], "rex.plugin " + decl["name"])


def error_text(reply):
    error = reply.get("error")
    if not isinstance(error, dict):
        return "internal", str(error)
    return str(error.get("code") or "internal"), str(error.get("message") or "")
