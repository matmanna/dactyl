#!/usr/bin/env python3
"""dactyl-mcp: MCP stdio server exposing dactyl-core terminals and agents.

Read+write tools over the local dactyl-core command. DACTYL_CORE names another
one: a path, or `hc` for herdr-core. One connected MCP app gets read+write
access through this server; per-app grants live in the herdr-mobile-compatible
auth path (phase 0/M2b) and the bridge layer, not here.

Safety:
  - kill switch: ~/.config/dactyl/bridge.OFF stops new work
  - audit log: ~/.local/state/dactyl/bridge-audit.jsonl (each call + args + result status,
    and the message of an error). Results, file contents, sent text and pressed keys are left
    out; command lines are kept. At 5 MB it moves to bridge-audit.jsonl.1, replacing the last one
  - approval prompts: `dactyl_prompt` shows a pending prompt; approval requires a
    human/bound reply (stub in v1; never auto-approves)
"""
import base64
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SERVER_NAME = "dactyl-mcp"
SERVER_VERSION = "0.1.0"
PROTOCOL = "2025-06-18"

STATE = Path(os.environ.get("DACTYL_STATE", Path.home() / ".local/state/dactyl"))
AUDIT = STATE / "bridge-audit.jsonl"
AUDIT_OLD = STATE / "bridge-audit.jsonl.1"
AUDIT_MAX = 5_000_000
LEFT_OUT = ("content", "text", "keys")
KILL = Path(os.environ.get("DACTYL_BRIDGE_OFF", Path.home() / ".config/dactyl/bridge.OFF"))


def audit(tool, args, status, error=None):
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
                    "ts": time.time(), "tool": tool, "args": args,
                    "status": status, "error": error and str(error)[:300],
                }, default=str) + "\n")
        finally:
            os.close(lock)
    except OSError:
        pass


def killed():
    return KILL.exists()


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


def core(*args, timeout=60, input_text=None):
    """Run the core's command and return (exit_code, stdout, stderr)."""
    try:
        given = {"stdin": subprocess.DEVNULL} if input_text is None else {"input": input_text}
        p = subprocess.run([CORE, *args], capture_output=True, text=True, timeout=timeout, **given)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"{CORE} not found: install dactyl-core, or set DACTYL_CORE to its path"
    except subprocess.TimeoutExpired:
        return 124, "", f"{CORE} timeout after {timeout}s"


def core_json(*args, timeout=60, input_text=None):
    """The command's JSON, or {"error": ...}. Runs it once: many of these act on a terminal."""
    code, out, err = core(*args[:1], "--json", *args[1:], timeout=timeout, input_text=input_text)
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
    ("dactyl_send_text", "Send text to a terminal, followed by Enter.", {
        "terminal": {"type": "string"},
        "text": {"type": "string"},
        "wait": {"type": "boolean", "description": "Wait for the turn this send started."},
        "timeout": {"type": "integer", "description": "Seconds for wait.", "default": 180},
        "force": {"type": "boolean", "description": "Type even if the program is blocked (may answer its dialog)."},
    }, ["terminal", "text"]),
    ("dactyl_send_keys", "Press named keys in a terminal (enter, esc, tab, up, ctrl+c, alt+x, f5, a...).", {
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
    ("dactyl_prompt_list", "List pending approval prompts (stub; v1 surfaces prompts for a human).", {}, []),
    ("dactyl_approve_prompt", "Approve/deny a pending prompt. Requires a bound signed reply (stub in v1).", {
        "prompt_id": {"type": "string"},
        "approve": {"type": "boolean"},
    }, ["prompt_id", "approve"]),
]


def tool_schemas():
    out = []
    for name, desc, props, required in TOOLS:
        out.append({
            "name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required},
        })
    return out


# --- tool implementations ---------------------------------------------------

def options(args, *names):
    return [f"--{n}={args[n]}" for n in names if args.get(n)]


def command(args):
    return ["sh", "-c", args["line"]] if args.get("line") else list(args.get("argv") or [])


def call_tool(name, args):
    if killed() and name not in ("dactyl_bridge_status",):
        return {"error": "bridge kill switch is on (~/.config/dactyl/bridge.OFF)"}

    if name == "dactyl_bridge_status":
        return {
            "kill_switch": killed(), "kill_switch_path": str(KILL),
            "audit": str(AUDIT), "command": CORE, "core": core_json("server", "status", timeout=15),
            "note": "per-app grants over herdr-mobile transport are M2b; this server is the local read+write path",
        }

    if name == "dactyl_list_machines":
        return core_json("machine", "ls")

    if name == "dactyl_list_terminals":
        a = ["ls"]
        if args.get("all"):
            a.append("--all")
        for k, v in (args.get("labels") or {}).items():
            a.append(f"--label={k}={v}")
        return core_json(*a)

    if name == "dactyl_get_terminal":
        return core_json("get", "--", args["terminal"])

    if name == "dactyl_read_output":
        code, out, err = core("read", f"--lines={args.get('lines', 50)}", "--", args["terminal"], timeout=30)
        if code != 0:
            return {"error": err.strip() or out.strip() or f"exit {code}"}
        return out

    if name == "dactyl_start_terminal":
        a = ["run"]
        if args.get("bg", True):
            a.append("--bg")
        if args.get("keep"):
            a.append("--keep")
        a += options(args, "name", "cwd", "on")
        return core_json(*a, "--", *command(args), timeout=60 if args.get("bg", True) else 200)

    if name == "dactyl_send_text":
        a = ["send"]
        timeout = args.get("timeout") or 180
        if args.get("force"):
            a.append("--force")
        if args.get("wait"):
            a += ["--wait", f"--timeout={timeout}"]
        return core_json(*a, "--", args["terminal"], args["text"], timeout=timeout + 20 if args.get("wait") else 60)

    if name == "dactyl_send_keys":
        return core_json("keys", "--", args["terminal"], *args["keys"])

    if name == "dactyl_wait_terminal":
        timeout = args.get("timeout") or 180
        return core_json("wait", f"--timeout={timeout}", *options(args, "output"), "--", args["terminal"], timeout=timeout + 20)

    if name == "dactyl_interrupt":
        return core_json("interrupt", "--", args["terminal"])

    if name == "dactyl_kill_terminal":
        return core_json("kill", "--", args["terminal"])

    if name == "dactyl_remove_terminal":
        return core_json("rm", "--", args["terminal"])

    if name == "dactyl_keep_terminal":
        return core_json("keep", *([] if args.get("keep", True) else ["--off"]), "--", args["terminal"])

    if name == "dactyl_list_templates":
        return core_json("templates")

    if name == "dactyl_machine_exec":
        argv = command(args)
        if not argv:
            return {"error": "give argv or line"}
        timeout = args.get("timeout") or 60
        code, out, err = core("exec", "--json", *options(args, "on", "cwd"), f"--timeout={timeout}", "--", *argv, timeout=timeout + 20)
        try:
            r = json.loads(out)
            for stream in ("stdout", "stderr"):
                r[stream] = base64.b64decode(r[stream]).decode("utf-8", "replace")
            return r
        except (ValueError, KeyError, TypeError):
            return {"error": err.strip() or out.strip() or f"exit {code}", "code": code}

    if name == "dactyl_read_file":
        return core_json("file", "read", *options(args, "on", "offset", "limit"), "--", args["path"])

    if name == "dactyl_write_file":
        return core_json("file", "write", *options(args, "on"), "--", args["path"], input_text=args["content"])

    if name == "dactyl_read_audit":
        lines = [x for log in (AUDIT_OLD, AUDIT) if log.exists() for x in log.read_text().splitlines()]
        lim = int(args.get("limit", 50))
        return {"entries": [json.loads(x) for x in lines[-lim:]]}

    if name == "dactyl_prompt_list":
        return {"pending": [], "note": "dactyl-core reports status=blocked for agents waiting on input; human approval prompts are surfaced in Dactyl (M2b signed replies)"}

    if name == "dactyl_approve_prompt":
        return {"error": "approval is bound to a human-signed prompt reply; not available via this local MCP path in v1"}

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
