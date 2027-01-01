"""the host behind dactyl-lua"""
import errno
import json
import os
import pwd
import re
import select
import selectors
import signal
import socket
import stat
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)

import blockapi
import clientactions
import coreconn
import keyevent
import pastes
import pluginstore
import rexasks
import rexhosts
import rexkeys
import rexlayers
import rexlayout
import sandbox
import serverinfo
import termstate
import viewstate
from rexlayout import EXTRA_EVENTS
from sandbox import which

TERMINAL = "com.superlogical.terminal"
SHELL = TERMINAL + ".shell"
MAX_TIMERS = 1024
# seconds rex gives an action, and a function bound to a key
LIMITS = {"action": ("DACTYL_LUA_ACTION_LIMIT", 30), "key": ("DACTYL_LUA_KEY_LIMIT", 5)}

SESSION_METHODS = [
    "view", "list_blocks", "list_clients", "describe_block", "new_window", "new_split", "new_block",
    "new_layer", "close_window", "close_layer", "move_block", "swap_blocks", "detach_block", "float_block",
    "zoom_block", "resize_pane", "resize_layer", "set_layer_state", "raise_layer", "lower_layer",
    "move_window", "focus_block", "focus_window", "focus_direction", "focus_next_pane",
    "focus_previous_pane", "focus_next_window", "focus_previous_window", "set_label", "set_window_label",
    "set_block_label", "own_block", "disown_block", "attach", "detach", "help", "list",
    "create", "destroy", "move", "transfer_window", "attach_all", "bootstrap", "open_items",
]

# rex's api methods answered here: what each does and its arguments, for `rex api list` and `describe`
SESSION = {"session_id": "string"}
LAYOUT = {"layout": "object"}
SPLIT = {"direction": "string", "side": "string", "ratio": "number?"}
API = {
    "session.list": ("list the sessions", {}),
    "session.create": ("start a session with the windows given", {"label": "string?", "initial_windows": "array", "focus": "boolean?"}),
    "session.move": ("put a session before another, or last", {**SESSION, "before_session_id": "string?"}),
    "session.destroy": ("end a session and its programs", SESSION),
    "session.view": ("a session's windows, their layout and blocks", SESSION),
    "session.set_label": ("rename a session", {**SESSION, "label": "string"}),
    "session.list_blocks": ("list a session's blocks, those outside a window too", SESSION),
    "session.open_items": ("open files in the block types that claim them",
                           {**SESSION, "items": "array", "index": "number?", "direction": "string?"}),
    "session.list_clients": ("list the window and the connections attached to terminals", SESSION),
    "session.describe_block": ("one block, its place and its methods", {**SESSION, "block_id": "string"}),
    "session.new_window": ("start a layout's blocks in a new window",
                           {**SESSION, **LAYOUT, "window_label": "string?", "focus": "boolean?"}),
    "session.new_split": ("start a layout's blocks beside a block or a split",
                          {**SESSION, **LAYOUT, **SPLIT, "anchor_id": "string?", "window_id": "string?", "focus": "boolean?"}),
    "session.new_block": ("start a block that is in no window, here or on a machine",
                          {**SESSION, "flavor": "string", "options": "object?", "label": "string?", "host": "string?"}),
    "session.close_window": ("end a window's programs", {**SESSION, "window_id": "string?"}),
    "session.move_window": ("put a window before another, or last", {**SESSION, "window_id": "string", "before_window_id": "string?"}),
    "session.set_window_label": ("rename a window", {**SESSION, "window_id": "string", "label": "string"}),
    "session.move_block": ("move a block beside another", {**SESSION, "block_id": "string", "anchor_block_id": "string",
                                                           "direction": "string?", "side": "string?", "ratio": "number?"}),
    "session.swap_blocks": ("swap the places of two blocks", {**SESSION, "block_id": "string", "other_block_id": "string"}),
    "session.detach_block": ("take a block out of its window and keep it running", {**SESSION, "block_id": "string"}),
    "session.set_block_label": ("rename a block", {**SESSION, "block_id": "string", "label": "string"}),
    "session.resize_pane": ("move the border between two blocks", {**SESSION, "before_block_id": "string", "after_block_id": "string",
                                                                   "direction": "string", "ratio": "number"}),
    "session.new_layer": ("start a layout's blocks in a floating layer",
                          {**SESSION, **LAYOUT, "bounds": "array", "window_id": "string?", "focus": "boolean?", "idempotency_key": "string?"}),
    "session.float_block": ("move a block into a floating layer", {**SESSION, "block_id": "string", "bounds": "array"}),
    "session.close_layer": ("end a floating layer's programs", {**SESSION, "layer_id": "string"}),
    "session.resize_layer": ("move or resize a floating layer", {**SESSION, "layer_id": "string", "bounds": "array"}),
    "session.set_layer_state": ("minimize a floating layer, or show it", {**SESSION, "layer_id": "string", "state": "string", "focus": "boolean?"}),
    "session.raise_layer": ("move a floating layer to the front, or above another", {**SESSION, "layer_id": "string", "relative_layer_id": "string?"}),
    "session.lower_layer": ("move a floating layer to the back, or below another", {**SESSION, "layer_id": "string", "relative_layer_id": "string?"}),
    "session.focus_block": ("focus a block in the window", {**SESSION, "block_id": "string"}),
    "session.focus_window": ("show a window", {**SESSION, "window_id": "string"}),
    "session.focus_direction": ("focus the block to one side", {**SESSION, "direction": "string", "wrap": "boolean?"}),
    "session.focus_next_pane": ("focus the next block", {**SESSION, "wrap": "boolean?"}),
    "session.focus_previous_pane": ("focus the block before", {**SESSION, "wrap": "boolean?"}),
    "session.focus_next_window": ("show the next window", {**SESSION, "wrap": "boolean?"}),
    "session.focus_previous_window": ("show the window before", {**SESSION, "wrap": "boolean?"}),
    "session.zoom_block": ("make a block fill its window, or undo it",
                           {**SESSION, "block_id": "string?", "window_id": "string?", "zoom": "boolean?"}),
    "block.method": ("call a block's own method", {**SESSION, "block_id": "string", "method": "string", "args": "object?"}),
    "block.event": ("send a paste or a key to a block", {**SESSION, "block_id": "string", "event": "object"}),
    "block.close": ("end a block, or a window's blocks", {**SESSION, "block_id": "string?", "window_id": "string?"}),
    "block_creator.list": ("list what provides block types, and their methods", {}),
    "session.attach": ("hear a session's events and get its view", SESSION),
    "session.attach_all": ("hear every session's events and list the sessions", {"event_scope": "string"}),
    "session.bootstrap": ("attach_all, the server's status and an attached session in one call",
                          {"event_scope": "string", "preferred_session_id": "string?", "attach_session_ids": "array?"}),
    "session.detach": ("stop hearing a session's events", SESSION),
    "client.action": ("run an action of the configuration file, or a block's method",
                      {"action": "string", "args": "object?", "origin": "string?", **{"session_id": "string?", "block_id": "string?"}}),
    "client.inspect": ("one client and the actions it offers", {"client_id": "string"}),
    "client.keymap": ("the keys and actions of the configuration file", {"actions": "array?"}),
    "client.list": ("list the window and the connections attached to terminals", {"session_id": "string?", "kinds": "array?"}),
    "client.perform": ("run one of the window's actions", {"client_id": "string?", "action": "string", "args": "object?",
                                                           "block_id": "string?", "session_id": "string?", "origin": "string?",
                                                           "timeout_ms": "number?"}),
    "client.reply": ("answer what another script asked with client.perform: a result of any type, or an error", {"call_id": "string", "error": "object?"}),
    "client.set_label": ("the name other scripts find this one by", {"label": "string", "client_id": "string?"}),
    "hosts.list": ("list the machines dactyl-core knows", {}),
    "hosts.put": ("add a machine that dactyl-core reaches over ssh", {"host": "object"}),
    "hosts.remove": ("forget a machine", {"id": "string"}),
    "server.config_reload": ("read the configuration file again", {}),
    "server.plugin_restart": ("start a plugin again", {"name": "string"}),
    "server.status": ("the running server and its plugins", {}),
    "server.version": ("the rex version and api revision whose calls are answered", {}),
    "server.whoami": ("the user this connection is", {}),
}


def args_schema(args):
    """name -> type, with ? on an optional one, as a json schema. a session_id may always be left out"""
    out = {"type": "object", "properties": {k: {"type": v.rstrip("?")} for k, v in args.items()}}
    need = sorted(k for k, v in args.items() if not v.endswith("?") and k != "session_id")
    return {**out, **({"required": need} if need else {})}


TERMINAL_METHODS = [
    "format", "process", "pwd", "title", "size", "write", "input", "reset", "clear", "resize", "set_theme",
    "program_status", "program_resume_records", "list_dir", "ports", "modes", "input_mode",
    "clipboard_read", "blob_read", "upload_begin", "download_begin",
]

# the arguments programs look for before they use one
METHOD_SCHEMAS = {name: {"input_schema": {"type": "object", "properties": {k: {"type": v} for k, v in fields.items()}}}
                  for name, fields in {
                      "format": {"format": "string", "trim": "boolean", "unwrap": "boolean", "area": "object", "max_bytes": "integer"},
                      "blob_read": {"id": "integer", "offset": "integer", "max_bytes": "integer"},
                      "write": {"data": "string"}, "input": {"parts": "array"}}.items()}

EXTRA_BY_NAME = {name: kind for kind, (name, _) in EXTRA_EVENTS.items()}
EXTRA_BY_NAME.update(pwd_changed="pwd", client_connected="client", client_disconnected="client",
                     client_joined="client", client_left="client")


STATUS = {"bad_request": 400, "not_supported": 400, "not_found": 404, "session_not_found": 404, "method_not_found": 404, "conflict": 409,
          "client_unavailable": 503, "timeout": 504}


def coded(text):
    """an error with the ending scripts look for in rex's messages"""
    code = text.partition(":")[0]
    # a wait that ran out says only timeout, in rex too
    return "%s (status=%d code=%s)" % (text, STATUS[code], code) if code in STATUS and text != "timeout" else text


def flavor_of(t):
    """a block's type, read from the command line it was started with"""
    argv = t.get("argv") or []
    for program, word, flavor in zip(argv[:4], argv[1:], argv[2:]):
        if word == "run" and os.path.basename(program) in ("plugins.py", "dactyl-block") and "/" not in flavor and not flavor.endswith(".lua"):
            return flavor
    return SHELL


def of_blocks(name):
    """is this event one that a plugin's block emits"""
    return name == "block_event" or "." in name and not name.startswith(("terminal.", "dactyl.", TERMINAL + "."))


def extra_kinds(names):
    """the extra notifications these event names need. clipboard only when a handler names it"""
    kinds = set()
    for name in names:
        if name == "block_event":
            kinds.update(set(EXTRA_EVENTS) - {"clipboard"} | {"pwd"})
        elif name.startswith("dactyl."):
            kinds.update({name[7:]} & (set(EXTRA_EVENTS) | {"pwd", "client"}))
        else:
            short = name.removeprefix("terminal.").removeprefix(TERMINAL + ".")
            kinds.update({EXTRA_BY_NAME[short]} if short in EXTRA_BY_NAME else ())
    return kinds


# sessions with no window yet, and how long one is kept
WAITING, WAIT_FOR_WINDOW = "rex-sessions", 600

WINDOW_ONLY = {
    "focus_block", "zoom_block", "focus_direction", "focus_next_window", "focus_previous_window",
    "focus_window", "focus_next_pane", "focus_previous_pane",
}

CLIENT_ACTIONS = {
    "client.tab.new": ("tab.new", {}),
    "client.tab.close": ("tab.close", {}),
    "client.tab.rename": ("tab.rename", {"name": "name"}),
    "client.tab.next": ("tab.next", {}),
    "client.tab.previous": ("tab.prev", {}),
    "client.tab.goto": ("tab.select", {"index": "index"}),
    "client.tab.move.backward": ("tab.move", {"=by": -1}),
    "client.tab.move.forward": ("tab.move", {"=by": 1}),
    "client.tab.unread": ("dactyl-topbar.unread", {}),
    "client.sidebar.toggle": ("layout.toggle", {"=id": "sidebar"}),
    "pane.split": ("pane.split", {"direction": "direction"}),
    "pane.split.right": ("pane.split", {"=direction": "right"}),
    "pane.split.down": ("pane.split", {"=direction": "down"}),
    "pane.split.left": ("dactyl-topbar.split_left", {}),
    "pane.split.up": ("dactyl-topbar.split_up", {}),
    "pane.split.auto": ("dactyl-topbar.split_auto", {}),
    "pane.focus": ("pane.go", {"direction": "direction"}),
    "pane.focus.left": ("pane.go", {"=direction": "left"}),
    "pane.focus.right": ("pane.go", {"=direction": "right"}),
    "pane.focus.up": ("pane.go", {"=direction": "up"}),
    "pane.focus.down": ("pane.go", {"=direction": "down"}),
    "pane.focus_next": ("dactyl-topbar.pane_next", {}),
    "pane.focus_previous": ("dactyl-topbar.pane_prev", {}),
    "pane.go_to_directory": ("dactyl-topbar.go_dir", {}),
    "pane.go_to": ("dactyl-topbar.go", {}),
    "pane.insert_path": ("dactyl-topbar.insert_path", {}),
    "pane.move": ("pane.swap", {"direction": "direction"}),
    "pane.move.left": ("pane.swap", {"=direction": "left"}),
    "pane.move.right": ("pane.swap", {"=direction": "right"}),
    "pane.move.up": ("pane.swap", {"=direction": "up"}),
    "pane.move.down": ("pane.swap", {"=direction": "down"}),
    "pane.zoom": ("pane.zoom", {}),
    "pane.close": ("pane.close", {}),
    "pane.resize": ("pane.resize", {"direction": "direction", "amount": "px"}),
    "pane.rename": ("pane.rename", {"name": "name"}),
    "pane.paste": ("terminal.paste", {}),
    "pane.copy": ("terminal.copy", {}),
    "pane.select_all": ("terminal.select_all", {}),
    "pane.send_key": ("terminal.send_key", {"key": "keys"}),
    "client.scroll.lines": ("terminal.scroll", {"count": "lines"}),
    "client.scroll.pages": ("terminal.scroll", {"count": "pages"}),
    "client.scroll.page_up": ("terminal.scroll", {"=pages": -1}),
    "client.scroll.page_down": ("terminal.scroll", {"=pages": 1}),
    "client.scroll.top": ("terminal.scroll", {"=to": "top"}),
    "client.scroll.bottom": ("terminal.scroll", {"=to": "bottom"}),
    "client.find.open": ("terminal.search", {}),
    "client.font.increase": ("app.zoom_in", {}),
    "client.font.decrease": ("app.zoom_out", {}),
    "client.font.reset": ("app.zoom_reset", {}),
    "client.palette.toggle": ("mod.open", {"=name": "dactyl-palette"}),
    "client.settings": ("app.settings", {"section": "section"}),
    "client.theme.change": ("app.theme", {"name": "name"}),
    "client.update.check": ("app.check_updates", {}),
    "client.window.close": ("window.close", {}),
    "client.window.fullscreen.toggle": ("dactyl-topbar.fullscreen", {}),
    "client.close": ("dactyl-topbar.close", {}),
    "client.toolbar.reveal": ("dactyl-topbar.reveal_bar", {}),
    "client.pane_header.reveal": ("dactyl-topbar.reveal_headers", {}),
    "client.navigate.back": ("dactyl-topbar.back", {}),
    "client.navigate.forward": ("dactyl-topbar.forward", {}),
    "client.notice.dismiss": ("dactyl-toast.dismiss", {}),
    "client.diagnostics": ("dactyl-topbar.diagnostics", {}),
    "client.key_hints.show": ("mod.open", {"=name": "dactyl-shortcuts"}),
    "client.host.switch": ("mod.open", {"=name": "dactyl-device-switcher"}),
    "client.block.reveal": ("pane.focus", {"block_id": "terminal"}),
    "pane.float": ("dactyl-topbar.float", {}),
    "pane.minimize_floating": ("dactyl-topbar.float_min", {}),
    "pane.minimize_all_floating": ("dactyl-topbar.float_min_all", {}),
    "pane.copy_mode.enter": ("mod.open", {"=name": "dactyl-copy-mode"}),
    "session.undo_close": ("dactyl-topbar.undo_close", {}),
    "session.switch": ("mod.open", {"=name": "dactyl-palette"}),
    "session.new": ("space.new", {"name": "name"}),
    "session.new.on_host": ("dactyl-topbar.host", {}),
    "session.refresh": ("dactyl-topbar.refresh", {}),
    "session.next": ("space.next", {}),
    "session.previous": ("space.prev", {}),
    "session.select": ("space.select", {"index": "index"}),
    "session.rename": ("space.rename", {"name": "name"}),
    "session.close": ("space.close", {}),
}

WHERE = {("horizontal", "after"): "right", ("horizontal", "before"): "left",
         ("vertical", "after"): "below", ("vertical", "before"): "above"}

# on the blocks of a session that is being destroyed, for block_closed to say so
CLOSING = "rex.closing"

CONTROL_KEYS = {"\r": "enter", "\n": "enter", "\t": "tab", "\x1b": "esc", "\x7f": "backspace", " ": "space"}


def die(text, code=1):
    sys.stderr.write("Error: " + text + "\n")
    sys.exit(code)


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def scripts_dir():
    return os.environ.get("DACTYL_LUA_SCRIPTS") or os.path.join(config_home(), "dactyl", "scripts")


def config_file():
    for name in ("DACTYL_LUA_CONFIG", "REX_CONFIG"):
        if os.environ.get(name):
            return os.environ[name]
    for folder in ("dactyl", "rex"):
        path = os.path.join(config_home(), folder, "init.lua")
        if os.path.isfile(path):
            return path
    return pluginstore.stub()


def add_managed(boot):
    """the plugins of dactyl's own manager are loaded with the user's file, and with no other"""
    own = config_file()
    if boot.get("config") and own and os.path.abspath(boot["config"]) == os.path.abspath(own):
        boot["managed"] = pluginstore.enabled()


def has_lua():
    return bool(os.environ.get("DACTYL_LUA_BIN") or any(which(name) for name in ("luajit", "lua5.1", "lua51", "lua")))


def find_lua():
    chosen = os.environ.get("DACTYL_LUA_BIN")
    if chosen:
        return chosen
    for name in ("luajit", "lua5.1", "lua51"):
        path = which(name)
        if path:
            return path
    path = which("lua")
    if path:
        sys.stderr.write("dactyl-lua: no luajit or lua5.1 found, using " + path + " (rex scripts are written for lua 5.1)\n")
        return path
    die("dactyl-lua needs luajit or lua 5.1 on PATH (or DACTYL_LUA_BIN)", 127)


def find_dcore():
    chosen = os.environ.get("DACTYL_LUA_DCORE")
    if chosen:
        return chosen
    return which("dcore") or os.path.expanduser("~/.local/bin/dcore")


def typed(text):
    if text == "true":
        return True
    if text == "false":
        return False
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?", text):
        return float(text)
    return text


def duration(text, name="--for"):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s|m|h)?", text)
    if not m:
        die(name + " takes a duration such as 30s, 10m or 1h")
    return float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600, None: 1}[m.group(2)]


class Failure(Exception):
    def __init__(self, text, raise_in_lua=False):
        super().__init__(text)
        self.raise_in_lua = raise_in_lua


class Conn:
    # seconds a script waits for one answer, None for as long as it takes
    limit = None

    def __init__(self, dcore):
        self.next_id = 0
        self.buf = b""
        # a chosen dcore is always asked. without one the core can be running with no dcore on PATH
        self.proc = None if os.environ.get("DACTYL_LUA_DCORE") else coreconn.direct()
        if self.proc:
            return
        try:
            self.proc = subprocess.Popen([dcore, "connect"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        except OSError as e:
            die("cannot start " + dcore + ": " + str(e))

    def send(self, method, params):
        self.next_id += 1
        line = json.dumps({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        self.proc.stdin.write(line.encode() + b"\n")
        self.proc.stdin.flush()
        return self.next_id

    def call(self, method, params=None):
        try:
            want = self.send(method, params or {})
            end = time.monotonic() + self.limit if self.limit else None
            while True:
                if end and not select.select([self.proc.stdout], [], [], max(0, end - time.monotonic()))[0]:
                    raise Failure("timeout: dactyl-core did not answer within %g s" % self.limit)
                line = self.proc.stdout.readline()
                if not line:
                    raise Failure("dactyl-core closed the connection")
                msg = json.loads(line)
                if msg.get("id") == want:
                    break
        except ConnectionError:
            raise Failure("dactyl-core closed the connection")
        if "error" in msg:
            failed = Failure(msg["error"].get("message", "the call failed"))
            failed.kind = (msg["error"].get("data") or {}).get("kind")
            raise failed
        return rexlayout.settle(msg.get("result"))

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.terminate()
        except OSError:
            pass


class Proc:
    def __init__(self, popen, opts):
        self.popen = popen
        self.out = []
        self.err = []
        self.cb = {"stdout": None, "stderr": None}
        self.detach = bool(opts.get("detach"))
        self.deadline = None
        self.kill_at = None
        self.timed_out = self.killed = False
        self.group = popen.pid if self.detach else os.getpgrp()
        self.open = 0

    def result(self):
        code = self.popen.returncode
        sig = None
        if code is not None and code < 0:
            try:
                sig = signal.Signals(-code).name
            except ValueError:
                sig = str(-code)
            code = -1
        return {
            "code": code, "signal": sig, "stdout": "".join(self.out), "stderr": "".join(self.err),
            "timed_out": self.timed_out, "ok": code == 0 and not self.timed_out,
        }


class Host(rexasks.Asks, rexlayers.Layers):
    failure = Failure
    machine = None

    def __init__(self, opts):
        self.opts = opts
        # the rex command makes calls on a host that never runs a script
        self.boot = {}
        self.dcore = find_dcore()
        self.core_conn = None
        self._features = None
        self.sel = selectors.DefaultSelector()
        self._sid = None
        self.pending = False
        self.new_label = None
        self.events = []
        self.seq = 0
        self.handlers = set()
        self.timers = {}
        self.procs = {}
        self.next_proc = 0
        self.cbq = []
        self.terms = {}
        self.revision = 0
        self.events_conn = None
        self.plugin_changes = None
        self.block_events = None
        self.extra_conns = []
        self.extra_kinds = set()
        self.core_gone = False
        self.lua = None
        self.lua_buf = b""
        self.lua_w = None
        self.deadline = time.monotonic() + opts["for"] if opts.get("for") else None
        self.window = bool(opts.get("window"))
        self.herdr_app = os.environ.get("DACTYL_LUA_HERDR_APP") or "herdr-app"
        self.attached, self.detached, self.scope = set(), set(), None
        self.host_ids = {}
        self.generations = {}
        self.blobs, self.window_watch, self.remotes = termstate.Blobs(), viewstate.Watch(self), {}
        self.copies, self.port_lists, self.script = termstate.Blobs(), None, None

    @property
    def core(self):
        if not self.core_conn:
            self.core_conn = Conn(self.dcore)
        return self.core_conn

    @property
    def features(self):
        if self._features is None:
            self._features = (self.core.call("hello") or {}).get("features") or []
        return self._features

    def need_feature(self, feature, what):
        if feature not in self.features:
            raise Failure(what + " needs a newer dactyl-core than the one running")

    def subscribe(self, names=()):
        if "client_perform_requested" in names:
            self.as_client()
        if self.plugin_changes is None and {"plugins_changed", "block_creators_changed"} & set(names):
            import plugins
            self.plugin_changes = plugins.changes()
        self.subscribe_core()
        # after it, so that it starts from the terminals there are
        self.window_watch.want(names)
        if any(map(of_blocks, names)):
            self.hear_blocks()
        kinds = extra_kinds(names) - self.extra_kinds
        if not kinds or "extra_events" not in self.features:
            return
        self.extra_kinds |= kinds
        conn = Conn(self.dcore)
        conn.ready = False
        conn.send("events.subscribe", {"extras": sorted(kinds)})
        fd = conn.proc.stdout.fileno()
        os.set_blocking(fd, False)
        self.extra_conns.append(conn)
        self.sel.register(fd, selectors.EVENT_READ, lambda: self.on_extra_bytes(conn))
        end = time.monotonic() + 5
        while not conn.ready and time.monotonic() < end and not self.core_gone:
            self.pump(0.2)

    def hear_blocks(self):
        if self.block_events is None and not self.machine:
            self.block_events = blockapi.Listener()
            self.sel.register(self.block_events, selectors.EVENT_READ, self.on_block_events)
            self.on_block_events()

    def on_block_events(self):
        import plugins
        for block, name, payload in self.block_events.heard():
            addr = block["block_id"].partition(":")[2]
            known = self.terms.get(addr)
            if known is None:
                try:
                    known = self.core.call("terminal.get", {"terminal": addr})
                except Failure:
                    known = {}
            self.emit(name, payload, addr, self.space_of(known), creator=plugins.creator_of(block["flavor"])[0])

    def messages(self, conn):
        fd = conn.proc.stdout.fileno()
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            return
        except ConnectionError:
            data = b""
        if not data:
            self.sel.unregister(fd)
            self.core_gone = True
            return
        conn.buf += data
        while b"\n" in conn.buf:
            line, conn.buf = conn.buf.split(b"\n", 1)
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            yield msg

    def on_extra_bytes(self, conn):
        for msg in self.messages(conn):
            if "result" in msg:
                conn.ready = True
            elif msg.get("method") == "extra":
                self.on_core_extra(msg["params"])

    def subscribe_core(self):
        if self.events_conn:
            return
        self.events_conn = Conn(self.dcore)
        self.events_conn.send("events.subscribe", {})
        fd = self.events_conn.proc.stdout.fileno()
        os.set_blocking(fd, False)
        self.sel.register(fd, selectors.EVENT_READ, self.on_core_bytes)
        end = time.monotonic() + 5
        while not self.terms.get("\0ready") and time.monotonic() < end and not self.core_gone:
            self.pump(0.2)

    def on_core_bytes(self):
        for msg in self.messages(self.events_conn):
            if "result" in msg and isinstance(msg["result"], dict) and "terminals" in msg["result"]:
                for t in rexlayout.settle(msg["result"])["terminals"]:
                    self.terms[t["address"]] = t
                self.terms["\0ready"] = True
            elif msg.get("method") == "event":
                self.on_core_event(msg["params"])

    def emit(self, name, payload, block_id=None, space=None, server=False, creator=TERMINAL):
        # a script hears its own session unless --all, and terminals that belong to none
        if space and not server and not self.hears(space, block_id is not None):
            return
        self.seq += 1
        ev = dict(payload) if isinstance(payload, dict) else {}
        sid = "session:" + (space or self.home_session())
        ev["session_id"] = sid
        ev["payload"] = payload
        ctx = {"session_id": sid, "origin": "event"}
        if name.startswith("client_"):
            ctx["client_id"] = payload.get("client_id") or (payload.get("client") or {}).get("client_id")
        if block_id is None:
            ev["type"] = name
            names = [name]
        else:
            block_id = "block:" + block_id
            ev.update({"type": "block_event", "block_id": block_id, "creator_name": creator, "name": name})
            ctx["block_id"] = block_id
            names = [creator + "." + name, "block_event"] + (["terminal." + name] if creator == TERMINAL else [])
        self.events.append({"seq": self.seq, "names": names, "ev": ev, "ctx": ctx})
        if len(self.events) > 4096:
            del self.events[:1024]

    def hears(self, space, block_event=False):
        if self.opts.get("all") or self.pending or self.scope == "all" or space in self.attached:
            return True
        if self.scope == "session" and not block_event:
            return True
        return space == self.home_session() and space not in self.detached

    def members(self, key, value):
        return [a for a, t in self.terms.items() if isinstance(t, dict) and (t.get("labels") or {}).get(key) == value]

    def view_changed(self, space):
        if space:
            self.revision += 1
            self.emit("session_view_changed", {"revision": self.revision}, space=space)

    def space_of(self, t):
        labels = t.get("labels") or {}
        return labels.get("herdr.space") or labels.get(rexlayout.L_DETACHED)

    def placed_in(self, labels):
        """announce the session and window a block's new labels put it in"""
        space, tab = labels.get("herdr.space"), labels.get("herdr.tab")
        if space and len(self.members("herdr.space", space)) == 1:
            self.emit("session_created", {"session": {"session_id": "session:" + space,
                                                      "label": labels.get("rex.session") or ""}},
                      space=space, server=True)
        if tab and len(self.members("herdr.tab", tab)) == 1:
            self.emit("window_created", {"window_id": "window:" + tab, "label": window_label(labels)}, space=space)

    def left(self, labels):
        space, tab = labels.get("herdr.space"), labels.get("herdr.tab")
        if tab and not self.members("herdr.tab", tab):
            self.emit("window_closed", {"window_id": "window:" + tab}, space=space)
        if space and not self.members("herdr.space", space):
            self.emit("session_destroyed", {"session_id": "session:" + space}, space=space, server=True)

    def on_core_event(self, p):
        kind, addr, data = p.get("type"), p.get("terminal"), p.get("data") or {}
        known = self.terms.get(addr) if addr else None
        space = self.space_of(data if kind == "created" else known or {})
        raw = dict(data) if isinstance(data, dict) else {"data": data}
        if addr:
            raw["terminal"] = addr
        self.seq += 1
        ctx = {"session_id": "session:" + (space or self.home_session()), "origin": "event"}
        if addr:
            ctx["block_id"] = "block:" + addr
        self.events.append({"seq": self.seq, "names": ["dactyl." + str(kind)], "ev": raw, "ctx": ctx})
        if not addr:
            return
        if kind == "created":
            data = self.terms[addr] = rexlayout.settled(data)
            labels = data.get("labels") or {}
            self.placed_in(labels)
            self.emit("block_created", self.block_fields(data), space=space)
            self.view_changed(space)
            return
        if known is None:
            known = self.terms[addr] = {"address": addr, "labels": {}}
        if kind == "finished" and known.get("state") == "finished" and rexlayout.L_ENDED in (known.get("labels") or {}):
            # what kept its last screen was closed: its program had ended before
            known["reason"] = data.get("reason")
        elif kind == "finished":
            known.update(data)
            known["state"] = "finished"
            code = data.get("exit_code")
            payload = {"exit_code": -1 if code is None else code}
            if payload["exit_code"] != 0:
                payload["error"] = "signal " + str(data.get("signal")) if data.get("signal") else "exit status " + str(code)
            self.emit("child_exited", payload, addr, space)
        elif kind == "removed":
            fields = self.block_fields(known)
            ended = known.get("rm") and known.get("reason") != "killed"
            fields["reason"] = "session" if (known.get("labels") or {}).get(CLOSING) else "exit" if ended else "request"
            del self.terms[addr]
            self.emit("block_closed", fields, space=space)
            self.left(known.get("labels") or {})
            self.view_changed(space)
        elif kind == "title":
            known["title"] = data.get("title")
            self.emit("title_changed", self.owned(known, {"title": data.get("title")}), addr, space)
        elif kind == "foreground" and known.get("state") != "finished":
            before = (known.get("foreground") or {}).get("cwd") or known.get("cwd")
            known["foreground"] = data
            self.generations[addr] = self.generations.get(addr, 0) + 1
            payload = {"generation": self.generations[addr], "ancestors": termstate.line_of(known) or []}
            fg = termstate.foreground(known)
            if fg:
                payload["foreground"] = fg
            self.emit("process_changed", payload, addr, space)
            if data.get("cwd") and data["cwd"] != before:
                self.emit("pwd_changed", self.owned(known, {"pwd": "file://" + socket.gethostname() + data["cwd"]}), addr, space)
        elif kind == "size":
            known.update(data)
            self.emit("size_changed", {"columns": data.get("cols"), "rows": data.get("rows")}, addr, space)
        elif kind == "status":
            before = {k: known.get(k) for k in ("status", "records")}
            known["records"] = {}
            known.update(data)
            for ident, record in termstate.changed(before, known):
                self.emit("program_status_changed", {"id": ident, "record": record, "reason": "report"}, addr, space)
        elif kind == "labels":
            old = known.get("labels") or {}
            new = data.get("labels") or {}
            known["labels"] = new
            space = self.space_of(known)
            sid, tab = new.get("herdr.space"), new.get("herdr.tab")
            if old.get("herdr.tab") != tab or old.get("herdr.space") != sid:
                self.placed_in({k: v for k, v in new.items()
                                if k != "herdr.space" or old.get(k) != v} if sid == old.get("herdr.space") else new)
                self.left({k: v for k, v in old.items() if k in ("herdr.tab", "herdr.space")})
            elif tab and window_label(old) != window_label(new) and addr == min(self.members("herdr.tab", tab)):
                self.emit("window_label_changed", {"window_id": "window:" + tab, "label": window_label(new)}, space=space)
            if sid and old.get("rex.session") != new.get("rex.session") and old.get("herdr.space") == sid \
                    and addr == min(self.members("herdr.space", sid)):
                self.emit("session_label_changed", {"label": new.get("rex.session") or ""}, space=space)
            now = rexhosts.of(known)
            if now and old.get(rexhosts.L_STATE) != new.get(rexhosts.L_STATE):
                self.emit("block_availability_changed", {**self.block_fields(known), "availability": now[1]}, space=space)
            self.view_changed(space)
            code = rexlayout.ended(known)
            if code is not None:
                self.on_core_event({"type": "finished", "terminal": addr, "data": {"exit_code": code, "signal": None}})

    def on_core_extra(self, p):
        kind, addr, data = p.get("type"), p.get("terminal"), p.get("data") or {}
        known = self.terms.get(addr) if addr else None
        if addr and known is None:
            # this connection can run ahead of the one that announces new terminals
            try:
                known = self.core.call("terminal.get", {"terminal": addr})
            except Failure:
                pass
        space = self.space_of(known or {})
        self.seq += 1
        session = "session:" + (space or self.home_session())
        raw = dict(data, terminal=addr) if addr else dict(data)
        self.events.append({"seq": self.seq, "names": ["dactyl." + str(kind)], "ev": raw,
                            "ctx": {"session_id": session, "origin": "event"}})
        if kind == "client":
            ident = "client:" + str(data.get("client"))
            attached = data.get("change") == "attached"
            if attached and data.get("new"):
                self.emit("client_joined", {"client": {"client_id": ident,
                                                       "info": {"kind": "cli", "name": "attached"}}}, server=True)
            if addr:
                self.emit("client_connected" if attached else "client_disconnected", {"client_id": ident},
                          space=space)
            if not attached and data.get("gone"):
                self.emit("client_left", {"client_id": ident}, server=True)
        elif addr and kind == "pwd":
            if known is not None and known.get("osc7") != data.get("pwd"):
                known["osc7"] = data.get("pwd")
                self.emit("pwd_changed", {"pwd": data.get("pwd")}, addr, space)
        elif addr and kind in EXTRA_EVENTS:
            name, fields = EXTRA_EVENTS[kind]
            payload = {k: data[k] for k in fields if data.get(k) is not None}
            if kind == "clipboard" and isinstance(payload.get("text"), str):
                payload["id"] = self.copies.keep(addr, payload["text"])
            self.emit(name, payload, addr, space)

    def block_fields(self, t):
        labels = t.get("labels") or {}
        flavor, creator = flavor_of(t), TERMINAL
        if flavor != SHELL:
            import plugins
            creator = plugins.creator_of(flavor)[0]
        return {
            "block_id": "block:" + str(t.get("address")), "creator_name": creator, "flavor": flavor,
            "label": labels.get("rex.label") or t.get("name") or "shell", **self.host_of(t),
        }

    def host_of(self, t):
        """the host field of a block on another machine"""
        bridged = rexhosts.of(t)
        if bridged:
            return {"host": bridged[0]}
        label, _, there = str(t.get("address")).partition("/")
        if not there:
            return {}
        if label not in self.host_ids:
            self.host_ids = {h["label"]: h["id"] for h in rexhosts.listed(self.core.call)}
        return {"host": self.host_ids.get(label, label)}

    def owned(self, t, payload):
        holder = termstate.owner(t)
        return {**payload, "owner": holder} if holder else payload

    def plugin_events(self):
        import plugins
        found = plugins.changes()
        for name, number in found.items():
            if number != self.plugin_changes[name]:
                self.emit(name, {"generation": number}, server=True)
        self.plugin_changes = found

    limit = None

    def check_limit(self):
        if self.limit and time.monotonic() >= self.limit[0]:
            sys.stdout.flush()
            sys.stderr.write("Error: " + self.limit[1] + "\n")
            sys.stderr.flush()
            self.lua.kill()
            self.shutdown(1)

    def op_limit(self, req):
        kind = req.get("kind")
        if not kind:
            self.check_limit()
            self.limit = None
            return
        variable, seconds = LIMITS[kind]
        seconds = float(os.environ.get(variable) or seconds)
        name = ("action " if kind == "action" else "the function bound to ") + str(req.get("what"))
        self.limit = (time.monotonic() + seconds, "timeout: %s ran longer than %g s" % (name, seconds))

    def op_time_left(self, req):
        return max(0.0, self.limit[0] - time.monotonic()) if self.limit else None

    def op_check_args(self, req):
        return blockapi.mismatch(req.get("args") or {}, req.get("schema"), empty=True)

    def pump(self, timeout):
        if self.plugin_changes is not None:
            self.plugin_events()
            timeout = 0.25 if timeout is None else min(timeout, 0.25)
        if self.block_events:
            self.on_block_events()
            timeout = self.block_events.RESCAN if timeout is None else min(timeout, self.block_events.RESCAN)
        if self.window_watch.on:
            self.window_watch.poll()
            timeout = 0.25 if timeout is None else min(timeout, 0.25)
        now = time.monotonic()
        if self.limit:
            left = max(0.0, self.limit[0] - now)
            timeout = left if timeout is None else min(timeout, left)
        for p in self.procs.values():
            for at in (p.deadline, p.kill_at):
                if at is not None and (p.popen.returncode is None or p.open):
                    left = max(0.0, at - now)
                    timeout = left if timeout is None else min(timeout, left)
        for key, _ in self.sel.select(timeout):
            key.data()
        self.check_limit()
        now = time.monotonic()
        for p in self.procs.values():
            exited = p.popen.poll() is not None
            if exited and not p.open:
                continue
            if p.deadline is not None and now >= p.deadline:
                left = sandbox.holders([p])
                # it ended in time and only the reading is late
                if exited and not left and self.unread(p):
                    continue
                p.deadline = None
                p.timed_out = True
                p.kill_at = now + 2
                sandbox.signal_holders(left, signal.SIGTERM)
                self.signal_proc(p, signal.SIGTERM)
                if exited and not any(ours for _, ours in left):
                    self.drop_output(p)
            elif p.kill_at is not None and now >= p.kill_at:
                if p.killed:
                    p.kill_at = None
                    self.drop_output(p)
                else:
                    p.killed, p.kill_at = True, now + 1
                    sandbox.signal_holders(sandbox.holders([p]), signal.SIGKILL)
                    self.signal_proc(p, signal.SIGKILL)

    def unread(self, p):
        pipes = [f for f in (p.popen.stdout, p.popen.stderr) if f and not f.closed]
        return bool(select.select(pipes, [], [], 0)[0])

    def drop_output(self, p):
        for pipe in (p.popen.stdout, p.popen.stderr):
            if pipe and not pipe.closed:
                self.sel.unregister(pipe.fileno())
                pipe.close()
                p.open -= 1

    def signal_proc(self, p, sig):
        try:
            p.popen.send_signal(sig)
        except OSError:
            pass

    def on_lua_bytes(self):
        data = os.read(self.lua_r, 65536)
        if not data:
            self.shutdown(self.box.ended(self, self.lua.wait()) if self.lua else 1)
        self.lua_buf += data

    def read_request(self):
        self.box.listen(self)
        line, self.lua_buf = self.lua_buf.split(b"\n", 1)
        request = json.loads(line.decode("utf-8", "replace"))
        self.box.count(self, request)
        return request

    def write_lua(self, msg):
        try:
            os.write(self.lua_w, json.dumps(msg).encode() + b"\n")
        except OSError:
            self.shutdown(1)

    def flush_cbs(self):
        while self.cbq:
            cb, data = self.cbq.pop(0)
            self.write_lua({"cb": cb, "data": data})
            self.serve(until="cb_done")

    def serve(self, until=None):
        while True:
            req = self.read_request()
            op = req.get("op")
            if op == until:
                return
            try:
                value = getattr(self, "op_" + op)(req)
                self.flush_cbs()
                self.write_lua({"ok": True, "v": value})
            except Failure as e:
                self.write_lua({"ok": False, "err": coded(str(e)), "raise": e.raise_in_lua})

    def shutdown(self, code):
        if self.script:
            self.script.close()
        sandbox.stop_commands(self.procs.values())
        sandbox.keep_reading(self.procs.values())
        if self.lua and self.lua.poll() is None:
            try:
                os.close(self.lua_w)
            except OSError:
                pass
            try:
                self.lua.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.lua.terminate()
        if self.core_conn:
            self.core_conn.close()
        if self.events_conn:
            self.events_conn.close()
        for conn in self.extra_conns:
            conn.close()
        sys.stdout.flush()
        os._exit(code)

    def run(self, boot):
        add_managed(boot)
        self.boot = boot
        self.box = sandbox.Box(boot)
        interpreter = find_lua()
        # closing a block's pane hangs up its process group. lua has to live through that to run close
        held = signal.signal(signal.SIGHUP, signal.SIG_IGN) if boot.get("kind") == "block" else None
        try:
            self.lua, self.lua_r, self.lua_w = self.box.start(interpreter, os.path.join(HERE, "rex.lua"))
        except (OSError, subprocess.SubprocessError) as e:
            die("cannot start " + interpreter + ": " + (getattr(e, "strerror", None) or str(e)), 127)
        if held is not None:
            signal.signal(signal.SIGHUP, held)
        self.sel.register(self.lua_r, selectors.EVENT_READ, self.on_lua_bytes)
        try:
            if boot.get("kind") not in ("report", "block"):
                self.subscribe()
            self.serve()
        except KeyboardInterrupt:
            self.shutdown(130)
        except BaseException:
            # a lua loop would outlive this process
            self.lua.kill()
            raise

    def op_init(self, req):
        return self.boot

    def op_done(self, req):
        self.shutdown(int(req.get("code") or 0))

    op_stop = op_done

    def op_scope_end(self, req):
        sandbox.stop_commands(self.procs.values())

    def op_report(self, req):
        summary = req.get("summary") or {}
        summary["issues"] = list(summary.get("issues") or []) + [
            {"level": "warning", "at": b.get("source") or "?", "managed": b.get("managed"),
             "text": "rex.bind: %s does nothing, dactyl has no action %s" % ((b["mode"] + "/" if b.get("mode") else "") + b["key"], b["action"])}
            for b in rexkeys.lacking(summary, window_command)]
        self.opts["on_report"](summary)

    def op_on(self, req):
        self.subscribe([req["event"]])
        self.handlers.add(req["event"])

    def op_sleep(self, req):
        end = time.monotonic() + float(req.get("seconds") or 0)
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            self.pump(left)
            self.flush_cbs()

    def match(self, e, name, fields):
        if name not in e["names"]:
            return False
        for k, v in (fields or {}).items():
            if e["ev"].get(k) != v:
                return False
        return True

    def op_wait(self, req):
        self.subscribe([req["event"]])
        timeout = req.get("timeout")
        end = time.monotonic() + float(timeout) if timeout is not None else None
        after = req.get("after") or 0
        while True:
            for e in self.events:
                if e["seq"] > after and not e.get("consumed") and self.match(e, req["event"], req.get("fields")):
                    if not req.get("peek"):
                        e["consumed"] = True
                    left = max(0.0, end - time.monotonic()) if end is not None else None
                    return {"ev": e["ev"], "ctx": e["ctx"], "seq": e["seq"], "left": left}
            if self.core_gone:
                raise Failure("dactyl-core went away", True)
            left = None
            if end is not None:
                left = end - time.monotonic()
                if left <= 0:
                    return None
            self.pump(left if left is not None else 1.0)
            self.flush_cbs()

    def op_consume(self, req):
        for e in self.events:
            if e["seq"] == req.get("seq"):
                e["consumed"] = True

    def op_timer(self, req):
        active = sum(1 for t in self.timers.values() if t["active"])
        if active >= MAX_TIMERS:
            sys.stderr.write("Error: a script can have at most %d timers at once\n" % MAX_TIMERS)
            self.shutdown(1)
        seconds = float(req["seconds"])
        self.timers[req["id"]] = {
            "due": time.monotonic() + seconds, "interval": seconds if req.get("every") else None, "active": True,
        }

    def op_cancel(self, req):
        t = self.timers.get(req["id"])
        if t:
            t["active"] = False

    timer_ran = False

    def next_event(self):
        while self.events:
            e = self.events.pop(0)
            names = [] if e.get("consumed") else [n for n in e["names"] if n in self.handlers]
            if names:
                return {"kind": "event", "names": names, "ev": e["ev"], "ctx": e["ctx"]}
        return None

    def op_next(self, req):
        if req.get("scope_end"):
            self.op_scope_end(req)
        if req.get("announce"):
            timers = sum(1 for t in self.timers.values() if t["active"])
            if self.handlers or timers:
                parts = []
                if self.handlers:
                    parts.append("%d event name%s" % (len(self.handlers), "" if len(self.handlers) == 1 else "s"))
                if timers:
                    parts.append("%d timer%s" % (timers, "" if timers == 1 else "s"))
                sys.stderr.write("running: " + ", ".join(parts) + "; ctrl-c stops it\n")
        while True:
            now = time.monotonic()
            if self.deadline is not None and now >= self.deadline:
                return {"kind": "end", "code": 0}
            if self.core_gone:
                sys.stderr.write("Error: dactyl-core went away\n")
                return {"kind": "end", "code": 1}
            active = [(t["due"], i) for i, t in self.timers.items() if t["active"]]
            # after a timer an event that waits goes first, or a timer that is always due keeps them all out
            event = self.next_event() if self.timer_ran else None
            self.timer_ran = False
            if event:
                return event
            for due, i in sorted(active):
                if due <= now:
                    self.timer_ran = True
                    t = self.timers[i]
                    if t["interval"]:
                        t["due"] = now + t["interval"]
                    else:
                        t["active"] = False
                    return {"kind": "timer", "id": i}
            event = self.next_event()
            if event:
                return event
            if not self.handlers and not active:
                return {"kind": "end", "code": 0}
            wait = 1.0
            if active:
                wait = min(wait, max(0.0, min(d for d, _ in active) - now))
            if self.deadline is not None:
                wait = min(wait, max(0.0, self.deadline - now))
            self.pump(wait)
            self.flush_cbs()

    def op_servers(self, req):
        machines = (self.core.call("machine.list") or {}).get("machines") or []
        return {"labels": [m.get("name") for m in machines if isinstance(m, dict) and m.get("name")]}

    def surroundings(self):
        """the environment and the folder a command starts with"""
        return os.environ, None

    def give(self, p, text):
        """the whole standard input of a command"""
        self.feed(p, text.encode())
        p.popen.stdin.close()

    def start_proc(self, argv, opts, streaming):
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
            raise Failure("expected a list with the program and its arguments")
        known = {"cwd", "env", "clear_env", "stdin", "timeout", "stdout", "stderr", "text", "detach"}
        for k in opts:
            if k not in known:
                sys.stderr.write("warning: rex.exec ignores the option " + str(k) + "\n")
        environment, folder = self.surroundings()
        env = {} if opts.get("clear_env") else dict(environment)
        for name in ("DACTYL_LUA_IN", "DACTYL_LUA_OUT"):
            env.pop(name, None)
        for k, v in (opts.get("env") or {}).items():
            if v is False:
                env.pop(k, None)
            else:
                env[k] = str(v)
        stdin = opts.get("stdin")
        want_in = isinstance(stdin, str) or stdin is True

        def stream(name):
            return subprocess.DEVNULL if opts.get(name) is False else subprocess.PIPE

        full = self.box.too_many(self.procs.values())
        if full:
            raise Failure(full)
        try:
            popen = subprocess.Popen(
                argv, cwd=opts.get("cwd") or folder, env=env, stdin=subprocess.PIPE if want_in else subprocess.DEVNULL,
                stdout=stream("stdout"), stderr=stream("stderr"), start_new_session=bool(opts.get("detach")),
            )
        except OSError as e:
            raise Failure(argv[0] + ": " + (e.strerror or str(e)))
        p = Proc(popen, opts)
        if opts.get("timeout") is not None:
            p.deadline = time.monotonic() + float(opts["timeout"])
        for name, pipe, sink in (("stdout", popen.stdout, p.out), ("stderr", popen.stderr, p.err)):
            if pipe is None:
                continue
            cb = opts.get(name)
            if streaming and isinstance(cb, dict):
                p.cb[name] = cb.get("callback")
            os.set_blocking(pipe.fileno(), False)
            p.open += 1
            self.sel.register(pipe.fileno(), selectors.EVENT_READ, self.reader(p, name, pipe, sink))
        self.next_proc += 1
        i = self.next_proc
        self.procs[i] = p
        if isinstance(stdin, str):
            self.give(p, stdin)
        return i, p

    def feed(self, p, data):
        """write to a command while its output, the timers and the limits go on. false when it stopped reading"""
        fd = p.popen.stdin.fileno()
        os.set_blocking(fd, False)
        left, closed = memoryview(data), False

        def write():
            nonlocal left, closed
            try:
                left = left[os.write(fd, left):]
            except BlockingIOError:
                pass
            except OSError:
                closed = True

        write()
        if left and not closed:
            self.sel.register(fd, selectors.EVENT_WRITE, write)
            try:
                while left and not closed and p.popen.poll() is None:
                    self.pump(0.2)
            finally:
                self.sel.unregister(fd)
        return not left

    def reader(self, p, name, pipe, sink):
        def read():
            try:
                data = os.read(pipe.fileno(), 65536)
            except BlockingIOError:
                return
            if not data:
                self.sel.unregister(pipe.fileno())
                pipe.close()
                p.open -= 1
                return
            text = data.decode("utf-8", "replace")
            if p.cb[name] is not None:
                self.cbq.append((p.cb[name], text))
            else:
                sink.append(text)
        return read

    def wait_proc(self, p, seconds=None):
        end = time.monotonic() + float(seconds) if seconds is not None else None
        nap = 0.0005
        while p.popen.poll() is None or p.open > 0:
            left = 0.2
            if end is not None:
                left = end - time.monotonic()
                if left <= 0:
                    return None
                left = min(left, 0.2)
            if p.open > 0:
                self.pump(left)
            else:
                nap = min(nap * 2, 0.2)
                self.pump_to_exit(p, left, nap)
            self.flush_cbs()
        self.flush_cbs()
        return p.result()

    def pump_to_exit(self, p, timeout, nap):
        """pump, back as soon as p exits. nap is how long to wait where the system cannot say when that is"""
        fd = None
        try:
            fd = os.pidfd_open(p.popen.pid)
            self.sel.register(fd, selectors.EVENT_READ, lambda: None)
        except (AttributeError, OSError):
            if fd is not None:
                os.close(fd)
            return self.pump(min(timeout, nap))
        try:
            self.pump(timeout)
        finally:
            self.sel.unregister(fd)
            os.close(fd)

    def op_exec(self, req):
        i, p = self.start_proc(req.get("argv"), req.get("opts") or {}, False)
        result = self.wait_proc(p)
        if not p.detach:
            del self.procs[i]
            if p.popen.stdin:
                p.popen.stdin.close()
        return result

    def op_login_path(self, req):
        shell = os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell
        found = self.op_exec({"argv": [shell, "-lc", 'printf "\\n%s" "$PATH"'], "opts": {"timeout": 5}})
        if not found["ok"]:
            raise Failure("the login shell " + shell + " did not give its PATH")
        return found["stdout"].rsplit("\n", 1)[-1]

    def op_exec_start(self, req):
        i, p = self.start_proc(req.get("argv"), req.get("opts") or {}, True)
        return {"id": i, "pid": p.popen.pid}

    def op_proc_wait(self, req):
        result = self.wait_proc(self.procs[req["id"]], req.get("seconds"))
        if result is None:
            raise Failure("timeout")
        return result

    def op_proc_write(self, req):
        p = self.procs[req["id"]]
        try:
            done = self.feed(p, str(req.get("data") or "").encode())
        except (ValueError, AttributeError):
            done = False
        if not done:
            raise Failure("standard input is closed")
        return True

    def op_proc_close_stdin(self, req):
        p = self.procs[req["id"]]
        try:
            p.popen.stdin.close()
        except (OSError, AttributeError):
            pass

    def op_proc_kill(self, req):
        p = self.procs[req["id"]]
        sig = req.get("signal") or "SIGTERM"
        try:
            number = int(sig) if not isinstance(sig, str) else getattr(signal, sig if sig.startswith("SIG") else "SIG" + sig)
        except (AttributeError, ValueError):
            raise Failure("unknown signal " + str(sig))
        if p.popen.poll() is None:
            self.signal_proc(p, number)

    def op_proc_running(self, req):
        return self.procs[req["id"]].popen.poll() is None

    def op_exec_session(self, req):
        opts = req.get("opts") or {}
        argv = req.get("argv")
        if not isinstance(argv, list) or not argv:
            raise Failure("expected a list with the program and its arguments")
        cwd = opts.get("cwd")
        if not cwd and opts.get("block"):
            t = self.core.call("terminal.get", {"terminal": self.resolve(opts["block"])})
            cwd = (t.get("foreground") or {}).get("cwd") or t.get("cwd")
        env = {"PAGER": "cat", "GIT_PAGER": "cat"}
        env.update({k: str(v) for k, v in (opts.get("env") or {}).items() if v is not False})
        params = {"argv": argv, "cwd": cwd or os.path.expanduser("~"), "env": env, "timeout": float(opts.get("timeout") or 10)}
        r = self.core.call("machine.exec", params)
        import base64
        out = base64.b64decode(r.get("stdout") or "") + base64.b64decode(r.get("stderr") or "")
        truncated = bool(r.get("truncated"))
        if opts.get("max_bytes") and len(out) > int(opts["max_bytes"]):
            out = out[: int(opts["max_bytes"])]
            truncated = True
        code = r.get("code")
        if code is None or r.get("timed_out"):
            code = -1
        return {
            "code": code, "output": out.decode("utf-8", "replace"), "timed_out": bool(r.get("timed_out")),
            "truncated": truncated, "ok": code == 0 and not r.get("timed_out"),
        }

    def fs_path(self, req):
        if not isinstance(req.get("path"), str) or not req["path"]:
            raise Failure("expected a path", True)
        return os.path.expanduser(req["path"])

    def fs_open(self, path, flags):
        # a pipe or device would block this process, keys and signals included
        fd = os.open(path, flags | os.O_NONBLOCK, 0o666)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise ValueError(path + " is not a regular file")
        return fd

    def fs_call(self, work):
        try:
            return work()
        except OSError as e:
            reason = {errno.ENOENT: "not found", errno.EEXIST: "already exists", errno.ENOTEMPTY: "not empty"}.get(e.errno)
            if reason and e.filename is not None:
                raise Failure("%s: %s" % (os.fsdecode(e.filename), reason))
            raise Failure(str(e))
        except (TypeError, ValueError) as e:
            raise Failure(str(e))

    def op_now(self, req):
        return time.time() if req.get("wall") else time.monotonic()

    def fs_entry(self, req):
        """a path naming one entry, so that a link is acted on and not what it points to"""
        path = self.fs_path(req).rstrip("/")
        if os.path.basename(path) in ("", ".", ".."):
            raise Failure("cannot remove " + req["path"])
        return path

    def op_fs_mkdir(self, req):
        def work():
            path = self.fs_path(req)
            if not req.get("exclusive"):
                os.makedirs(path, exist_ok=True)
                return True
            os.makedirs(os.path.dirname(path.rstrip("/")) or ".", exist_ok=True)
            os.mkdir(path)
            return True
        return self.fs_call(work)

    def op_fs_remove(self, req):
        def work():
            path = self.fs_entry(req)
            if not os.path.lexists(path):
                return True
            if not stat.S_ISDIR(os.lstat(path).st_mode):
                os.unlink(path)
            elif req.get("recursive") is True:
                import shutil
                shutil.rmtree(path)
            else:
                os.rmdir(path)
            return True
        return self.fs_call(work)

    def op_fs_symlink(self, req):
        def work():
            if not isinstance(req.get("target"), str) or not req["target"]:
                raise ValueError("symlink takes a target and a path")
            os.symlink(req["target"], self.fs_path(req))
            return True
        return self.fs_call(work)

    def op_fs_list(self, req):
        def work():
            out = []
            with os.scandir(self.fs_path(req)) as found:
                for e in found:
                    kind = "symlink" if e.is_symlink() else "dir" if e.is_dir() else "file"
                    entry = {"name": e.name.encode("utf-8", "replace").decode(), "type": kind, "is_dir": e.is_dir(),
                             "kind": "directory" if e.is_dir() else "file" if e.is_file() else "other"}
                    if e.is_symlink():
                        entry["link"] = True
                        if not os.path.exists(e.path):
                            entry["kind"] = "link"
                    out.append(entry)
            return sorted(out, key=lambda e: e["name"])
        return self.fs_call(work)

    def op_fs_stat(self, req):
        def work():
            path = self.fs_path(req)
            st = os.lstat(path) if req.get("follow") is False else os.stat(path)
            form = st.st_mode & 0o170000
            return {"type": {0o040000: "dir", 0o120000: "symlink", 0o100000: "file"}.get(form, "other"),
                    "kind": {0o040000: "directory", 0o120000: "link", 0o100000: "file"}.get(form, "other"),
                    "size": st.st_size, "mtime": st.st_mtime, "executable": form == 0o100000 and bool(st.st_mode & 0o111)}
        return self.fs_call(work)

    def op_fs_exists(self, req):
        return os.path.exists(self.fs_path(req))

    def op_fs_realpath(self, req):
        def work():
            path = self.fs_path(req)
            # python 3.9 has no strict=True, which refuses a path that is not there
            os.stat(path)
            return os.path.realpath(path)
        return self.fs_call(work)

    def op_fs_home(self, req):
        return os.path.expanduser("~")

    def op_fs_read(self, req):
        def work():
            with os.fdopen(self.fs_open(self.fs_path(req), os.O_RDONLY), "rb") as f:
                data = f.read(1048577)
            if len(data) > 1048576:
                raise ValueError("file is larger than 1 MiB")
            return data.decode("utf-8", "replace")
        return self.fs_call(work)

    def op_fs_write(self, req):
        def work():
            if not isinstance(req.get("data"), str):
                raise ValueError("write takes a string")
            with os.fdopen(self.fs_open(self.fs_path(req), os.O_WRONLY | os.O_CREAT), "w") as f:
                f.truncate()
                f.write(req["data"])
            return True
        return self.fs_call(work)

    def op_call(self, req):
        method = req.get("method") or ""
        args = req.get("args") or {}
        if req.get("server"):
            import remoteserver
            label = req["server"]
            if label not in self.remotes:
                self.remotes[label] = remoteserver.make(self, label)
            return remoteserver.call(self.remotes[label], method, args, Failure)
        group, _, name = method.partition(".")
        if group == "session":
            if name not in SESSION_METHODS:
                import difflib
                near = difflib.get_close_matches(name, SESSION_METHODS, 1)
                hint = " Did you mean " + near[0] + "?" if near else ""
                raise Failure(method + ": no such method." + hint, True)
            if name in WINDOW_ONLY:
                return self.window_call(name, args)
            return getattr(self, "session_" + name)(args)
        if method == "block.method":
            # a script may call first and then wait for what the block emits
            if self.boot.get("kind") not in ("report", "block"):
                self.hear_blocks()
            return self.block_method(args)
        if method == "block.close":
            if args.get("window_id") and not args.get("block_id"):
                return self.session_close_window(args)
            return self.close_block(self.resolve(args.get("block_id")))
        if method == "block.event":
            return self.block_event(args)
        if method == "target.resolve":
            addr = self.resolve(args.get("block"))
            home = self.space_of(self.core.call("terminal.get", {"terminal": addr}))
            return {"block_id": "block:" + addr, "session_id": "session:" + home if home else self.session_id}
        if method == "client.list":
            return self.client_list(args)
        if method in ("hosts.list", "hosts.put", "hosts.remove"):
            return getattr(self, method.replace(".", "_"))(args)
        if method == "server.whoami":
            return serverinfo.whoami()
        if method == "server.version":
            return serverinfo.version()
        if method == "client.perform":
            return self.client_perform(args)
        if method == "client.action":
            return self.client_action(args)
        if method == "client.inspect":
            return clientactions.inspect(self, CLIENT_ACTIONS, args, Failure)
        if method == "client.keymap":
            return self.client_keymap(args)
        if method in ("client.set_label", "client.reply"):
            return getattr(self, method.replace(".", "_"))(args)
        if group == "client":
            raise Failure(method + " is not possible yet: the window has no such call")
        if method in ("server.status", "server.plugin_restart", "server.config_reload", "block_creator.list"):
            return self.plugin_call(method, args)
        if group in ("terminal", "machine", "doc", "file", "templates", "network", "rpc"):
            if str(args.get("terminal") or "").startswith("block:"):
                args = dict(args, terminal=args["terminal"][6:])
            return self.core.call(method, args)
        if "." in method and method.startswith(TERMINAL + "."):
            return self.block_method({"block_id": args.get("block_id"), "method": method[len(TERMINAL) + 1:], "args": args.get("args")})
        raise Failure(method + ": no such method", True)

    def hosts_list(self, args=None):
        return {"hosts": [{k: h[k] for k in ("id", "label", "state", "endpoints")} for h in rexhosts.listed(self.core.call)]}

    def host_named(self, host):
        found = rexhosts.find(self.core.call, host)
        if not found:
            raise Failure("not_found: no host %s, see rex hosts list" % host)
        return found

    def hosts_put(self, args):
        host = args.get("host")
        if not isinstance(host, dict) or not host.get("label") or not isinstance(host.get("endpoints"), list) or not host["endpoints"]:
            raise Failure("bad_request: host has a label and endpoints")
        if len(host["endpoints"]) > 1:
            raise Failure("not_supported: more than one endpoint per host")
        found = rexhosts.find(self.core.call, host.get("id") or host["label"])
        if found and (found["label"], found["endpoints"]) != (host["label"], host["endpoints"]):
            raise Failure("not_supported: dactyl-core cannot change a machine in place, remove it and add it again")
        try:
            found = found or rexhosts.add(self.core.call, host["label"], host["endpoints"][0])
        except rexhosts.BadEndpoint as e:
            raise Failure("not_supported: " + str(e))
        except (rexhosts.Unreached, rexhosts.Refused) as e:
            raise Failure("conflict: " + str(e))
        return {"host": {k: found[k] for k in ("id", "label", "endpoints")}}

    def hosts_remove(self, args):
        rexhosts.remove(self.core.call, self.host_named(args.get("id")))
        return {}

    def config_path(self):
        return self.boot.get("config") or config_file()

    def plugin_call(self, method, args):
        import plugins
        path = self.config_path()
        try:
            if method == "server.config_reload":
                return plugins.reload(path)
            if method == "server.plugin_restart":
                return plugins.restart(path, args.get("name"))
            found = plugins.report(path)
            if method == "block_creator.list":
                return {"creators": plugins.creators(found), "generation": plugins.changes()["block_creators_changed"]}
            status = self.core.call("server.status")
            status.update(serverinfo.fields(status, len(self.world().sessions), path, coreconn.socket_path(os.environ)))
            if found["plugins"]:
                status["plugins"] = plugins.plugins_status(found)
            return status
        except plugins.Error as e:
            raise Failure(str(e))

    # the session a script runs in

    def world(self):
        return rexlayout.World(self.core.call)

    def home_session(self):
        """the raw id of the session calls default to; made up until a first block needs it"""
        if self._sid is None:
            world = self.world()
            wanted = self.opts.get("session")
            found = None
            if wanted:
                found = self.match_session(world, wanted)
                if not found:
                    raise Failure("session_not_found: no session " + str(wanted))
            here = None if self.machine else self.opts.get("block") or current_block()
            if not found and here:
                addr = here.split(":", 1)[-1]
                block = next((b for b in world.blocks if b["addr"] == addr), None)
                if block:
                    found = self.match_session(world, block["space"] or (block["rec"].get("labels") or {}).get(rexlayout.L_DETACHED))
            if not found and not self.machine and os.environ.get("REX_SESSION"):
                found = self.match_session(world, os.environ["REX_SESSION"])
            if not found and self.window:
                try:
                    found = self.match_session(world, json.loads(self.herdr(["status"])).get("space"))
                except (Failure, ValueError):
                    pass
            if not found and world.sessions:
                found = world.sessions[0]
            self.pending = not found
            self._sid = found["raw"] if found else rexlayout.new_id("sp")
        return self._sid

    def match_session(self, world, text):
        if not text:
            return None
        raw = str(text).split(":", 1)[1] if str(text).startswith("session:") else str(text)
        for test in (lambda s: s["raw"] == raw, lambda s: s["label"].lower() == raw.lower(),
                     lambda s: len(raw) >= 4 and s["raw"].endswith(raw)):
            hits = [s for s in world.sessions if test(s)]
            if len(hits) == 1:
                return hits[0]
            if hits:
                raise Failure("more than one session matches " + str(text))
        return None

    @property
    def session_id(self):
        return "session:" + self.home_session()

    def need_session(self, args):
        if not args.get("session_id"):
            raise Failure("bad_request: session_id is required")

    def target(self, args):
        """the world, the raw session id a call is about, and that session if it has blocks"""
        world = self.world()
        sid = args.get("session_id")
        if sid is None:
            raw = self.home_session()
        else:
            raw = str(sid).split(":", 1)[-1]
        found = next((s for s in world.sessions if s["raw"] == raw), None)
        if not found and raw != self.home_session():
            found = self.match_session(world, sid)
            if not found and raw not in self.waiting():
                raise Failure("session_not_found: no session " + str(sid))
            raw = found["raw"] if found else raw
        return world, raw, found

    def waiting(self):
        """sessions that were made without a window, until their first one"""
        kept = (self.core.call("doc.get", {"name": WAITING}) or {}).get("value")
        now = time.time()
        return {k: v for k, v in (kept if isinstance(kept, dict) else {}).items() if now - v["at"] < WAIT_FOR_WINDOW}

    def wait_for_window(self, raw, label):
        """label None: it no longer waits"""
        def change(doc):
            for k in [k for k, v in doc.items() if time.time() - v["at"] >= WAIT_FOR_WINDOW or k == raw]:
                del doc[k]
            if label is not None:
                doc[raw] = {"label": label, "at": time.time()}
        rexlayout.edit(self.core.call, change, WAITING)

    def terminals(self, everything=False):
        return (self.core.call("terminal.list", {"all": everything}) or {}).get("terminals") or []

    def resolve(self, target):
        if not target:
            raise Failure("bad_request: a block is required")
        target = str(target)
        plain = target[6:] if target.startswith("block:") else target
        found = list(self.world().records.values()) if "/" in plain else self.terminals(True)
        for test in (
            lambda t: t.get("address") == plain,
            lambda t: t.get("name") == target,
            lambda t: (t.get("labels") or {}).get("rex.label") == target,
        ):
            hits = [t["address"] for t in found if test(t)]
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                raise Failure("more than one block matches " + target + ": " + ", ".join(hits))
        raise Failure("not_found: no block matches " + target)

    def label(self, addr, labels):
        self.core.call("terminal.label", {"terminal": addr, "labels": labels})

    def place(self, doc, *sessions):
        return rexlayout.place(doc, self.world(), *sessions)

    def edit(self, change):
        try:
            return rexlayout.edit(self.core.call, change)
        except rexlayout.LayoutError as e:
            raise Failure("conflict: " + str(e))

    def block_info(self, t):
        labels = t.get("labels") or {}
        info = self.block_fields(t)
        wid = labels.get("herdr.tab") or labels.get("herdr.space")
        info["placement"] = "placed" if wid else "detached"
        if not self.machine:
            info["host_id"] = info.get("host") or serverinfo.host_id()
        info["state"] = t.get("state")
        if wid:
            info["window_id"], info["layer_id"] = "window:" + wid, "layer:" + wid
        return info

    def placed_info(self, b):
        info = self.block_info(b["rec"])
        if b["window"]:
            info.update(placement="placed", window_id=b["window"]["id"], layer_id="layer:" + b["window"]["raw"])
        elif rexlayers.parse(b):
            layer = rexlayers.parse(b)
            info.update(placement="placed", window_id="window:" + layer["window"], layer_id=layer["id"])
        return info

    def window_view(self, world, w, shown):
        blocks = [self.placed_info(b) for b in w["blocks"]]
        ids = [b["block_id"] for b in blocks]
        root = (world.doc_tabs.get(w["raw"]) or {}).get("root") or {}
        listed = set(rexlayout.leaves(root))
        extra = [{"type": "block", "content": {"terminal": b["addr"]}} for b in w["blocks"] if b["addr"] not in listed]
        if extra:
            root = {"id": w["raw"], "type": "row", "children": ([root] if listed else []) + extra}
        layout = rexlayout.tree(root, {b["addr"]: b["id"] for b in w["blocks"]},
                                lambda node, n, nested: "split:%s/%d" % (node, n) if nested else "split:%s" % node)
        layer = {"layer_id": "layer:" + w["raw"], "kind": "tiled", "bounds": [0, 0, 1, 1], "layout": layout, "blocks": blocks}
        view = {"window_id": w["id"], "label": w["label"], "blocks": blocks, "block_ids": ids,
                "focused_block_id": (shown.focused(w) or w["blocks"][0])["id"],
                "layers": [layer] + [self.layer_view(x) for x in self.layers_of(world, w["session"]) if x["window"] == w["raw"]]}
        zoomed = shown.zoomed(w)
        if zoomed:
            view["tiled_zoomed_block_id"] = zoomed["id"]
            if zoomed["id"] == view["focused_block_id"]:
                view["zoomed_block_id"] = zoomed["id"]
        return view

    def shown(self):
        """what the window shows now, when this run may drive it"""
        if not self.window:
            return {}
        try:
            return json.loads(self.herdr(["status"]))
        except (Failure, ValueError):
            return {}

    def session_list(self, args):
        out = [{"session_id": s["id"], "label": s["label"]} for s in self.world().sessions]
        known = {s["session_id"] for s in out}
        return {"sessions": out + [{"session_id": "session:" + k, "label": v["label"]} for k, v in self.waiting().items()
                                   if "session:" + k not in known]}

    def session_view(self, args):
        world, raw, session = self.target(args)
        shown = viewstate.Shown(self, world)
        windows = [self.window_view(world, w, shown) for w in session["windows"]] if session else []
        view = {"session_id": "session:" + raw, "label": session["label"] if session else self.new_label or "",
                "revision": self.revision, "windows": windows}
        if windows:
            tab = shown.active(raw)
            active = "window:" + tab if tab else None
            view["active_window_id"] = active if any(w["window_id"] == active for w in windows) else windows[-1]["window_id"]
        return view

    def session_list_blocks(self, args):
        world, raw, _ = self.target(args)
        out, states = [], None
        for b in world.blocks:
            home = b["space"] or (b["rec"].get("labels") or {}).get(rexlayout.L_DETACHED)
            if home == raw or (home is None and raw == self.home_session()):
                out.append(self.placed_info(b))
                bridged = rexhosts.of(b["rec"])
                if bridged:
                    out[-1]["availability"] = bridged[1]
                elif "/" in b["addr"]:
                    states = states or {h["label"]: h["state"] for h in rexhosts.listed(self.core.call)}
                    out[-1]["availability"] = rexhosts.availability(states.get(b["addr"].partition("/")[0]))
        return {"blocks": sorted(out, key=lambda b: b["block_id"])}

    def session_list_clients(self, args):
        _, raw, _ = self.target(args)
        return {"clients": clientactions.listed(self, "session:" + raw)}

    def client_list(self, args):
        kinds = args.get("kinds")
        if kinds is not None and not isinstance(kinds, list):
            raise Failure("bad_request: kinds is a list of kinds, such as app")
        return {"clients": clientactions.listed(self, args.get("session_id"), kinds)}

    def session_open_items(self, args):
        import openclaims
        items = args.get("items")
        if not isinstance(items, list) or not items or not all(isinstance(i, dict) and isinstance(i.get("path"), str) for i in items):
            raise Failure("bad_request: items is a list of files, each with a path")
        missing = next((i["path"] for i in items if not os.path.exists(i["path"])), None)
        if missing:
            raise Failure("not_found: no file " + missing)
        path = self.config_path()
        blocks, left = openclaims.open_items([dict(openclaims.item_of(i["path"]), **i) for i in items], path,
                                             int(args.get("index") or 0), args.get("direction"))
        if left and not blocks:
            raise Failure("not_found: no block type opens " + left[0]["mime"])
        return {"block_ids": blocks, "not_opened": [i["path"] for i in left]}

    def session_describe_block(self, args):
        addr = self.resolve(args.get("block_id"))
        block = next((b for b in self.world().blocks if b["addr"] == addr), None)
        info = self.placed_info(block) if block else self.block_info(self.core.call("terminal.get", {"terminal": addr}))
        info["block"] = dict(info)
        _, found = (None, None) if self.machine else blockapi.find(addr)
        if found and found.get("api"):
            import plugins
            shown = plugins.block_api(found["api"])
            info["api"] = {"creator_name": plugins.creator_of(found["flavor"])[0], "methods": shown.get("methods", {}),
                           "keys": shown.get("keys", []), "events": shown.get("events", {})}
        else:
            info["api"] = {"creator_name": TERMINAL, "methods": {m: METHOD_SCHEMAS.get(m, {}) for m in TERMINAL_METHODS}}
        return info

    def session_help(self, args):
        return {"methods": ["session." + m for m in SESSION_METHODS]}

    @property
    def client_id(self):
        return "client:lua-%d" % os.getpid()

    def session_attach(self, args):
        _, raw, _ = self.target(args)
        self.attached.add(raw)
        self.detached.discard(raw)
        return {"session_id": "session:" + raw, "client_id": self.client_id, "view": self.session_view({"session_id": "session:" + raw})}

    def session_detach(self, args):
        raw = str(args.get("session_id") or self.session_id).split(":", 1)[-1]
        self.attached.discard(raw)
        self.detached.add(raw)
        return {}

    def session_attach_all(self, args):
        if args.get("event_scope") not in ("session", "all"):
            raise Failure("bad_request: event_scope is session or all")
        self.scope = args["event_scope"]
        return self.session_list({})

    def session_bootstrap(self, args):
        out = {"attach_all": self.session_attach_all(args), "client_id": self.client_id,
               "server_status": self.plugin_call("server.status", {}), "selected_session": None}
        known = [s["session_id"] for s in out["attach_all"]["sessions"]]
        wanted = args.get("attach_session_ids")
        if wanted is not None:
            out["attached_sessions"] = [self.session_attach({"session_id": i}) for i in dict.fromkeys(wanted) if i in known]
        elif known:
            first = args.get("preferred_session_id")
            out["selected_session"] = self.session_attach({"session_id": first if first in known else known[0]})
        return out

    def session_own_block(self, args):
        """a block's size follows the pane that shows it, so nobody becomes its owner and the answer names none"""
        if args.get("mode") not in ("take", "request"):
            raise Failure("bad_request: mode is take or request")
        return self.session_disown_block(args)

    def session_disown_block(self, args):
        """nothing owns a dactyl block, so there is nothing to give up"""
        ids = args.get("block_ids") or [b["block_id"] for b in self.session_list_blocks(args)["blocks"]]
        if not isinstance(ids, list):
            raise Failure("bad_request: block_ids is a list")
        return {"blocks": [{"block_id": "block:" + self.resolve(i)} for i in ids]}

    def start_block(self, block, labels):
        flavor, restored = block.get("flavor"), False
        host = self.host_named(block["host"]) if block.get("host") else None
        away = bool(host or self.machine)
        if not isinstance(flavor, str) or not flavor:
            raise Failure("bad_request: a block needs a flavor")
        options = block.get("options") or {}
        own = flavor in (SHELL, TERMINAL, "shell", "dev.dactyl.terminal.shell")
        if host and not own:
            raise Failure("not_supported: only terminals can run on another host")
        if not own:
            import plugins
            path = self.config_path()
            found = plugins.report(path)
            declared = next((t for t in found["block_types"] if t["flavor"] == flavor), None)
            if declared:
                schema = declared.get("options_schema")
                bad = schema and blockapi.mismatch(options, schema)
                if bad:
                    raise Failure("bad_request: options: " + bad)
                argv = [os.path.join(HERE, "dactyl-block"), "run", flavor, "--config", os.path.abspath(path),
                        "--id", flavor[:55] + "-" + os.urandom(4).hex(), "--options", json.dumps(options)]
            else:
                try:
                    argv = plugins.command(found, path, flavor, options)
                except plugins.Error as e:
                    raise Failure(str(e))
                if not argv:
                    raise Failure("not_found: no creator provides the flavor " + flavor)
            # the block of a rex plugin says how to run it again, so a server restart can bring it back
            restored = not declared and plugins.flavors(found)[flavor][0].get("contract") == "rex"
            options = {"command": argv, "cwd": options.get("cwd"), "env": options.get("env"), "exit": options.get("exit"),
                       "shell": "none"}
        command, shell = options.get("command") or [], options.get("shell")
        if not isinstance(command, list) or not all(isinstance(c, str) for c in command):
            raise Failure("bad_request: options: command is a list of strings, the program and its arguments")
        if shell is not None and not isinstance(shell, str):
            raise Failure("bad_request: options: shell is the name of a shell, or none")
        labels = dict(labels)
        if block.get("label"):
            labels["rex.label"] = str(block["label"])
        keep_open = isinstance(options.get("exit"), dict) and options["exit"].get("on_completion") is False
        if keep_open:
            labels["rex.keep_open"] = "1"
        argv = rexlayout.shell_argv(command, shell, remote=away)[0]
        # a program that cannot be found is left for dactyl-core to report
        held = False
        if own and command and not away and which(argv[0]):
            dcore = which(self.dcore) if keep_open else None
            held = bool(dcore)
            argv = rexlayout.named(rexlayout.held(argv, os.path.abspath(dcore)) if held else argv)
        params = {"argv": argv, "labels": labels, "no_parent": True, "rm": held or not keep_open}
        if host:
            params["on"] = host["label"]
        size = options.get("size")
        if isinstance(size, dict) and all(isinstance(size.get(k), (int, float)) and size[k] >= 1 for k in ("columns", "rows")):
            params["size"] = {"cols": int(size["columns"]), "rows": int(size["rows"])}
        if not away:
            params["cwd"] = os.path.expanduser(options.get("cwd") or self.surroundings()[1] or os.getcwd())
        elif options.get("cwd"):
            params["cwd"] = options["cwd"]
        if restored or host:
            params["keep"] = True
        if isinstance(options.get("env"), dict):
            params["env"] = {k: str(v) for k, v in options["env"].items()}
        if host and host["way"] != "dactyl-core":
            try:
                t = rexhosts.start(self.core.call, host, params, {k: v for k, v in options.items() if k != "exit"}, argv)
            except rexhosts.Unreached as e:
                raise Failure("conflict: the host %s has not been reached: %s" % (host["label"], e))
            except rexhosts.Refused as e:
                raise Failure(str(e))
            if options.get("initial_input") and "host-ssh" in t["argv"]:
                self.type_text(t["address"], str(options["initial_input"]))
            return t["address"]
        try:
            t = self.core.call("terminal.run", params)
        except Failure:
            now = rexhosts.find(self.core.call, host["id"]) if host else None
            if now and now["state"] != "connected":
                raise Failure("conflict: the host %s has not been reached%s" % (now["label"], ": " + now["why"] if now["why"] else ""))
            raise
        if options.get("initial_input"):
            self.type_text(t["address"], str(options["initial_input"]))
        return t["address"]

    def build(self, node, labels, made):
        """start a layout's blocks and return its pane tree"""
        if not isinstance(node, dict) or ("block" in node) == ("split" in node):
            raise Failure("bad_request: each layout node holds a block or a split")
        if "block" in node:
            made.append(self.start_block(node["block"], labels))
            return {"id": "adopt:p:" + made[-1], "type": "block", "content": {"terminal": made[-1]}}
        s = node["split"]
        if s.get("direction") not in ("horizontal", "vertical"):
            raise Failure("bad_request: a split's direction is horizontal or vertical")
        ratio = self.ratio(s.get("ratio"))
        before = self.build(s.get("before"), labels, made)
        after = self.build(s.get("after"), labels, made)
        before["size"], after["size"] = {"weight": ratio}, {"weight": 1 - ratio}
        return {"id": rexlayout.new_id("s"), "type": "row" if s["direction"] == "horizontal" else "column",
                "children": [before, after]}

    def ratio(self, value):
        value = 0.5 if value is None else value
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1:
            raise Failure("bad_request: a split's ratio is between 0 and 1")
        return value

    def create(self, layout, labels):
        made = []
        try:
            return self.build(layout, labels, made), made
        except Failure:
            for addr in made:
                try:
                    self.close_block(addr)
                except Failure:
                    pass
            raise

    def focus_made(self, addr):
        try:
            self.pane_of(addr)
        except Failure:
            return
        self.herdr(["do", "pane.focus", json.dumps({"terminal": addr})])

    def session_new_window(self, args):
        if not args.get("layout"):
            raise Failure("bad_request: a layout is required")
        _, raw, session = self.target(args)
        return self.open_window(raw, session, self.new_label, args)

    def open_window(self, raw, session, session_label, args):
        tab = rexlayout.new_id("tb")
        labels = {"herdr.space": raw, "herdr.tab": tab}
        waits = None if session else self.waiting().get(raw)
        session_label = waits["label"] if waits else session_label
        if not session and session_label:
            labels["rex.session"] = session_label
        name = str(args.get("window_label") or "")
        if name:
            labels["rex.window.label"] = name
        tree, made = self.create(args["layout"], labels)
        root = tree if "children" in tree else {"type": "row", "children": [tree]}
        root["id"] = tab
        root.pop("size", None)
        folder = "" if self.machine else os.getcwd()

        def change(doc):
            self.place(doc, session)
            for addr in made:
                rexlayout.remove(doc, addr)
            space = rexlayout.find_space(doc, raw)
            if space is None:
                space = {"id": raw, "name": session["label"] if session else session_label or "",
                         "folder": folder, "machine": None, "tabs": []}
                doc["spaces"].append(space)
            space["tabs"].append({"id": tab, "name": name, "root": root})

        self.edit(change)
        if waits:
            self.wait_for_window(raw, None)
        if raw == self._sid:
            self.pending = False
        # the window stays on its session unless focus was asked for
        if self.window and args.get("focus") is not False:
            if args.get("focus") or self.shown().get("space") in (None, raw):
                self.focus_made(made[0])
        return {"window_id": "window:" + tab, "block_ids": ["block:" + a for a in made]}

    def session_create(self, args):
        label = str(args.get("label") or "").strip()
        if len(label) > 128:
            raise Failure("bad_request: a label has at most 128 characters")
        windows = args.get("initial_windows") or []
        if not isinstance(windows, list) or not all(isinstance(w, dict) and w.get("layout") for w in windows):
            raise Failure("bad_request: initial_windows is a list of windows, each with a layout")
        raw, made = rexlayout.new_id("sp"), []
        if not windows:
            self.wait_for_window(raw, label)
            return {"session_id": "session:" + raw, "label": label, "initial_windows": []}
        try:
            for i, w in enumerate(windows):
                session = next((s for s in self.world().sessions if s["raw"] == raw), None)
                last = i == len(windows) - 1
                made.append(self.open_window(raw, session, label, {**w, "focus": bool(args.get("focus")) and last}))
        except Failure:
            for w in made:
                for ident in w["block_ids"]:
                    self.close_block(ident[6:])
            raise
        session = next((s for s in self.world().sessions if s["raw"] == raw), None)
        return {"session_id": "session:" + raw, "label": session["label"] if session else label, "initial_windows": made}

    def session_move(self, args):
        if not args.get("session_id"):
            raise Failure("bad_request: session_id is required")
        world, raw, session = self.target(args)
        if not session:
            raise Failure("session_not_found: no session " + str(args["session_id"]))
        before = args.get("before_session_id")
        order = [s["raw"] for s in world.sessions if s is not session]
        at = len(order)
        if before:
            other = self.match_session(world, before)
            if not other:
                raise Failure("session_not_found: no session " + str(before))
            if other is session:
                raise Failure("bad_request: a session cannot be moved before itself")
            at = order.index(other["raw"])
        order.insert(at, raw)

        def change(doc):
            self.place(doc, *world.sessions)
            doc["spaces"].sort(key=lambda s: order.index(s["id"]) if s.get("id") in order else len(order))

        self.edit(change)
        return {}

    def session_new_split(self, args):
        direction, side = args.get("direction"), args.get("side")
        if direction not in ("horizontal", "vertical") or side not in ("before", "after"):
            raise Failure("bad_request: direction is horizontal or vertical, side is before or after")
        if args.get("anchor_id") and args.get("window_id"):
            raise Failure("bad_request: send anchor_id or window_id, not both")
        ratio = self.ratio(args.get("ratio"))
        if not args.get("layout"):
            raise Failure("bad_request: a layout is required")
        anchor_id = str(args.get("anchor_id") or "")
        world, raw, session = self.target(args)
        anchor, split_anchor = None, None
        if anchor_id.startswith("split:"):
            split_anchor = anchor_id
            for w in session["windows"] if session else []:
                tab = world.doc_tabs.get(w["raw"])
                if tab and rexlayout._find(tab.get("root") or {}, anchor_id):
                    anchor = w["blocks"][0]
            if not anchor:
                raise Failure("not_found: no split " + anchor_id)
        else:
            addr = self.resolve(anchor_id) if anchor_id else None
            if not anchor_id and not args.get("window_id"):
                here = self.boot.get("block_id")
                addr = here.split(":", 1)[-1] if here else None
            if addr:
                anchor = next((b for b in world.blocks if b["addr"] == addr), None)
            else:
                windows = session["windows"] if session else []
                if args.get("window_id"):
                    windows = [w for w in windows if w["id"] == args["window_id"]]
                    if not windows:
                        raise Failure("not_found: no window " + str(args["window_id"]))
                if not windows:
                    raise Failure("conflict: the session has no windows")
                anchor = windows[-1]["blocks"][0]
        if not anchor or not anchor["window"]:
            raise Failure("conflict: the anchor is not in a window")
        session, window = anchor["session"], anchor["window"]
        tree, made = self.create(args.get("layout"), {"herdr.space": session["raw"], "herdr.tab": window["raw"]})
        where = WHERE[direction, side]

        def change(doc):
            self.place(doc, session)
            for addr in made:
                rexlayout.remove(doc, addr, keep_tab=window["raw"])
            split = rexlayout.insert(doc, split_anchor or anchor["addr"], made[0], where,
                                     ratio if side == "before" else 1 - ratio)
            if "children" in tree:
                node = rexlayout.locate(doc, made[0])[2]
                size = node.get("size")
                node.clear()
                node.update(tree)
                if size:
                    node["size"] = size
            return split

        try:
            split, version = self.edit(change)
        except Failure:
            for addr in made:
                self.close_block(addr)
            raise
        if args.get("focus") is True and self.window:
            self.focus_made(made[0])
        return {"anchor_block_id": "block:" + anchor["addr"], "block_ids": ["block:" + a for a in made],
                "split_ids": ["split:" + split], "revision": version}

    def session_new_block(self, args):
        _, raw, _ = self.target(args)
        addr = self.start_block({"flavor": args.get("flavor"), "options": args.get("options"), "label": args.get("label"), "host": args.get("host")},
                                {rexlayout.L_DETACHED: raw})
        return {"block_id": "block:" + addr}

    def close_block(self, addr):
        if "/" in addr and not self.machine:
            away = any(b["addr"] == addr and b["rec"].get("away") for b in self.world().blocks)
            rexlayout.drop(self.core.call, addr)
            if away:
                return {}
        try:
            self.core.call("terminal.kill", {"terminal": addr})
        except Failure:
            pass
        try:
            self.core.call("terminal.rm", {"terminal": addr})
        except Failure:
            pass
        return {}

    def window_in(self, args):
        """the window a call names, or the session's active one"""
        world, raw, session = self.target(args)
        windows = session["windows"] if session else []
        if not windows:
            raise Failure("conflict: the session has no windows")
        wid = args.get("window_id")
        if not wid:
            tab = self.shown().get("tab")
            wid = "window:" + tab if tab else None
            if not any(w["id"] == wid for w in windows):
                wid = windows[-1]["id"]
        hit = next((w for w in windows if w["id"] == wid), None)
        if not hit:
            raise Failure("not_found: no window " + str(wid))
        return world, session, hit

    def session_close_window(self, args):
        world, session, window = self.window_in(args)
        for b in window["blocks"] + [b for x in self.layers_of(world, session) if x["window"] == window["raw"] for b in x["blocks"]]:
            self.close_block(b["addr"])
        return {}

    def session_destroy(self, args):
        world, raw, session = self.target(args)
        if not session and raw in self.waiting():
            self.wait_for_window(raw, None)
        blocks = session["blocks"] + [b for x in self.layers_of(world, session) for b in x["blocks"]] if session else []
        for b in blocks:
            try:
                self.label(b["addr"], {CLOSING: "1"})
            except Failure:
                pass
        for b in blocks:
            self.close_block(b["addr"])
        return {}

    def rename_window_app(self, command, ident, name):
        if self.window:
            try:
                self.herdr(["do", command, json.dumps({"id": ident, "name": name})])
                return True
            except Failure:
                return False
        return False

    def session_set_label(self, args):
        label = str(args.get("label") or "").strip()
        if len(label) > 128:
            raise Failure("bad_request: a label has at most 128 characters")
        _, raw, session = self.target(args)
        if not session:
            if raw in self.waiting():
                self.wait_for_window(raw, label)
            self.new_label = label or None
            return {}
        for b in session["blocks"]:
            self.label(b["addr"], {"rex.session": label})
        if not self.rename_window_app("space.rename", raw, label) and session["managed"]:
            def change(doc):
                space = rexlayout.find_space(doc, raw)
                if space:
                    space["name"] = label
            self.edit(change)
        return {}

    def session_set_window_label(self, args):
        if not args.get("window_id"):
            raise Failure("bad_request: window_id is required")
        _, _, window = self.window_in(args)
        label = str(args.get("label") or "").strip()
        for b in window["blocks"]:
            self.label(b["addr"], {"rex.window.label": label, "rex.window": ""})
        if not self.rename_window_app("tab.rename", window["raw"], label) and window["managed"]:
            def change(doc):
                _, tab = rexlayout.find_tab(doc, window["raw"])
                if tab:
                    tab["name"] = label
            self.edit(change)
        return {}

    def session_set_block_label(self, args):
        if not args.get("block_id"):
            raise Failure("bad_request: block_id is required")
        label = str(args.get("label") or "").strip()
        if len(label) > 128:
            raise Failure("bad_request: a label has at most 128 characters")
        self.label(self.resolve(args["block_id"]), {"rex.label": label})
        self.revision += 1
        return {"revision": self.revision}

    def two_blocks(self, args, first, second):
        a, b = self.resolve(args.get(first)), self.resolve(args.get(second))
        world = self.world()
        blocks = {x["addr"]: x for x in world.blocks}
        return blocks[a], blocks[b]

    def session_move_block(self, args):
        if not args.get("anchor_block_id"):
            args = dict(args, anchor_block_id=args.get("anchor_id"))
        block, anchor = self.two_blocks(args, "block_id", "anchor_block_id")
        direction, side = args.get("direction") or "horizontal", args.get("side") or "after"
        if direction not in ("horizontal", "vertical") or side not in ("before", "after"):
            raise Failure("bad_request: direction is horizontal or vertical, side is before or after")
        if block["addr"] == anchor["addr"]:
            raise Failure("bad_request: a block cannot be moved next to itself")
        if not anchor["window"]:
            raise Failure("conflict: the anchor is not in a window")
        ratio = self.ratio(args.get("ratio"))
        where = WHERE[direction, side]
        session, window = anchor["session"], anchor["window"]

        def change(doc):
            rexlayout.still(self.place(doc, session), block["addr"])
            return rexlayout.insert(doc, anchor["addr"], block["addr"], where, ratio if side == "before" else 1 - ratio)

        _, version = self.edit(change)
        self.label(block["addr"], {"herdr.space": session["raw"], "herdr.tab": window["raw"], rexlayout.L_DETACHED: ""})
        return {"revision": version}

    def session_swap_blocks(self, args):
        a, b = self.two_blocks(args, "block_id", "other_block_id")
        if not a["window"] or not b["window"] or a["session"]["raw"] != b["session"]["raw"]:
            raise Failure("conflict: both blocks must be placed in one session")

        def change(doc):
            self.place(doc, a["session"])
            rexlayout.swap(doc, a["addr"], b["addr"])

        _, version = self.edit(change)
        self.label(a["addr"], {"herdr.tab": b["window"]["raw"]})
        self.label(b["addr"], {"herdr.tab": a["window"]["raw"]})
        return {"revision": version}

    def session_detach_block(self, args):
        addr = self.resolve(args.get("block_id"))
        block = next(b for b in self.world().blocks if b["addr"] == addr)
        if not block["window"]:
            return {}
        raw = block["session"]["raw"]

        def change(doc):
            self.place(doc, block["session"])
            rexlayout.remove(doc, addr)

        self.label(addr, {"herdr.space": "", "herdr.tab": "", rexlayout.L_DETACHED: raw, rexlayers.L_LAYER: ""})
        _, version = self.edit(change)
        return {"revision": version}

    def session_move_window(self, args):
        if not args.get("window_id"):
            raise Failure("bad_request: window_id is required")
        _, session, window = self.window_in(args)
        before = args.get("before_window_id")
        others = [w for w in session["windows"] if w is not window]
        if before and not any(w["id"] == before for w in others):
            raise Failure("not_found: no window " + str(before))

        def change(doc):
            self.place(doc, session)
            _, tab = rexlayout.find_tab(doc, window["raw"])
            if tab is None:
                raise rexlayout.LayoutError("the window is closed")
            space = rexlayout.find_space(doc, session["raw"])
            space["tabs"].remove(tab)
            at = next((i for i, t in enumerate(space["tabs"]) if "window:" + t["id"] == before), len(space["tabs"]))
            space["tabs"].insert(at, tab)

        _, version = self.edit(change)
        return {"revision": version}

    def session_transfer_window(self, args):
        for key in ("window_id", "to_session_id"):
            if not args.get(key):
                raise Failure("bad_request: %s is required" % key)
        world, session, window = self.window_in(args)
        _, raw, _ = self.target({"session_id": args["to_session_id"]})
        there = next((s for s in world.sessions if s["raw"] == raw), None)
        if there is session:
            raise Failure("bad_request: the window is already in that session")
        before = args.get("before_window_id")
        if before and not any(w["id"] == before for w in (there["windows"] if there else [])):
            raise Failure("not_found: no window " + str(before))
        waits = None if there else self.waiting().get(raw)
        if not there and not waits:
            raise Failure("session_not_found: no session " + str(args["to_session_id"]))
        label = there["label"] if there else waits["label"]
        floating = [b for x in self.layers_of(world, session) if x["window"] == window["raw"] for b in x["blocks"]]

        def change(doc):
            self.place(doc, session, there)
            if there and rexlayout.find_space(doc, raw) is None:
                raise rexlayout.LayoutError("the session is closed")
            elif rexlayout.find_space(doc, raw) is None:
                doc["spaces"].append({"id": raw, "name": label, "folder": (rexlayout.find_space(doc, session["raw"]) or {}).get("folder") or "",
                                      "machine": None, "tabs": []})
            tabs = rexlayout.find_space(doc, raw)["tabs"]
            at = next((i for i, t in enumerate(tabs) if "window:" + t["id"] == before), None)
            rexlayout.move_tab(doc, window["raw"], raw, at)

        _, version = self.edit(change)
        for b in window["blocks"]:
            self.label(b["addr"], {"herdr.space": raw, "rex.session": label})
        for b in floating:
            self.label(b["addr"], {rexlayout.L_DETACHED: raw})
        if waits:
            self.wait_for_window(raw, None)
        if args.get("focus") and self.window:
            self.show_moved(raw, window["raw"])
        return {"revision": version}

    def show_moved(self, raw, tab):
        clientactions.select(self, {"session_id": "session:" + raw, "window_id": "window:" + tab},
                             lambda command, params: self.herdr(["do", command, json.dumps(params)]))

    def move_to_new_window(self, addr):
        """a pane into a window of its own, after the one it was in"""
        block = next((b for b in self.world().blocks if b["addr"] == addr), None)
        window, session = (block or {}).get("window"), (block or {}).get("session")
        if not window:
            raise Failure("conflict: the pane is not in a window's layout")
        if len(window["blocks"]) == 1:
            raise Failure("conflict: the pane already has a window of its own")
        tab = rexlayout.new_id("tb")

        def change(doc):
            rexlayout.still(self.place(doc, session), addr)
            space, old = rexlayout.find_tab(doc, window["raw"])
            if old is None:
                raise rexlayout.LayoutError("the window is closed")
            at = space["tabs"].index(old) + 1
            rexlayout.remove(doc, addr)
            space["tabs"].insert(at, {"id": tab, "name": "", "root": {"id": tab, "type": "row", "children": [rexlayout._leaf(addr)]}})

        self.edit(change)
        self.label(addr, {"herdr.tab": tab, "rex.window.label": "", "rex.window": ""})
        self.show_moved(session["raw"], tab)
        self.focus_made(addr)

    def session_resize_pane(self, args):
        axis = args.get("direction")
        if axis not in ("horizontal", "vertical"):
            raise Failure("bad_request: direction is horizontal or vertical")
        if args.get("ratio") is None:
            raise Failure("bad_request: a ratio is required")
        ratio = self.ratio(args["ratio"])
        a, b = self.two_blocks(args, "before_block_id", "after_block_id")
        if not a["session"]:
            raise Failure("conflict: the block is not in a window")

        def change(doc):
            self.place(doc, a["session"])
            rexlayout.set_ratio(doc, a["addr"], b["addr"], axis, ratio)

        _, version = self.edit(change)
        self.revision += 1
        return {"revision": version}

    def type_text(self, addr, data):
        body = data[:-1] if data[-1:] in ("\r", "\n") else None
        if body and not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", body):
            self.core.call("terminal.send", {"terminal": addr, "text": body, "force": True})
            return
        if "terminal_write" in self.features:
            self.core.call("terminal.write", {"terminal": addr, "parts": [{"text": data}], "force": True})
            return
        keys = []
        for ch in data:
            if ch in CONTROL_KEYS:
                keys.append(CONTROL_KEYS[ch])
            elif ord(ch) < 32:
                keys.append("ctrl+" + chr(ord(ch) + 96))
            elif re.fullmatch(r"[A-Za-z0-9]", ch):
                keys.append(ch)
            else:
                raise Failure("dactyl-core types text only as a paste followed by enter, and cannot press " + repr(ch))
        if keys:
            self.core.call("terminal.keys", {"terminal": addr, "keys": keys})

    def format_screen(self, addr, a):
        kind = a.get("format", "text")
        if kind not in ("text", "html", "vt"):
            raise Failure("bad_request: format is text, html or vt")
        screen_only = isinstance(a.get("area"), dict)
        params = {"terminal": addr, "lines": 0 if screen_only else int(a.get("lines") or 2000)}
        if "read_formats" in self.features:
            params.update(format=kind, unwrap=bool(a.get("unwrap")))
        elif kind != "text":
            self.need_feature("read_formats", "format " + kind)
        r = self.core.call("terminal.read", params)
        if kind != "text" and r.get("format") != kind:
            raise Failure("that machine's dactyl-core is too old for format " + kind)
        text = r.get("text") or ""
        if a.get("trim"):
            text = text.rstrip("\n ")
        out = {"content": text, "format": kind}
        most = a.get("max_bytes")
        if isinstance(most, (int, float)) and most > 0:
            size, out["content"] = len(text.encode()), termstate.Blobs.cut(text.encode(), min(int(most), termstate.Blobs.MOST))
            out.update(total=size, eof=len(out["content"].encode()) == size)
            if not out["eof"]:
                out["id"] = self.blobs.keep(addr, text)
        return out

    def write_input(self, addr, name, a):
        if name == "write":
            if not isinstance(a.get("data"), str):
                raise Failure("bad_request: write takes data")
            parts = [{"text": a["data"]}]
        else:
            parts = a.get("parts") or []
        if "terminal_write" in self.features:
            sent = [{k: p[k] for k in ("text", "paste", "key", "action") if p.get(k) is not None} for p in parts]
            self.core.call("terminal.write", {"terminal": addr, "parts": sent, "force": True})
            return {}
        if name == "write":
            self.type_text(addr, a["data"])
            return {}
        i = 0
        while i < len(parts):
            part = parts[i]
            following = parts[i + 1] if i + 1 < len(parts) else {}
            text = part.get("paste") if part.get("paste") is not None else part.get("text")
            if text is not None and following.get("key") == "enter":
                self.type_text(addr, str(text) + "\r")
                i += 2
                continue
            if text is not None:
                self.type_text(addr, str(text))
            elif part.get("key"):
                self.core.call("terminal.keys", {"terminal": addr, "keys": [str(part["key"])]})
            i += 1
        return {}

    def lua_method(self, path, found, name, creator, args):
        """a method of the lua block in that terminal, over the block's own socket"""
        import plugins
        own = plugins.creator_of(found["flavor"])[0]
        if creator not in (None, own):
            raise Failure("not_found: that is a %s block, not %s" % (own, creator))
        if name.startswith(own + "."):
            name = name[len(own) + 1:]
        try:
            reply = blockapi.ask(path, {"method": name, "args": args, "client_id": self.boot.get("client_id")}, 35)
        except (OSError, ValueError):
            raise Failure("no answer from the block, it may be waiting for input")
        if not reply:
            raise Failure("not_found: the block is gone")
        if not reply.get("ok"):
            raise Failure("%s: %s" % (reply.get("code") or "internal", reply.get("error")))
        return reply.get("result")

    def block_method(self, args):
        addr = self.resolve(args.get("block_id"))
        creator = args.get("creator")
        name = str(args.get("method") or "")
        a = args.get("args") or {}
        path, found = (None, None) if self.machine else blockapi.find(addr)
        short = name.rpartition(".")[2]
        if path and found.get("api") and creator != TERMINAL and not name.startswith(TERMINAL + ".") and (
                short in found["api"].get("methods", {}) or short not in TERMINAL_METHODS):
            return self.lua_method(path, found, name, creator, a)
        if creator not in (None, TERMINAL):
            raise Failure("not_found: " + addr + " is a " + TERMINAL + " block, not " + str(creator))
        if name.startswith(TERMINAL + "."):
            name = name[len(TERMINAL) + 1:]
        if name not in TERMINAL_METHODS:
            raise Failure("method_not_found: a terminal has no method named " + name)
        if name == "format":
            return self.format_screen(addr, a)
        if name in ("write", "input"):
            return self.write_input(addr, name, a)
        if name in ("reset", "clear"):
            self.need_feature("screen_control", "terminal." + name)
            self.core.call("terminal." + name, {"terminal": addr})
            return {}
        if name == "resize":
            self.need_feature("screen_control", "terminal.resize")
            cols, rows = a.get("columns") or a.get("cols"), a.get("rows")
            if not isinstance(cols, int) or not isinstance(rows, int):
                raise Failure("bad_request: resize takes columns and rows")
            r = self.core.call("terminal.resize", {"terminal": addr, "cols": cols, "rows": rows})
            return {"columns": r["cols"], "rows": r["rows"]}
        if name == "set_theme":
            self.need_feature("screen_control", "terminal.set_theme")
            theme = a.get("theme") if isinstance(a.get("theme"), dict) else a
            colors = {k: theme[k] for k in ("foreground", "background", "cursor") if theme.get(k) is not None}
            if not colors:
                raise Failure("set_theme: dactyl-core sets foreground, background and cursor only, as #rrggbb")
            self.core.call("terminal.set_theme", {"terminal": addr, **colors})
            return {}
        if name == "blob_read":
            got = self.blobs.read(addr, a)
            if isinstance(got, str):
                raise Failure(got)
            return got
        if name == "modes":
            self.need_feature("terminal_modes", "terminal.modes")
            r = self.core.call("terminal.modes", {"terminal": addr})
            return {"alt_screen": r.get("alt_screen"), "modes": r.get("modes") or []}
        if name == "program_resume_records":
            self.need_feature("resume_records", "terminal.program_resume_records")
            r = self.core.call("terminal.resume_records", {"terminal": addr})
            return {"records": r.get("records") or []}
        if name == "clipboard_read":
            got = self.copies.read(addr, a)
            if isinstance(got, str):
                raise Failure("not_found: this script heard no such copy. one reads the copies made while it listens for terminal.clipboard_written"
                              if got.startswith("not_found") else got)
            return got
        t = self.core.call("terminal.get", {"terminal": addr})
        fg = t.get("foreground") or {}
        if name == "ports":
            try:
                return self.ports_of([dict(t, address=addr)])[addr]
            except (OSError, subprocess.SubprocessError) as e:
                raise Failure("not_supported: " + str(e))
        if name == "list_dir":
            if not termstate.local(t):
                raise Failure("not_supported: folders are listed only for a terminal of this machine")
            import termlists
            got = termlists.list_dir(t, a)
            if isinstance(got, str):
                raise Failure(got)
            return got
        if name == "process":
            out = termstate.process(t)
            # rex gives no arguments. scripts written for dactyl read them
            if out.get("child"):
                out["child"]["argv"] = rexlayout.unwrapped(t.get("argv"))
            if out.get("foreground") and fg.get("argv"):
                out["foreground"]["argv"] = fg["argv"]
            return out
        if name == "input_mode":
            out = termstate.input_mode(t)
            if out is None:
                raise Failure("not_supported: the input mode is read from the terminal's device, which is not on this machine or is gone")
            return out
        if name == "pwd":
            return {"pwd": fg.get("cwd") or t.get("cwd")}
        if name == "title":
            return {"title": t.get("title") or ""}
        if name == "size":
            return {"columns": t.get("cols"), "rows": t.get("rows")}
        if name == "program_status":
            return {"records": termstate.records(t)}
        raise Failure("terminal." + name + " is not possible yet: dactyl-core has no such call")

    def ports_of(self, terminals):
        if self.port_lists is None:
            import termlists
            self.port_lists = termlists.Ports()
        return self.port_lists.scan(terminals)

    def holds_pastes(self, addr):
        if not {"terminal_modes", "terminal_write"} <= set(self.features):
            return False
        modes = self.core.call("terminal.modes", {"terminal": addr}).get("modes") or []
        return any(m.get("mode") == 2004 and m.get("on") for m in modes)

    def block_event(self, args):
        addr = self.resolve(args.get("block_id"))
        ev = args.get("event") or {}
        payload = ev.get("payload") or {}
        if ev.get("type") == "paste":
            text = str(payload.get("text") or "")
            if not self.holds_pastes(addr):
                text = pastes.unmarked(text)
                if text is None:
                    raise Failure("paste_refused: " + pastes.REFUSED)
            if not text:
                return {}
            if "terminal_write" in self.features:
                self.core.call("terminal.write", {"terminal": addr, "parts": [{"paste": text}], "force": True})
            else:
                self.type_text(addr, text)
            return {}
        if ev.get("type") == "key":
            if not (payload.get("key") or payload.get("keybinding")):
                raise Failure("bad_request: a key event needs a key")
            typed = keyevent.typed(payload)
            if typed and "text" in typed:
                self.type_text(addr, typed["text"])
            elif typed:
                self.core.call("terminal.keys", {"terminal": addr, "keys": [typed["key"]]})
            return {}
        raise Failure("bad_request: dactyl-core takes paste and key events only")

    def herdr(self, argv):
        env = dict(os.environ)
        env.setdefault("HERDR_APP_HOME", os.path.expanduser("~/.herdr-app-dactyl"))
        try:
            r = subprocess.run([self.herdr_app] + argv, env=env, capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Failure("the window did not answer: " + str(e))
        if r.returncode != 0:
            raise Failure((r.stderr or r.stdout).strip() or "the window refused " + " ".join(argv))
        return r.stdout

    def need_window(self, what):
        if not self.window:
            raise Failure(what + " needs the window: pass --window or set DACTYL_LUA_WINDOW=1")

    def listing(self):
        try:
            return json.loads(self.herdr(["ls"]))
        except ValueError:
            raise Failure("the window's listing could not be read")

    def focused_terminal(self):
        pane = self.shown().get("focused_pane")
        for space in self.listing().get("spaces") or [] if pane else []:
            for tab in space.get("tabs") or []:
                for term in tab.get("terminals") or []:
                    if term.get("pane") == pane:
                        return term.get("terminal")
        return None

    def pane_of(self, addr, wait=3):
        # a window takes a moment to show a terminal that just started
        end = time.monotonic() + wait
        while True:
            for space in self.listing().get("spaces") or []:
                for tab in space.get("tabs") or []:
                    for term in tab.get("terminals") or []:
                        if term.get("terminal") == addr:
                            return term.get("pane"), tab.get("id")
            if time.monotonic() > end:
                raise Failure("not_found: the window shows no pane for " + addr)
            time.sleep(0.1)

    def window_call(self, name, args):
        self.need_window("session." + name)
        wrap = bool(args.get("wrap"))
        if name == "focus_block":
            addr = self.resolve(args.get("block_id"))
            block = next((b for b in self.world().blocks if b["addr"] == addr), None)
            layer = rexlayers.parse(block) if block else None
            if layer:
                return self.session_set_layer_state({"session_id": block["rec"]["labels"][rexlayout.L_DETACHED],
                                                     "layer_id": layer["id"], "state": "normal", "focus": True})
            self.herdr(["do", "pane.focus", json.dumps({"terminal": addr})])
        elif name == "zoom_block":
            if args.get("block_id") and args.get("window_id"):
                raise Failure("bad_request: send block_id or window_id, not both")
            if args.get("block_id"):
                addr = self.resolve(args["block_id"])
            else:
                _, _, window = self.window_in(args)
                addr = self.current_in(window)
            pane, tab = self.pane_of(addr)
            if args.get("zoom") is not None and (self.zoomed(tab) == pane) == bool(args["zoom"]):
                return {}
            self.herdr(["do", "pane.zoom", json.dumps({"pane": pane})])
        elif name == "focus_direction":
            direction = {"above": "up", "below": "down"}.get(args.get("direction"), args.get("direction"))
            if direction not in ("left", "right", "up", "down"):
                raise Failure("bad_request: direction is left, right, above or below")
            if not wrap:
                self.herdr(["do", "pane.go", json.dumps({"direction": direction})])
                return {}
            world, _, window = self.window_in(args)
            root = (world.doc_tabs.get(window["raw"]) or {}).get("root") or {}
            there = rexlayout.neighbor(root, self.current_in(window),
                                       {"up": "above", "down": "below"}.get(direction, direction), wrap=True)
            if there:
                self.herdr(["do", "pane.focus", json.dumps({"terminal": there})])
        elif name in ("focus_next_pane", "focus_previous_pane"):
            _, _, window = self.window_in(args)
            order = [b["addr"] for b in window["blocks"]]
            there = order.index(self.current_in(window)) + (1 if name == "focus_next_pane" else -1)
            if 0 <= there < len(order) or wrap:
                self.herdr(["do", "pane.focus", json.dumps({"terminal": order[there % len(order)]})])
        elif name == "focus_window":
            if not args.get("window_id"):
                raise Failure("bad_request: window_id is required")
            _, _, window = self.window_in(args)
            self.herdr(["do", "tab.select", json.dumps({"id": window["raw"]})])
        else:
            _, session, window = self.window_in({k: v for k, v in args.items() if k != "window_id"})
            windows = session["windows"]
            there = windows.index(window) + (1 if name == "focus_next_window" else -1)
            if 0 <= there < len(windows) or wrap:
                self.herdr(["do", "tab.select", json.dumps({"id": windows[there % len(windows)]["raw"]})])
        return {}

    def current_in(self, window):
        pane = self.shown().get("focused_pane")
        for b in window["blocks"]:
            try:
                if pane and self.pane_of(b["addr"], 0)[0] == pane:
                    return b["addr"]
            except Failure:
                pass
        return window["blocks"][0]["addr"]

    def zoomed(self, tab):
        return viewstate.tab_state(viewstate.read("view.json"), tab).get("zoomed")

    def as_client(self):
        if self.script is None:
            import scriptclient
            self.script = scriptclient.Script(self)
        return self.script

    def client_set_label(self, args):
        import scriptclient
        label = scriptclient.label_of(args.get("label"), Failure)
        # rex.client fills in the client the script acts for
        if args.get("client_id") not in (None, clientactions.WINDOW, self.script.ident if self.script else None):
            raise Failure("bad_request: a script can only label itself")
        if label or self.script:
            self.as_client().record["label"] = label
            self.script.save()
        return {}

    def client_reply(self, args):
        if not self.script:
            raise Failure("not_found: nothing waits for the call %s" % args.get("call_id"))
        return self.script.reply(args)

    def client_perform(self, args):
        if str(args.get("client_id")).startswith("client:lua-"):
            import scriptclient
            return scriptclient.perform(self, args)
        if not self.window:
            raise Failure("no client: " + str(args.get("action")) + " needs the window, pass --window or set DACTYL_LUA_WINDOW=1",
                          bool(args.get("queued")))
        action = args.get("action")
        if args.get("queued") and isinstance(action, str) and "." in action and action not in CLIENT_ACTIONS and action not in clientactions.OWN:
            print("[warn] skipped %s: the window has no such action" % action, file=sys.stderr)
            return {}
        if action not in CLIENT_ACTIONS and isinstance(action, str) and action and "." not in action:
            return self.client_action({k: v for k, v in args.items() if k in ("action", "args", "session_id", "block_id", "origin")})
        return clientactions.perform(self, CLIENT_ACTIONS, args, Failure)

    def client_action(self, args):
        """an action of the configuration file, run as rex do runs it, or a block's method"""
        action, given = args.get("action"), args.get("args") or {}
        if not isinstance(action, str) or not action or not isinstance(given, dict):
            raise Failure("bad_request: action is a name and args an object")
        if args.get("origin") not in (None, "", "key", "palette", "api"):
            raise Failure("bad_request: origin is key, palette or api")
        if action in CLIENT_ACTIONS or action in clientactions.OWN:
            raise Failure("not_found: %s is the window's own action, use client.perform" % action)
        if "." in action:
            creator, _, method = action.rpartition(".")
            block = args.get("block_id") or self.focused_terminal()
            if not block:
                raise Failure("conflict: no block has focus")
            return {"result": self.block_method({"block_id": block, "creator": creator, "method": method, "args": given})}
        path = self.config_path()
        argv = [sys.executable, "-B", os.path.join(HERE, "dactyl-lua"), "do", action, "--args", "-", "--origin", args.get("origin") or "api"]
        for flag, key in (("-s", "session_id"), ("-b", "block_id")):
            argv += [flag, str(args[key])] if args.get(key) else []
        argv += ["--window"] if self.window else []
        env = {**os.environ, "DACTYL_LUA_HERDR_APP": self.herdr_app, **({"DACTYL_LUA_CONFIG": path} if path else {})}
        for name in ("DACTYL_LUA_IN", "DACTYL_LUA_OUT"):
            env.pop(name, None)
        if hasattr(self, "box"):
            done = self.op_exec({"argv": argv, "opts": {"stdin": json.dumps(given), "env": env}})
            code, out, err = done["code"], done["stdout"], done["stderr"]
        else:
            done = subprocess.run(argv, input=json.dumps(given), env=env, capture_output=True, text=True)
            code, out, err = done.returncode, done.stdout, done.stderr
        if code != 0:
            text = err.strip().rpartition("Error: ")[2] or "the action failed"
            missing = re.match(r"no action named|no configuration file found", text)
            raise Failure(("not_found: " if missing else "") + text)
        try:
            # what the action printed comes before its result
            return {"result": json.loads(out.strip().rpartition("\n")[2])} if out.strip() else {}
        except ValueError:
            return {}

    def declare(self, actions):
        """what this script answers when another one asks"""
        # an empty lua table arrives as {}
        actions = [] if actions == {} else actions
        if not isinstance(actions, list) or not all(isinstance(a, dict) and isinstance(a.get("name"), str) for a in actions):
            raise Failure("bad_request: actions is a list of actions, each with a name")
        script = self.as_client()
        script.record["actions"] = {a["name"]: {"title": str(a.get("title") or a["name"]), "args_schema": a.get("args") or {"type": "object"}} for a in actions}
        script.save()

    def client_keymap(self, args=None):
        import plugins
        if (args or {}).get("actions") is not None:
            self.declare(args["actions"])
        path = self.config_path()
        return serverinfo.keymap(plugins.report(path) if path and os.path.isfile(path) else {}, path)


def window_command(action, given):
    """for a key: the window command of a rex client action and its arguments, () when the host has to do it, None for no such action"""
    if action in clientactions.OWN or clientactions.by_host(action, given):
        return ()
    return clientactions.window_params(CLIENT_ACTIONS, action, given) if action in CLIENT_ACTIONS else None


herdr_key = rexkeys.window_key
binding_id = rexkeys.binding_id


def window_label(labels):
    return labels.get("rex.window.label") or labels.get("rex.window") or ""


def current_block():
    addr = os.environ.get("DC_TERMINAL_ID")
    sock = os.environ.get("DC_TERMINAL_SOCKET")
    if not addr or not sock:
        return None
    return "block:" + addr if os.path.realpath(sock) == blockapi.core_path() else None


USAGE = """dactyl-lua - run lua scripts written for rex against dactyl-core

usage:
  dactyl-lua do (ACTION | SCRIPT | -e CODE | -) [KEY=VALUE...]
  dactyl-lua run NAME [KEY=VALUE...]     a script from the scripts folder, or a path
  dactyl-lua scripts                     list the scripts folder
  dactyl-lua actions [--json]            actions the configuration file defines
  dactyl-lua keymap [--json|--keys-json] key bindings the configuration file makes
  dactyl-lua sync-keys                   put those bindings in the window's keys.json, except on keys it already uses
  dactyl-lua config check [PATH] [--json] load a configuration file and report on it
  dactyl-lua config reload [--json]      have running blocks and plugins read it again
  dactyl-lua resume-rules                print the file's resume.trust settings as rules for dactyl-core's config.toml
  dactyl-lua palette [--out FILE]        write the action list the dactyl-scripts mod reads

options for do and run:
  --args JSON|@FILE|-   arguments as one json object
  -s, --session NAME    the session calls default to: its label or id
  -b, --block BLOCK     the block the script acts on (default: the terminal it runs in)
  -a, --action NAME     run the action NAME that the file defines
  --key ID              run the binding with this id from the configuration file
  --origin ORIGIN       reported as ctx.origin (default cli)
  --all                 hear events from every session
  --for DURATION        stop listening after 30s, 10m, 1h
  --timeout DURATION    how long one call may take
  --fail-fast           exit at the first handler or timer that fails
  --json                indent the printed result
  --window              also send focus, zoom and client actions to the window

folders:
  scripts   $DACTYL_LUA_SCRIPTS, else ~/.config/dactyl/scripts
  config    $DACTYL_LUA_CONFIG, $REX_CONFIG, ~/.config/dactyl/init.lua, ~/.config/rex/init.lua
"""


def parse_do(argv):
    o = {"args": {}, "pairs": [], "raw": {}, "target": None, "code": None, "action": None, "origin": "cli", "block": None,
         "session": None, "all": False, "for": None, "fail_fast": False, "pretty": False, "key": None,
         "window": os.environ.get("DACTYL_LUA_WINDOW") == "1"}
    i = 0

    def value():
        nonlocal i
        i += 1
        if i >= len(argv):
            die(argv[i - 1] + " needs a value")
        return argv[i]

    while i < len(argv):
        a = argv[i]
        if a == "--args":
            v = value()
            text = sys.stdin.read() if v == "-" else open(v[1:]).read() if v.startswith("@") else v
            try:
                o["args"] = json.loads(text)
            except ValueError as e:
                die("--args is not valid json: " + str(e))
            if not isinstance(o["args"], dict):
                die("--args takes a json object")
        elif a in ("-s", "--session"):
            o["session"] = value()
        elif a in ("-b", "--block"):
            o["block"] = value()
        elif a in ("-e", "--eval"):
            o["code"] = value()
        elif a in ("-a", "--action"):
            o["action"] = value()
        elif a == "--key":
            o["key"] = value()
        elif a == "--origin":
            o["origin"] = value()
        elif a == "--timeout":
            Conn.limit = duration(value(), a)
        elif a == "--for":
            o["for"] = duration(value())
        elif a == "--all":
            o["all"] = True
        elif a == "--fail-fast":
            o["fail_fast"] = True
        elif a == "--json":
            o["pretty"] = True
        elif a == "--window":
            o["window"] = True
        elif a == "-" and o["target"] is None and o["code"] is None:
            o["code"] = sys.stdin.read()
        elif a.startswith("-") and a != "-":
            die("unknown option " + a)
        elif o["target"] is None and o["code"] is None and o["key"] is None and "=" not in a.split("/")[-1]:
            o["target"] = a
        elif "=" in a:
            k, v = a.split("=", 1)
            o["pairs"].append((k, typed(v)))
            o["raw"][k] = v
        else:
            die("unexpected argument " + a)
        i += 1
    for k, v in o["pairs"]:
        o["args"][k] = v
    return o


def run_do(argv, by_name=False):
    o = parse_do(argv)
    host = Host(o)
    try:
        if o["block"]:
            o["block"] = "block:" + host.resolve(o["block"])
        session_id = host.session_id
    except Failure as e:
        die(str(e))
    boot = {
        "mode": "script", "kind": "script", "args": o["args"], "raw": o["raw"], "session_id": session_id,
        "fail_fast": o["fail_fast"], "pretty": o["pretty"], "origin": o["origin"], "config": config_file(),
        "client_id": os.environ.get("DACTYL_LUA_CLIENT") or (clientactions.WINDOW if o["window"] else None),
    }
    target = o["target"]
    if by_name and target and not os.path.isfile(target):
        found = os.path.join(scripts_dir(), target if target.endswith(".lua") else target + ".lua")
        if not os.path.isfile(found):
            die("no script named " + target + " in " + scripts_dir())
        target = found
    if o["code"] is not None:
        boot["source"] = {"code": o["code"], "name": "script"}
    elif o["key"]:
        boot.update({"mode": "config", "kind": "action", "binding": o["key"], "origin": "key"})
    elif target is None:
        sys.stderr.write(USAGE)
        sys.exit(2)
    elif by_name or target.endswith(".lua") or "/" in target:
        if not os.path.isfile(target):
            die("no such file: " + target)
        boot["source"] = {"file": os.path.abspath(target)}
    else:
        boot.update({"mode": "config", "kind": "action", "action": target})
    if o["action"]:
        boot["action"] = o["action"]
        boot["mode"] = "config"
    if boot["kind"] == "action" and not boot["config"] and "." not in (boot.get("action") or ""):
        die("no configuration file found, so there is no action named " + str(boot.get("action") or o["key"]))
    boot["block_id"] = o["block"] or current_block()
    host.run(boot)


def run_report(path, show):
    # what the file prints goes to stderr, stdout is for what the command says
    sys.stdout.flush()
    stdout = os.dup(1)
    os.dup2(2, 1)

    def on_report(summary):
        os.dup2(stdout, 1)
        show(summary)

    host = Host({"on_report": on_report})
    host.run({"mode": "config", "kind": "report", "config": path, "session_id": None})


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        sys.stdout.write(USAGE)
        return
    cmd, rest = argv[0], argv[1:]
    if cmd == "do":
        return run_do(rest)
    if cmd == "run":
        return run_do(rest, by_name=True)
    if cmd == "scripts":
        folder = scripts_dir()
        names = sorted(n[:-4] for n in os.listdir(folder) if n.endswith(".lua")) if os.path.isdir(folder) else []
        if "--json" in rest:
            print(json.dumps({"folder": folder, "scripts": names}))
        else:
            print("\n".join(names) if names else "no scripts in " + folder)
        return
    path = config_file()
    if cmd == "config" and rest[:1] == ["reload"]:
        import plugins
        result = plugins.reload(path)
        home = os.environ.get("HERDR_APP_HOME") or os.path.expanduser("~/.herdr-app-dactyl")
        if os.path.isfile(os.path.join(home, "keys.json")):
            subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-lua"), "sync-keys"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if "--json" in rest:
            print(json.dumps(result))
        else:
            print("generation: %d" % result["generation"])
            for d in result["diagnostics"]:
                print("%s %s: %s" % (d["severity"], d["source"], d["message"]))
        if any(d["severity"] == "error" for d in result["diagnostics"]):
            sys.exit(1)
        return
    if cmd == "config" and rest[:1] == ["check"]:
        as_json = "--json" in rest
        named = [a for a in rest[1:] if a != "--json"]
        if named:
            path = named[0]

        def show(s):
            # arguments, environment and settings may hold secrets
            found = [{"name": p["name"], "program": (p.get("command") or [""])[0], "enabled": p["enabled"],
                      "source": p["source"], **{k: p[k] for k in ("module", "module_file") if p.get(k)}}
                     for p in s.get("plugins") or []]
            if as_json:
                issues = s.get("issues") or []
                print(json.dumps({"path": path, "exists": True, "bindings": len(s.get("bindings") or []),
                                  "removals": s.get("removals") or 0, "modes": len(s.get("modes") or []),
                                  "actions": len(s.get("actions") or []), "settings": len(s.get("settings") or []),
                                  "hosts": len(s.get("hosts") or []), "plugins": found, "issues": issues,
                                  "plugins_incomplete": any(i["level"] == "error" for i in issues),
                                  "diagnostics": [{"severity": i["level"], "source": i["at"], "message": i["text"]} for i in issues]}))
                sys.stdout.flush()
                os._exit(1 if any(i["level"] == "error" for i in issues) else 0)
            print("path: " + str(path))
            print("exists: " + ("yes" if path and os.path.isfile(path) else "no"))
            print("bindings: %d" % len(s.get("bindings") or []))
            print("removals: %d" % (s.get("removals") or 0))
            print("modes: %d" % len(s.get("modes") or []))
            print("actions: %d" % len(s.get("actions") or []))
            print("settings: %d" % len(s.get("settings") or []))
            print("hosts: %d" % len(s.get("hosts") or []))
            import resumerules
            usable = [r for _, r in resumerules.rules(s.get("settings")) if not isinstance(r, str)]
            if usable:
                print("resume rules: %d, not in use until they are in dactyl-core's config.toml. see dactyl-lua resume-rules" % len(usable))
            print("plugins: %d" % len(found))
            for p in found:
                what = "Lua module %s, %s" % (p["module"], p["module_file"]) if p.get("module") else p["program"]
                print("  %s: %s%s (%s)" % (p["name"], what, "" if p["enabled"] else ", disabled", p["source"]))
            errors = 0
            for issue in s.get("issues") or []:
                print("%s %s: %s" % (issue["level"], issue["at"], issue["text"]))
                errors += issue["level"] == "error"
            if errors:
                sys.stderr.write("Error: the configuration has errors\n")
                sys.stdout.flush()
                os._exit(1)

        if not path or not os.path.isfile(path):
            shown = path or os.path.join(config_home(), "dactyl", "init.lua")
            if as_json:
                print(json.dumps({"path": shown, "exists": False, "plugins": [], "issues": [], "plugins_incomplete": False,
                                  "diagnostics": []}))
                return
            print("path: " + shown)
            print("exists: no")
            return
        return run_report(path, show)
    if cmd == "layer":
        # the window's own controls on a floating layer
        try:
            Host({"window": True}).session_set_layer_state(
                {"session_id": rest[0], "layer_id": rest[1], "state": rest[2], "focus": rest[2] == "normal"})
        except (Failure, IndexError) as e:
            die(str(e))
        return
    if cmd == "resume-rules":
        import resumerules
        return run_report(path, lambda s: sys.stdout.write(resumerules.toml(s.get("settings")))) if path else None
    if cmd == "sync-keys":
        home = os.environ.get("HERDR_APP_HOME") or os.path.expanduser("~/.herdr-app-dactyl")

        def show(s):
            found = rexkeys.sync(home, {**s, "config": path}, window_command)
            print(json.dumps({"config": path, "bindings": len(found)}))

        return run_report(path, show) if path else show({})
    if cmd in ("actions", "keymap", "palette"):
        if not path and cmd != "palette" and "--json" not in rest:
            print("no configuration file found")
            return

        def show(s):
            actions = s.get("actions") or []
            names = {a["name"] for a in actions}
            if cmd == "actions":
                if "--json" in rest:
                    print(json.dumps(actions, indent=2))
                    return
                for a in actions:
                    spec = a.get("args") if isinstance(a.get("args"), dict) and "type" not in a["args"] else {}
                    print("%-24s %-32s %s" % (a["name"], a["title"], ", ".join(sorted(k + ("?" if v.endswith("?") else "") for k, v in spec.items()))))
                return
            flavors = [t["flavor"] for t in s.get("block_types") or []]
            entries = []
            for b in s.get("bindings") or []:
                e = dict(b)
                e["id"] = binding_id(b)
                e["keys"] = herdr_key(b["key"])
                if b.get("mode"):
                    e["command"] = None
                elif b.get("fn") or b.get("action") in names or b.get("action") in clientactions.OWN:
                    e["command"] = rexkeys.RUN_KEY + e["id"]
                elif b.get("action") in CLIENT_ACTIONS:
                    command, spec = CLIENT_ACTIONS[b["action"]]
                    values = [v for k, v in spec.items() if k.startswith("=")] + [
                        (b.get("args") or {}).get(k) for k in spec if not k.startswith("=") and (b.get("args") or {}).get(k) is not None]
                    e["command"] = command + "".join(":" + str(v) for v in values[:1])
                else:
                    e["command"] = None
                flavor = next((f for f in flavors if (b.get("action") or "").startswith(f + ".")), None)
                if flavor:
                    e["block_type"] = flavor
                entries.append(e)
            if cmd == "keymap":
                if "--keys-json" in rest:
                    print(json.dumps({"global": {e["keys"]: e["command"] for e in entries if e["command"]}}, indent=2))
                elif "--json" in rest:
                    print(json.dumps(entries, indent=2))
                else:
                    for e in entries:
                        where = e["command"] or ("in the block " + e["block_type"] if e.get("block_type") else "not bound in dactyl")
                        print("%-20s %-28s %s" % ((e["mode"] + "/" if e.get("mode") else "") + e["key"], e.get("action") or "(function)", where))
                return
            out = {"actions": actions, "bindings": [e for e in entries if e["command"] and e["command"].startswith(rexkeys.RUN_KEY)]}
            text = json.dumps(out, indent=2) + "\n"
            if "--out" in rest:
                target = rest[rest.index("--out") + 1]
                os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
                with open(target, "w") as f:
                    f.write(text)
            else:
                sys.stdout.write(text)

        if path is None:
            return show({})
        return run_report(path, show)
    die("unknown command " + cmd + "; see dactyl-lua --help", 2)
