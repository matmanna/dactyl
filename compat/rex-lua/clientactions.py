"""rex's client actions in the window: the arguments each takes, and the clients that are connected"""
import json
import os
import re
import time

import hostos
import rexhosts
import rexkeys
import rexlayout
import viewstate
from sandbox import which

WINDOW = "client:dactyl-window"
SIDES = ("left", "right", "up", "down")
SPLITS = ("right", "down", "left", "up", "auto")

# name -> type, with ? on an optional one. a tuple is a choice. actions that are not here take none
ARGS = {
    "client.block.reveal": {"block_id": "string"},
    "client.host.connect": {"host": "string"},
    "client.host.disconnect": {"host": "string"},
    "client.mode.enter": {"name": "string", "once": "boolean?"},
    "client.settings": {"section": "string?"},
    "client.scroll.lines": {"count": "integer"},
    "client.scroll.pages": {"count": "number"},
    "client.tab.goto": {"index": "integer"},
    "client.tab.move": {"direction": ("backward", "forward")},
    "client.tab.rename": {"name": "string?"},
    "client.theme.change": {"name": "string?"},
    "client.url.open": {"url": "string"},
    "pane.focus": {"direction": SIDES, "wrap": "boolean?"},
    "pane.move": {"direction": SIDES},
    "pane.rename": {"name": "string?"},
    "pane.resize": {"direction": SIDES, "amount": "number?"},
    "pane.send_key": {"key": "string"},
    "pane.split": {"direction": SPLITS},
    "session.new": {"name": "string?"},
    "session.rename": {"name": "string?"},
    "session.select": {"session_id": "string?", "window_id": "string?", "index": "integer?"},
}
# actions with no entry in the host's table of window commands
MODES = {"client.mode.enter", "client.mode.exit", "client.mode.exit_all"}
HOSTS = {"client.host.connect", "client.host.disconnect"}
OWN = {"client.config.reload", "client.host.connect", "client.host.disconnect", "client.url.open", "client.tab.move", "client.mode.enter", "client.mode.exit", "client.mode.exit_all",
       "client.tab.move_to_next_session", "client.tab.move_to_previous_session", "pane.balance", "pane.move_to_new_tab", "pane.new_floating"}
# the actions that can be told which block to act on, and how the window takes it
ON_PANE = {"pane.split", "pane.zoom", "pane.close", "pane.resize", "pane.rename", "pane.swap", "pane.go", "pane.focus"}
TYPES = {"string": lambda v: isinstance(v, str), "boolean": lambda v: isinstance(v, bool),
         "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
         "integer": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == int(v)}


def names(table):
    return sorted(set(table) | OWN)


def wrong(action, given):
    """what is wrong with an action's arguments, or None"""
    if not isinstance(given, dict):
        return "args must be an object"
    spec = ARGS.get(action, {})
    for key in sorted(given):
        if key not in spec:
            takes = ", ".join(sorted(spec))
            return "%s has no argument %r%s" % (action, key, "; it takes " + takes if takes else "; it takes none")
    for key, want in spec.items():
        optional = isinstance(want, str) and want.endswith("?")
        value = given.get(key)
        if value is None:
            if not optional:
                return "%s needs %s" % (action, key)
        elif isinstance(want, tuple):
            if value not in want:
                return "%s: %s is one of %s" % (action, key, ", ".join(want))
        elif not TYPES[want.rstrip("?")](value):
            return "%s: %s must be a %s" % (action, key, want.rstrip("?"))
    if action == "session.select" and not given.get("session_id") and given.get("index") is None:
        return "session.select needs session_id"
    if action == "pane.resize" and given.get("amount") is not None and given["amount"] <= 0:
        return "pane.resize: amount must be more than 0"
    if action == "client.url.open" and not re.match(r"[A-Za-z][A-Za-z0-9+.-]*:[^\s\x00-\x1f]+$", given["url"]):
        return "client.url.open: url must be an address with its scheme, such as https://example.com"
    return None


def schema(action):
    """an action's arguments as a json schema"""
    out, need = {}, []
    for key, want in ARGS.get(action, {}).items():
        if isinstance(want, tuple):
            out[key] = {"type": "string", "enum": list(want)}
        else:
            out[key] = {"type": want.rstrip("?")}
        if isinstance(want, tuple) or not want.endswith("?"):
            need.append(key)
    return {"type": "object", "properties": out, **({"required": need} if need else {}), "additionalProperties": False}


def by_host(action, given):
    """whether one window command is not enough for the action"""
    side = given.get("direction") if action == "pane.split" else None
    return side in ("left", "up", "auto") or action == "pane.resize" and given.get("amount") is not None or (
        action == "session.select" and bool(given.get("session_id")))


def window_params(table, action, given):
    """the window command for an action that maps to one, and its arguments"""
    command, spec = table[action]
    params = {}
    for source, target in spec.items():
        if source.startswith("="):
            params[source[1:]] = target
        elif given.get(source) is not None:
            params[target] = given[source]
    if command == "terminal.send_key" and "keys" in params:
        params["keys"] = rexkeys.window_key(str(params["keys"]))
    if str(params.get("terminal")).startswith("block:"):
        params["terminal"] = params["terminal"][6:]
    return command, params


def perform(host, table, args, failure):
    """client.perform: check the request as rex does, then have the window do it"""
    action, given = args.get("action"), args.get("args")
    given = {} if given is None else given
    if not isinstance(action, str) or not action or len(action.encode()) > 256:
        raise failure("bad_request: action is the name of an action, at most 256 bytes")
    client = args.get("client_id")
    if client not in (None, WINDOW, "window"):
        known = isinstance(client, str) and client.startswith("client:") and any(c["client_id"] == client for c in listed(host))
        raise failure(("not_supported: %s has no window to act in" if known else "not_found: no client %s") % client)
    if action not in table and action not in OWN:
        raise failure("not_supported: the window has no action " + action)
    bad = wrong(action, given)
    if bad:
        raise failure("bad_request: " + bad)
    given = {k: int(v) if isinstance(v, float) and v == int(v) else v for k, v in given.items() if v is not None}
    block = args.get("block_id")
    block = host.resolve(block) if block and action.startswith(("pane.", "client.scroll.")) else None

    def do(command, params):
        # a mod's own command takes no arguments
        host.herdr(["do", command] + ([] if command.startswith("dactyl-") else [json.dumps(params)]))

    if block and action == "pane.focus":
        do("pane.focus", {"terminal": block})
    if action == "client.url.open":
        open_url(host, given["url"], failure)
    elif action == "session.select" and given.get("session_id"):
        select(host, given, do)
    elif action in HOSTS:
        # the window shows every machine's sessions, and dactyl-core holds the lines
        if action == "client.host.connect":
            try:
                rexhosts.connect(host.core.call, host.host_named(given["host"]))
            except rexhosts.Unreached as e:
                raise failure("conflict: the host has not been reached: %s" % e)
    elif action in MODES:
        enter = "rex_mode-%s-%s" % ("once" if given.get("once") else "stay", given.get("name"))
        do("dactyl-topbar." + (enter if action == "client.mode.enter" else "rex_mode_exit"), {})
    elif action == "client.tab.move":
        do("tab.move", {"by": -1 if given["direction"] == "backward" else 1})
    elif action.startswith("pane.split") and (given.get("direction") or action[11:]) in ("left", "up", "auto"):
        if block:
            do("pane.focus", {"terminal": block})
        do("dactyl-topbar.split_" + (given.get("direction") or action[11:]), {})
    elif action == "pane.resize":
        resize(host, block or focused(host, failure), given["direction"], given.get("amount") or 5, failure)
    elif action == "client.config.reload":
        reload_config(host, failure)
    elif action.startswith("client.tab.move_to_"):
        to_neighbor(host, 1 if action.endswith("next_session") else -1, failure)
    elif action == "pane.move_to_new_tab":
        host.move_to_new_window(block or focused(host, failure))
    elif action == "pane.new_floating":
        new_floating(host, block)
    elif action == "pane.balance":
        balance(host, block or focused(host, failure), failure)
    elif action == "pane.focus" and given.get("wrap") is not False:
        host.window_call("focus_direction", {"session_id": session_of(host, block), "direction": given["direction"], "wrap": True})
    else:
        command, params = window_params(table, action, given)
        if block and command in ON_PANE:
            params["pane"] = host.pane_of(block)[0]
        elif block and command.startswith("terminal.") and command not in ("terminal.copy", "terminal.paste", "terminal.search"):
            params["terminal"] = block
        elif block:
            do("pane.focus", {"terminal": block})
        do(command, params)
    return {"performed_by": WINDOW}


def reload_config(host, failure):
    """as rex config reload does it: the running blocks, then the window's keys"""
    import subprocess
    import sys
    runner = os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl-lua")
    done = subprocess.run([sys.executable, "-B", runner, "config", "reload"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        wrong = [line for line in done.stdout.splitlines() if line.startswith("error ")] or done.stderr.strip().splitlines()[-1:]
        raise failure("refused: " + (wrong[0] if wrong else "the configuration was not read"))


def to_neighbor(host, step, failure):
    """the shown tab into the session after or before its own"""
    shown = host.shown()
    order = [s["raw"] for s in host.world().sessions]
    if shown.get("space") not in order or not shown.get("tab"):
        raise failure("refused: the window shows no tab")
    at = order.index(shown["space"]) + step
    if not 0 <= at < len(order):
        raise failure("refused: there is no session " + ("after" if step > 0 else "before") + " this one")
    host.session_transfer_window({"session_id": "session:" + shown["space"], "window_id": "window:" + shown["tab"],
                                  "to_session_id": "session:" + order[at], "focus": True})


def new_floating(host, block):
    addr = block or host.focused_terminal()
    here = host.core.call("terminal.get", {"terminal": addr}) if addr else {}
    folder = (here.get("foreground") or {}).get("cwd") or here.get("cwd")
    window = next((b["window"]["id"] for b in host.world().blocks if b["addr"] == addr and b["window"]), None)
    host.session_new_layer({"session_id": session_of(host, addr), "window_id": window, "bounds": [0.15, 0.15, 0.7, 0.7], "focus": True,
                            "layout": {"block": {"flavor": "shell", "options": {"cwd": folder} if folder and "/" not in str(addr) else {}}}})


def session_of(host, block=None):
    space = host.shown().get("space")
    if block:
        space = host.space_of(host.core.call("terminal.get", {"terminal": block})) or space
    return "session:" + space if space else None


def focused(host, failure):
    addr = host.focused_terminal()
    if not addr:
        raise failure("refused: no pane has focus in the window")
    return addr


def select(host, given, do):
    """show a session, and with window_id that tab of it"""
    world, raw, session = host.target({"session_id": given["session_id"]})
    if not session:
        raise host.failure("session_not_found: no session " + given["session_id"])
    tab = None
    if given.get("window_id"):
        tab = next((w["raw"] for w in session["windows"] if given["window_id"] in (w["id"], w["raw"])), None)
        if not tab:
            raise host.failure("not_found: no window %s in that session" % given["window_id"])
    end = time.monotonic() + 3
    while True:
        # a window takes a moment to list a session that was just made
        spaces = {s.get("id"): [t.get("id") for t in s.get("tabs") or []] for s in host.listing().get("spaces") or []}
        if raw in spaces and (not tab or tab in spaces[raw]):
            break
        if time.monotonic() > end:
            raise host.failure("refused: the window does not list " + ("window:" + tab if raw in spaces else "session:" + raw))
        time.sleep(0.1)
    do("space.select", {"id": raw})
    if tab:
        do("tab.select", {"id": tab})


def resize(host, addr, side, percent, failure):
    """move the divider beside a pane by a share of the split it divides"""
    def change(root):
        if not move_divider(root, addr, side, percent / 100):
            raise rexlayout.LayoutError("no divider to move " + side)
    edit_tab(host, addr, change, failure)


def balance(host, addr, failure):
    """give the panes side by side in a tab the same width, and the ones on top of each other the same height"""
    edit_tab(host, addr, even, failure)


def edit_tab(host, addr, change, failure):
    """change the layout of the tab a pane is in"""
    session = next((b["session"] for b in host.world().blocks if b["addr"] == addr), None)

    def edit(doc):
        if session:
            rexlayout.materialize(doc, session)
        held = rexlayout.locate(doc, addr)
        if not held:
            raise rexlayout.LayoutError("the pane is not in a tab")
        change(held[1].get("root") or {})
    try:
        rexlayout.edit(host.core.call, edit)
    except rexlayout.LayoutError as e:
        raise failure("refused: " + str(e))


def path_to(node, addr):
    if rexlayout.terminal_of(node) == addr:
        return []
    for i, child in enumerate(node.get("children") or []):
        found = path_to(child, addr)
        if found is not None:
            return [(node, i)] + found
    return None


def move_divider(root, addr, side, share):
    kind, sign = "row" if side in ("left", "right") else "column", 1 if side in ("right", "down") else -1
    for split, i in reversed(path_to(root, addr) or []):
        children = split["children"]
        if split.get("type") != kind or len(children) < 2:
            continue
        first = i if i < len(children) - 1 else i - 1
        weights = [rexlayout._weight(c) for c in children]
        total = sum(weights)
        pair = weights[first] + weights[first + 1]
        least = min(0.05 * total, pair / 2)
        weights[first] = min(max(weights[first] + sign * share * total, least), pair - least)
        weights[first + 1] = pair - weights[first]
        for child, weight in zip(children, weights):
            child["size"] = {"weight": weight / total}
        return True
    return False


def across(node, kind):
    """how many panes a part of the layout has along a row or a column"""
    return sum(across(c, kind) for c in node["children"]) if node.get("type") == kind and node.get("children") else 1


def even(node):
    children = node.get("children") or []
    total = sum(across(c, node.get("type")) for c in children)
    for child in children:
        if len(children) > 1:
            child["size"] = {"weight": across(child, node.get("type")) / total}
        even(child)


def open_url(host, url, failure):
    """as a ctrl-click does: the window decides between the browser pane and the system's browser"""
    if url.lower().startswith(("http://", "https://")):
        try:
            host.herdr(["do", "dactyl-topbar.open_url:" + url])
            return
        except failure:
            pass
    opener = which(hostos.opener())
    if not opener:
        raise failure("refused: no %s on this machine to open the address with" % hostos.opener())
    import subprocess
    try:
        subprocess.Popen([opener, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError as e:
        raise failure("refused: " + str(e))


# ---- who is connected

def stamp(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms / 1000)) + ".%03dZ" % (ms % 1000)


def principal():
    return {"kind": "peer", "display": "uid %d" % os.getuid(), "transport": "unix", "uid": os.getuid(), "gid": os.getgid()}


def user_name(uid):
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def listed(host, session_id=None, kinds=None):
    """rex's client records: the window, then the connections attached to a terminal"""
    import socket
    import sys
    found = []
    shown = host.shown()
    if shown:
        found.append({"client_id": WINDOW, "connection_state": "connected", "principal": principal(),
                      "info": {"kind": "app", "name": "Dactyl", "label": socket.gethostname(), "platform": sys.platform},
                      "session_ids": ["session:" + shown["space"]] if shown.get("space") else []})
        started = window_started()
        if started:
            found[0]["connected_at"] = stamp(started)
    if "viewer_list" in host.features:
        clients = host.core.call("viewer.list").get("clients") or []
        homes = {t["address"]: host.space_of(t) for t in host.terminals(True)} if clients else {}
        for c in clients:
            spaces = {homes.get(t.get("terminal")) for t in c.get("terminals") or []} - {None}
            found.append({"client_id": "client:" + str(c["client"]), "connected_at": stamp(c["since_ms"]),
                          "connection_state": "connected", "principal": principal(),
                          "info": {"kind": "cli", "name": "attached", "platform": sys.platform},
                          "session_ids": sorted("session:" + s for s in spaces)})
    if not host.machine:
        import scriptclient
        found += [scriptclient.view(r) for r in scriptclient.records()]
    if session_id:
        found = [c for c in found if session_id in c["session_ids"]]
    if kinds:
        found = [c for c in found if c["info"]["kind"] in kinds]
    return found


def window_started():
    try:
        return int(os.stat(os.path.join(viewstate.app_home(), "herdr-app.sock")).st_mtime * 1000)
    except OSError:
        return None


def inspect(host, table, args, failure):
    ident = args.get("client_id")
    if ident == "window":
        ident = WINDOW
    if not isinstance(ident, str) or not ident.startswith("client:"):
        raise failure("bad_request: client_id is required")
    client = next((c for c in listed(host) if c["client_id"] == ident), None)
    if not client:
        raise failure("not_found: no client " + ident)
    if ident == WINDOW:
        actions = [{"name": n, "kind": "client", "title": title(n), "args_schema": schema(n)} for n in names(table)]
    else:
        import scriptclient
        declared = next((r.get("actions") for r in scriptclient.records() if r["client_id"] == ident), None) or {}
        actions = [{"name": n, "kind": "client", **a} for n, a in sorted(declared.items())]
    return {"client": client, "actions": actions}


def title(action):
    return " ".join(w.capitalize() for w in re.split(r"[._]", action.removeprefix("client.")))
