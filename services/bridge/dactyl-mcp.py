#!/usr/bin/env python3
"""dactyl-mcp: MCP stdio server exposing dactyl-core terminals and agents.

Tools over the local dactyl-core command. DACTYL_CORE names another one: a path,
or `hc` for herdr-core. DACTYL_APP_TOKEN says which app this is, and `dactyl apps`
says what that app may do. The list is read again for every call.

Safety:
  - kill switch: ~/.config/dactyl/bridge.OFF stops new work
  - audit log: ~/.local/state/dactyl/bridge-audit.jsonl (each call + app + args + result status,
    and the message of an error). Results, file contents, sent text and pressed keys are left
    out; command lines are kept. At 5 MB it moves to bridge-audit.jsonl.1, replacing the last one
  - prompts: a tool can list and read what an agent waits for. No tool answers one, and typing
    into a terminal that waits for a person is refused
"""
import base64
import fcntl
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

COMPAT = Path(__file__).resolve().parents[2] / "compat"
sys.dont_write_bytecode = True
sys.path[:0] = [str(COMPAT / "rex-cli"), str(COMPAT / "rex-lua")]

import agentprompts
import appaccess
import coreconn
import rexlayout

SERVER_NAME = "dactyl-mcp"
SERVER_VERSION = "0.2.0"
PROTOCOL = "2025-06-18"

STATE = Path(os.environ.get("DACTYL_STATE", Path.home() / ".local/state/dactyl"))
AUDIT = STATE / "bridge-audit.jsonl"
AUDIT_OLD = STATE / "bridge-audit.jsonl.1"
AUDIT_MAX = 5_000_000
LEFT_OUT = ("content", "text", "keys")
# not passed on: the first call can start dactyl-core, which keeps its environment
APP_TOKEN = os.environ.pop(appaccess.TOKEN, None)
KILL = Path(os.environ.get("DACTYL_BRIDGE_OFF", Path.home() / ".config/dactyl/bridge.OFF"))


def audit(tool, args, status, error=None):
    who = {"app": APP["name"], "app_id": APP["id"]}
    if isinstance(args, dict):
        args = {k: "(left out)" if k in LEFT_OUT else v for k, v in args.items()}
    try:
        # command lines can hold secrets: this account only
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(STATE, 0o700)
        lock = os.open(STATE, os.O_RDONLY)
        try:
            # another server may be moving the file
            fcntl.flock(lock, fcntl.LOCK_EX)
            if AUDIT.exists() and AUDIT.stat().st_size >= AUDIT_MAX:
                os.replace(AUDIT, AUDIT_OLD)
            fd = os.open(AUDIT, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "a") as f:
                f.write(json.dumps({
                    "ts": time.time(), **who, "tool": tool, "args": args,
                    "status": status, "error": error and str(error)[:300],
                }, default=str) + "\n")
        finally:
            os.close(lock)
    except OSError:
        pass


def killed():
    return KILL.exists()


# --- what this app may do ----------------------------------------------------

READ = {"dactyl_list_machines", "dactyl_list_terminals", "dactyl_get_terminal", "dactyl_read_output",
        "dactyl_wait_terminal", "dactyl_bridge_status", "dactyl_read_audit", "dactyl_prompt_list",
        "dactyl_approve_prompt"}
TYPE = READ | {"dactyl_send_text", "dactyl_send_keys", "dactyl_interrupt"}
# the last app the token belonged to, for the audit log
APP = {"name": None, "id": None}


class Refused(Exception):
    pass


def access():
    """this app's entry in the list as it is now, or Refused"""
    try:
        saved = appaccess.load()
    except appaccess.AccessError as e:
        raise Refused(str(e))
    if APP_TOKEN is None:
        APP.update(name=appaccess.NO_TOKEN, id="-")
        level = appaccess.without_token(saved, appaccess.used_before(AUDIT))
        if level == "off":
            raise Refused("this app has no token. the user can add it with: dactyl apps add NAME")
        return {"name": APP["name"], "id": "-", "allow": level, "sessions": [], "folders": []}
    app = appaccess.find(saved, APP_TOKEN)
    if not app:
        raise Refused("the user has not let this app in, or took its access away")
    APP.update(name=app["name"], id=app["id"])
    return app


def may(app, tool):
    return app["allow"] == "full" or tool in (TYPE if app["allow"] == "type" else READ)


def limits(app):
    return [app[k] for k in ("allow", "sessions", "folders")]


# what access was when the call in progress began
HELD = {"limits": None}


def still_allowed():
    if HELD["limits"] is None:
        return
    if killed():
        raise Refused("bridge kill switch is on (~/.config/dactyl/bridge.OFF)")
    if limits(access()) != HELD["limits"]:
        raise Refused("the user changed what this app may do during the call")


def find_core():
    named = os.environ.get("DACTYL_CORE")
    if named:
        return os.path.expanduser(named)
    # desktop apps often start mcp servers without ~/.local/bin on PATH
    for name in ("dactyl-core", "dcore"):
        for path in (None, os.path.expanduser("~/.local/bin")):
            found = shutil.which(name, path=path)
            if found:
                return found
    return "dactyl-core"


CORE = find_core()


def core(*args, timeout=60):
    """Run the core's command and return (exit_code, stdout, stderr). Ends it when access goes away."""
    try:
        p = subprocess.Popen([CORE, *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return 127, "", f"{CORE} not found: install dactyl-core, or set DACTYL_CORE to its path"
    end = time.monotonic() + timeout
    try:
        while True:
            try:
                out, err = p.communicate(timeout=0.5)
                return p.returncode, out, err
            except subprocess.TimeoutExpired:
                still_allowed()
                if time.monotonic() > end:
                    return 124, "", f"{CORE} timeout after {timeout}s"
    finally:
        if p.poll() is None:
            p.kill()
            p.communicate()


class CallError(Exception):
    def __init__(self, error):
        super().__init__(error.get("message") or "the call failed")
        self.kind = (error.get("data") or {}).get("kind")
        self.hint = (error.get("data") or {}).get("hint")
        self.code = error.get("code")


class Link:
    """dactyl-core's API through `connect`, for what its commands cannot do and for text a caller gives"""

    def __enter__(self):
        try:
            self.p = subprocess.Popen([CORE, "connect"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            raise CallError({"message": f"{CORE} not found: install dactyl-core, or set DACTYL_CORE to its path"})
        self.n, self.buf = 0, b""
        return self

    def __exit__(self, *_):
        self.p.kill()
        self.p.communicate()

    def __call__(self, method, params=None, timeout=90):
        self.n += 1
        try:
            self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}).encode() + b"\n")
            self.p.stdin.flush()
        except OSError:
            raise CallError({"message": "cannot reach dactyl-core"})
        end = time.monotonic() + timeout
        while True:
            while b"\n" not in self.buf:
                if select.select([self.p.stdout], [], [], 0.5)[0]:
                    more = os.read(self.p.stdout.fileno(), 65536)
                    if not more:
                        raise CallError({"message": "dactyl-core closed the connection"})
                    self.buf += more
                else:
                    still_allowed()
                    if time.monotonic() > end:
                        raise CallError({"message": f"{method} timed out"})
            line, self.buf = self.buf.split(b"\n", 1)
            got = json.loads(line)
            # a request the core cannot parse is answered without its id
            if got.get("id") == self.n or got.get("id") is None and "error" in got:
                if "error" in got:
                    raise CallError(got["error"])
                return got.get("result")


def told(e):
    return {"error": f"{e}: {e.hint}" if e.hint else str(e)}


def ask(method, params, timeout=60):
    """one call over a Link: its result, or {"error": ...}"""
    try:
        with Link() as link:
            return link(method, params, timeout)
    except CallError as e:
        return told(e)


def core_json(*args, timeout=60):
    """The command's JSON, or {"error": ...}. Runs it once: many of these act on a terminal."""
    code, out, err = core(*args[:1], "--json", *args[1:], timeout=timeout)
    if code != 0:
        return {"error": err.strip() or out.strip() or f"exit {code}", "code": code}
    if not out.strip():
        return {"ok": True}
    try:
        return json.loads(out)
    except ValueError as e:
        return {"error": f"bad json: {e}", "raw": out[:2000]}


def text(s):
    return [{"type": "text", "text": s if isinstance(s, str) else json.dumps(s, indent=2, default=str)}]


# --- tool definitions -------------------------------------------------------

TOOLS = [
    ("dactyl_list_machines", "List machines known to dactyl-core (including this computer).", {}, []),
    ("dactyl_list_terminals", "List live terminals (address, name, agent, cwd, state, status, turn, where).", {
        "all": {"type": "boolean", "description": "Include finished terminals."},
        "labels": {"type": "object", "description": "Filter by labels key=value (all must match)."},
    }, []),
    ("dactyl_get_terminal", "Get one terminal's facts.", {
        "terminal": {"type": "string", "description": "Terminal address (t7), name, or machine/t7."},
    }, ["terminal"]),
    ("dactyl_read_output", "Read a terminal's screen and history as text.", {
        "terminal": {"type": "string"},
        "lines": {"type": "integer", "description": "Lines of history above the screen.", "default": 50},
    }, ["terminal"]),
    ("dactyl_start_terminal", "Start a program (or template) in a new terminal on a machine.", {
        "argv": {"type": "array", "items": {"type": "string"}, "description": "Program and arguments, e.g. [\"claude\"]."},
        "line": {"type": "string", "description": "Shell line instead of argv."},
        "name": {"type": "string", "description": "Unique name (1-32 of a-z 0-9 - _)."},
        "cwd": {"type": "string"},
        "on": {"type": "string", "description": "Machine name (omit for this computer)."},
        "keep": {"type": "boolean", "description": "Recover on loss (OSC 7577 / shell)."},
        "bg": {"type": "boolean", "default": True},
    }, []),
    ("dactyl_send_text", "Send text to a terminal, followed by Enter. Refused while it waits for a person.", {
        "terminal": {"type": "string"},
        "text": {"type": "string"},
        "wait": {"type": "boolean", "description": "Wait for the turn this send started."},
        "timeout": {"type": "integer", "description": "Seconds for wait.", "default": 180},
    }, ["terminal", "text"]),
    ("dactyl_send_keys", "Press named keys in a terminal (enter, esc, tab, up, ctrl+c, alt+x, f5, a...). Refused while it waits for a person.", {
        "terminal": {"type": "string"},
        "keys": {"type": "array", "items": {"type": "string"}},
    }, ["terminal", "keys"]),
    ("dactyl_wait_terminal", "Wait until a terminal is not working (or outputs a string, or children end).", {
        "terminal": {"type": "string"},
        "output": {"type": "string", "description": "Wait until it prints this text."},
        "timeout": {"type": "integer", "description": "Seconds before checking in.", "default": 180},
    }, ["terminal"]),
    ("dactyl_interrupt", "Press the stop key (esc if it reports status, else ctrl+c) and report what happened.", {
        "terminal": {"type": "string"},
    }, ["terminal"]),
    ("dactyl_kill_terminal", "End a terminal's program.", {
        "terminal": {"type": "string"},
    }, ["terminal"]),
    ("dactyl_remove_terminal", "Remove a finished terminal.", {
        "terminal": {"type": "string"},
    }, ["terminal"]),
    ("dactyl_keep_terminal", "Set whether a live terminal restarts after loss (keep on/off).", {
        "terminal": {"type": "string"},
        "keep": {"type": "boolean", "default": True},
    }, ["terminal"]),
    ("dactyl_list_templates", "List dactyl-core run templates (agent roles).", {}, []),
    ("dactyl_machine_exec", "Run one program on a machine (no terminal) and return exit code + output.", {
        "argv": {"type": "array", "items": {"type": "string"}},
        "line": {"type": "string"},
        "on": {"type": "string"},
        "cwd": {"type": "string"},
        "timeout": {"type": "integer", "default": 60},
    }, []),
    ("dactyl_read_file", "Read a text file on a machine.", {
        "path": {"type": "string"},
        "on": {"type": "string"},
        "offset": {"type": "integer"},
        "limit": {"type": "integer"},
    }, ["path"]),
    ("dactyl_write_file", "Write a text file on a machine.", {
        "path": {"type": "string"},
        "content": {"type": "string"},
        "on": {"type": "string"},
    }, ["path", "content"]),
    ("dactyl_bridge_status", "Bridge status: kill switch, audit path, core identity and counts.", {}, []),
    ("dactyl_read_audit", "Read the last N audit log entries.", {
        "limit": {"type": "integer", "default": 50},
    }, []),
    ("dactyl_prompt_list", "List agents that wait for a person, with what each one asks. Only the user can answer, in Dactyl.", {
        "terminal": {"type": "string", "description": "Only this terminal."},
    }, []),
    ("dactyl_approve_prompt", "Always refused: only the user can approve or deny a prompt, in Dactyl.", {
        "prompt_id": {"type": "string"},
        "approve": {"type": "boolean"},
    }, ["prompt_id", "approve"]),
]


def tool_schemas():
    out = []
    try:
        app = access()
    except Refused:
        app = {"allow": "read"}
    for name, desc, props, required in TOOLS:
        if not may(app, name):
            continue
        out.append({
            "name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required},
        })
    return out


# --- tool implementations ---------------------------------------------------

def given(args, *names):
    return {n: args[n] for n in names if args.get(n)}


def command(args):
    """argv or line as dactyl-core's own commands send it: one string with spaces or shell signs is a line"""
    if args.get("line"):
        return {"argv": ["sh", "-c", args["line"]]}
    argv = list(args.get("argv") or [])
    if len(argv) == 1 and re.search(r"[\s;|&<>$`*?(){}~'\"]", argv[0]):
        return {"line": argv[0]}
    return {"argv": argv}


def place(args):
    """the machine and folder: a folder here starts from this server's, not from the core's"""
    if args.get("on"):
        return given(args, "on", "cwd")
    try:
        here, named = os.getcwd(), os.environ.get("PWD")
        if named and os.path.realpath(named) == os.path.realpath(here):
            here = named
    except OSError:
        return given(args, "cwd")
    return {"cwd": os.path.join(here, args["cwd"]) if args.get("cwd") else here}


def row(rec):
    """a terminal as `dactyl-core ls --json` lists it"""
    out = {k: rec[k] for k in ("address", "name", "template", "parent", "state", "turn", "exit_code", "signal", "reason", "cwd")
           if rec.get(k) is not None}
    said = rec.get("status") or agentprompts.report(rec)
    if said:
        out["status"] = said["state"]
    out["agent"] = (rec.get("status") or {}).get("app") or os.path.basename((rec.get("argv") or [""])[0])
    where = (rec.get("labels") or {}).get("where")
    if where:
        out["where"] = where
    return out


PERSON = "it waits for a person, so nothing was typed. only the user can answer it, in Dactyl"
HALFWAY = "it began to wait for a person after the text was typed, so enter was not pressed"


def visible(app, link):
    """the live and finished terminals this app may see, by address"""
    if not app["sessions"]:
        listed = link("terminal.list", {"all": True})["terminals"]
        return {t["address"]: t for t in listed if appaccess.reaches(app, t, None)}
    world = rexlayout.World(link)
    return {b["addr"]: b["rec"] for b in world.blocks if appaccess.reaches(app, b["rec"], b["space"])}


def reach(app, terminal):
    """the address of a terminal this app may see: a name could move to another one between two calls"""
    with Link() as link:
        address = link("terminal.get", {"terminal": terminal})["address"]
        if (app["sessions"] or app["folders"]) and address not in visible(app, link):
            raise Refused("this app may not use that terminal")
    return address


def waits(link, address):
    rec = link("terminal.get", {"terminal": address})
    return bool(agentprompts.report(rec) or agentprompts.look(link, address))


def write(link, address, parts, why=PERSON):
    # an empty text part makes core itself refuse a program that waits, in the same step as the write
    if waits(link, address):
        raise Refused(why)
    try:
        return link("terminal.write", {"terminal": address, "parts": [{"text": ""}, *parts]})
    except CallError as e:
        if e.kind == "blocked":
            raise Refused(why)
        if e.code == -32601:
            raise Refused("this needs a newer dactyl-core")
        raise


def press(address, keys):
    with Link() as link:
        for key in keys:
            done = write(link, address, [{"key": key}])
            time.sleep(0.03)
    return done if keys else {"error": "give at least one key"}


def caller():
    """who dactyl-core's own commands say is asking when this server runs them"""
    terminal, sock = os.environ.get("DC_TERMINAL_ID"), os.environ.get("DC_TERMINAL_SOCKET")
    if terminal and (sock is None or coreconn.socket_path(os.environ) in (None, sock)):
        return terminal
    return f"ppid:{os.getpid()}"


def interrupt(address):
    with Link() as link:
        if waits(link, address):
            raise Refused(PERSON)
        rec = link("terminal.get", {"terminal": address})
        if not rec.get("reported"):
            return link("terminal.interrupt", {"terminal": address})
        # terminal.interrupt also presses its key on a program that waits. terminal.write does not
        key = rec.get("stop") or "esc"
        for last in (False, True):
            try:
                write(link, address, [{"key": key}])
                break
            except CallError as e:
                # core gives a program in its first 10 s up to 5 s to stop drawing
                if last or e.kind != "unavailable":
                    raise
        end = link("terminal.wait", {"terminal": address, "timeout": 10})
    return {"outcome": "exited" if end["reason"] == "exit" else "stopped" if end["ended"] else "still_working", "key": key}


def send_in_two(address, rec, message, wait, timeout):
    """paste and enter as two writes: a prompt that opens between them must not get the enter"""
    with Link() as link:
        done = write(link, address, [{"paste": message}])
        time.sleep((rec.get("paste_gap_ms") or 200) / 1000)
        write(link, address, [{"key": rec.get("submit") or "enter"}], HALFWAY)
    if wait:
        done["wait"] = core_json("wait", f"--timeout={timeout}", "--", address, timeout=timeout + 20)
    return done


def call_tool(name, args):
    HELD["limits"] = app = None
    try:
        app = access()
    except Refused as e:
        if name == "dactyl_bridge_status":
            return {"kill_switch": killed(), "access": "none", "note": str(e)}
        if not killed():
            raise
    if killed() and name != "dactyl_bridge_status":
        return {"error": "bridge kill switch is on (~/.config/dactyl/bridge.OFF)"}
    if name not in {t[0] for t in TOOLS}:
        return {"error": f"unknown tool: {name}"}
    if not may(app, name):
        raise Refused(f"the user lets this app {appaccess.LEVELS[app['allow']]}, and {name} needs more")
    if killed():
        return run_tool(app, name, args)
    HELD["limits"] = limits(app)
    if "terminal" in args:
        if not isinstance(args["terminal"], str) or not args["terminal"].strip():
            return {"error": "terminal must be an address such as t7, or a name"}
        args = {**args, "terminal": reach(app, args["terminal"])}
    result = run_tool(app, name, args)
    still_allowed()
    return result


def run_tool(app, name, args):
    limited = bool(app["sessions"] or app["folders"])

    if name == "dactyl_bridge_status":
        return {
            "kill_switch": killed(), "kill_switch_path": str(KILL),
            "audit": str(AUDIT), "command": CORE, "core": core_json("server", "status", timeout=15),
            "app": app["name"], "access": app["allow"], "sessions": [s["label"] for s in app["sessions"]], "folders": app["folders"],
        }

    if name == "dactyl_prompt_list":
        with Link() as link:
            if "terminal" in args:
                records = [link("terminal.get", {"terminal": args["terminal"]})]
            else:
                records = visible(app, link).values()
            found = agentprompts.waiting(link, records)
        return {"pending": [{k: v for k, v in p.items() if k not in ("yes", "no")} for p in found],
                "note": "only the user can answer these, in Dactyl"}

    if name == "dactyl_approve_prompt":
        return {"error": "only the user can approve or deny a prompt, in Dactyl"}

    if limited and name == "dactyl_list_machines":
        raise Refused("this app is kept to some sessions or folders on this computer")

    if name == "dactyl_list_machines":
        return core_json("machine", "ls")

    if name == "dactyl_list_terminals":
        labels = {k: str(v) for k, v in (args.get("labels") or {}).items()}
        got = ask("terminal.list", {"all": bool(args.get("all")), "labels": labels})
        if "error" in got:
            return got
        rows = [row(t) for t in got["terminals"]]
        if limited:
            with Link() as link:
                seen = visible(app, link)
            return {"terminals": [t for t in rows if t["address"] in seen]}
        out = {"terminals": rows, "hidden_finished": got.get("hidden_finished")}
        if got.get("machines"):
            out["machines"] = [{k: m[k] for k in ("name", "state", "since_ms", "why") if m.get(k) is not None} for m in got["machines"]]
        return out

    if name == "dactyl_get_terminal":
        return core_json("get", "--", args["terminal"])

    if name == "dactyl_read_output":
        code, out, err = core("read", f"--lines={args.get('lines', 50)}", "--", args["terminal"], timeout=30)
        if code != 0:
            return {"error": err.strip() or out.strip() or f"exit {code}"}
        return out

    if name == "dactyl_start_terminal":
        bg = args.get("bg", True)
        got = ask("terminal.run", {**command(args), **place(args), **given(args, "name"), "caller": caller(),
                                   "keep": bool(args.get("keep")), "wait": not bg, "die_with_parent": True},
                  timeout=60 if bg else 200)
        if "error" in got:
            return got
        return {**row(got), **{k: got[k] for k in ("first_message", "wait", "output") if k in got}}

    if name == "dactyl_send_text":
        timeout = args.get("timeout") or 180
        with Link() as link:
            if waits(link, args["terminal"]):
                raise Refused(PERSON)
            rec = link("terminal.get", {"terminal": args["terminal"]})
            status = rec.get("status")
            if not (status["state"] == "working" if status else agentprompts.runs_agent(rec)):
                said = {"terminal": args["terminal"], "text": args["text"], "caller": caller()}
                if args.get("wait"):
                    said.update(wait=True, timeout=timeout)
                try:
                    return link("terminal.send", said, timeout=timeout + 20 if args.get("wait") else 60)
                except CallError as e:
                    if e.kind == "blocked":
                        raise Refused(PERSON)
                    return told(e)
        return send_in_two(args["terminal"], rec, args["text"], args.get("wait"), timeout)

    if name == "dactyl_send_keys":
        return press(args["terminal"], args["keys"])

    if name == "dactyl_wait_terminal":
        timeout = args.get("timeout") or 180
        return ask("terminal.wait", {"terminal": args["terminal"], "timeout": timeout, "caller": caller(), **given(args, "output")},
                   timeout=timeout + 20)

    if name == "dactyl_interrupt":
        try:
            return interrupt(args["terminal"])
        except CallError as e:
            return told(e)

    if name == "dactyl_kill_terminal":
        return core_json("kill", "--", args["terminal"])

    if name == "dactyl_remove_terminal":
        return core_json("rm", "--", args["terminal"])

    if name == "dactyl_keep_terminal":
        return core_json("keep", *([] if args.get("keep", True) else ["--off"]), "--", args["terminal"])

    if name == "dactyl_list_templates":
        return core_json("templates")

    if name == "dactyl_machine_exec":
        if not (args.get("line") or args.get("argv")):
            return {"error": "give argv or line"}
        timeout = args.get("timeout") or 60
        got = ask("machine.exec", {**command(args), **place(args), "timeout": timeout}, timeout=timeout + 20)
        for stream in ("stdout", "stderr"):
            if stream in got:
                got[stream] = base64.b64decode(got[stream]).decode("utf-8", "replace")
        return got

    if name == "dactyl_read_file":
        return ask("file.read", {"path": args["path"], **place(given(args, "on")), **given(args, "offset", "limit")})

    if name == "dactyl_write_file":
        return ask("file.write", {"path": args["path"], **place(given(args, "on")),
                                  "data": base64.b64encode(args["content"].encode()).decode()})

    if name == "dactyl_read_audit":
        rows = [json.loads(x) for log in (AUDIT_OLD, AUDIT) if log.exists() for x in log.read_text().splitlines()]
        if app["allow"] != "full":
            rows = [r for r in rows if r.get("app_id") == app["id"]]
        return {"entries": rows[-int(args.get("limit", 50)):]}

    return {"error": f"unknown tool: {name}"}


# --- stdio JSON-RPC loop ----------------------------------------------------

def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def handle(msg):
    method = msg.get("method")
    rid = msg.get("id")
    if method == "initialize":
        return send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }})
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return send({"jsonrpc": "2.0", "id": rid, "result": {"tools": tool_schemas()}})
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            result = call_tool(name, args)
            is_err = isinstance(result, dict) and "error" in result
            audit(name, args, "error" if is_err else "ok", result["error"] if is_err else None)
            return send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": text(result), "isError": is_err,
            }})
        except Refused as e:
            audit(name, args, "refused", str(e))
            return send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": text({"error": str(e)}), "isError": True,
            }})
        except Exception as e:
            audit(name, args, "exception", str(e))
            return send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": text({"error": str(e)}), "isError": True,
            }})
    if method == "ping":
        return send({"jsonrpc": "2.0", "id": rid, "result": {}})
    if rid is not None:
        return send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}})


def main():
    try:
        appaccess.settle(appaccess.used_before(AUDIT))
    except (OSError, appaccess.AccessError) as e:
        print(f"dactyl-mcp: {e}", file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        try:
            handle(msg)
        except Exception as e:
            if msg.get("id") is not None:
                send({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": str(e)}})


if __name__ == "__main__":
    main()
