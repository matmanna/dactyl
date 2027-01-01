"""`rex -S HOST` for a host that runs a rex server and no dactyl-core: the command is carried out there, through compat/rex-bridge

a command that is not in COMMANDS is refused by name. it never falls back to the dactyl-core on this computer
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import select
import sys
import time

import rexhosts


def server_of(call, name):
    """the endpoint of a host that only the bridge reaches, or None"""
    known = rexhosts.listed(call)
    host = next((h for h in known if name in (h["id"], h["label"])), None) or next((h for h in known if name in h["endpoints"]), None)
    if host:
        return host["endpoints"][0] if host["way"] != "dactyl-core" else None
    return name if name.startswith("ssh://") else None


def bridge():
    loader = importlib.machinery.SourceFileLoader("dactylrex", rexhosts.BRIDGE)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactylrex", loader))
    loader.exec_module(module)
    return module


class World:
    """a rex server's sessions in the shape rexlayout.World gives dactyl-core's"""

    def __init__(self, far):
        self.sessions, self.blocks = [], []
        # the window's own document, with its mod panes, is dactyl-core's alone
        self.doc_spaces, self.doc_tabs = {}, {}
        views = far.rx.views_of(far.ctl)
        # a tab that another rex server shows is a block in no window here, and only this call lists it
        loose = far.ctl.call_all("session.list_blocks", [{"session_id": sid} for sid in views])
        for (sid, view), listed in zip(views.items(), loose):
            session = {"id": sid, "raw": sid.partition(":")[2], "label": view.get("label") or "", "windows": [], "blocks": [], "managed": False}
            self.sessions.append(session)
            for w in view.get("windows") or []:
                window = {"id": w["window_id"], "raw": w["window_id"].partition(":")[2], "label": w.get("label") or "", "session": session,
                          "blocks": [], "managed": False}
                session["windows"].append(window)
                for layer in w.get("layers") or []:
                    for b in layer.get("blocks") or []:
                        self.put(far, b, session, window)
            for b in listed.get("blocks") or [] if isinstance(listed, dict) else []:
                if not any(b["block_id"] == known["id"] for known in session["blocks"]):
                    self.put(far, b, session, None)

    def put(self, far, b, session, window):
        block = {"id": b["block_id"], "addr": b["block_id"].partition(":")[2], "label": b.get("label") or "", "live": True, "visible": True,
                 "rec": {"flavor": b.get("flavor") or b.get("creator_name") or "unknown"}, "session": session, "window": window,
                 "kind": far.ctl.kind(b)}
        self.blocks.append(block)
        session["blocks"].append(block)
        if window:
            window["blocks"].append(block)

    def windows(self):
        return [w for s in self.sessions for w in s["windows"]]

    def visible_blocks(self):
        return self.blocks


class Far:
    def __init__(self, main, ctx, server):
        self.main, self.ctx, self.server = main, ctx, server
        self.rx, self.rex = bridge(), "rex"
        try:
            self.ctl = self.rx.Control(server, self.rex)
            self.ctl.call("session.attach_all", {"event_scope": "session"})
            self.look()
        except (self.rx.Fail, OSError) as e:
            raise main.Fail(main.UNREACHABLE, "rex: " + self.rx.clean(e))

    def look(self):
        self.ctx._world = World(self)
        return self.ctx._world

    def call(self, method, payload):
        try:
            return self.ctl.call(method, payload)
        except self.rx.Fail as e:
            raise self.failed(e)

    def failed(self, e):
        main, code = self.main, str(getattr(e, "code", None) or "")
        if self.ctl.ws.closed:
            return main.Fail(main.UNREACHABLE, "rex: " + self.rx.clean(e))
        return main.Fail(main.NOT_FOUND if "not_found" in code else main.FAILED, "Error: " + self.rx.clean(e))

    def terminal(self, opts):
        b = self.main.pick_block(self.ctx, opts)
        if not b["kind"]:
            raise self.main.Fail(self.main.FAILED, f"rex: {b['id']} has no terminal")
        return b

    def ask(self, b, name, args=None):
        try:
            return self.ctl.block(name, b["session"]["id"], b["id"], args, b["kind"] == "plugin")
        except self.rx.Fail as e:
            raise self.failed(e)

    def programs(self):
        """what runs in each block, asked for all of them at once"""
        blocks = [b for b in self.ctx.world.blocks if b["kind"] == "shell"]
        asked = [{"session_id": b["session"]["id"], "block_id": b["id"], "args": {}} for b in blocks]
        for b, got in zip(blocks, self.ctl.call_all(self.rx.TERMINAL_CREATOR + ".title", asked)):
            b["rec"]["title"] = got.get("title") if isinstance(got, dict) else ""
        for b, got in zip(blocks, self.ctl.call_all(self.rx.TERMINAL_CREATOR + ".process", asked)):
            if isinstance(got, dict):
                front = got.get("foreground") or got.get("child") or {}
                b["rec"]["foreground"] = {"name": front.get("name"), "cwd": front.get("cwd")}
                if got.get("last_exit"):
                    b["live"], b["rec"]["exit_code"] = False, got["last_exit"].get("exit_code")


def layout(far, opts, command):
    for name in ("interactive", "host"):
        if opts.get(name):
            raise far.main.unsupported(f"--{name} on a rex server reached with -S")
    options = {name: opts[name] for name in ("shell", "cwd") if opts.get(name)}
    if command:
        options["command"] = command
    if opts.get("env"):
        options["env"] = dict(item.split("=", 1) if "=" in item else (item, os.environ.get(item, "")) for item in opts["env"])
    if opts.get("keep_open"):
        options["exit"] = {"on_completion": False}
    return {"block": {"flavor": far.rx.SHELL_FLAVOR, "options": options}}


def usage(far, bad, text):
    if bad:
        raise far.main.Fail(far.main.USAGE, "rex: " + text)


def session_new(far, opts, pos, command):
    usage(far, len(pos) > 1, "new takes at most one LABEL")
    main = far.main
    label = pos[0] if pos else f"{main.random.choice(main.ADJECTIVES)}-{main.random.choice(main.NOUNS)}"
    window = {"layout": layout(far, opts, command), **({"window_label": opts["window"]} if opts.get("window") else {})}
    sid = far.call("session.create", {"label": label, "initial_windows": [window]})["session_id"]
    made = far.call("session.view", {"session_id": sid})["windows"][0]
    result = {"session_id": sid, "label": label, "window_id": made["window_id"],
              "block_ids": [b["block_id"] for layer in made["layers"] for b in layer["blocks"]]}
    main.emit_json(result) if opts.get("json") else main.emit(sid)


def window_new(far, opts, pos, command):
    usage(far, len(pos) > 1, "window new takes at most one LABEL")
    label, s = opts.get("label") or (pos[0] if pos else ""), far.main.pick_session(far.ctx, opts)
    got = far.call("session.new_window", {"session_id": s["id"], "layout": layout(far, opts, command),
                                          **({"window_label": label} if label else {}), **({"focus": opts["focus"]} if "focus" in opts else {})})
    result = {"window_id": got["window_id"], "label": label, "session_id": s["id"], "block_ids": got["block_ids"]}
    far.main.emit_json(result) if opts.get("json") else far.main.emit(got["window_id"])


def session_kill(far, opts, pos, command):
    usage(far, not pos, "kill needs at least one SESSION")
    for s in [far.main.need("session", p, far.ctx.world.sessions) for p in pos]:
        far.call("session.destroy", {"session_id": s["id"]})


def session_rename(far, opts, pos, command):
    usage(far, len(pos) not in (1, 2), "session rename takes [SESSION] LABEL")
    s = far.main.pick_session(far.ctx, opts, pos[0] if len(pos) == 2 else None)
    far.call("session.set_label", {"session_id": s["id"], "label": pos[-1]})


def window_rename(far, opts, pos, command):
    usage(far, len(pos) not in (1, 2), "window rename takes [WINDOW] LABEL")
    w = far.main.pick_window(far.ctx, opts, pos[0] if len(pos) == 2 else None)
    far.call("session.set_window_label", {"session_id": w["session"]["id"], "window_id": w["id"], "label": pos[-1]})


def window_close(far, opts, pos, command):
    usage(far, not pos, "window close needs at least one WINDOW")
    for w in [far.main.pick_window(far.ctx, opts, p) for p in pos]:
        far.call("session.close_window", {"session_id": w["session"]["id"], "window_id": w["id"]})


def block_rename(far, opts, pos, command):
    usage(far, len(pos) not in (1, 2), "block rename takes [BLOCK] LABEL")
    b = far.main.pick_block(far.ctx, opts, pos[0] if len(pos) == 2 else None)
    far.call("session.set_block_label", {"session_id": b["session"]["id"], "block_id": b["id"], "label": pos[-1]})


def block_close(far, opts, pos, command):
    usage(far, not pos, "block close needs at least one BLOCK")
    for b in [far.main.pick_block(far.ctx, opts, p) for p in pos]:
        far.call("block.close", {"session_id": b["session"]["id"], "block_id": b["id"]})


def block_ls(far, opts, pos, command):
    if opts.get("host") or opts.get("local"):
        raise far.main.unsupported("block ls --host or --local on a rex server reached with -S")
    far.programs()
    far.main.cmd_block_ls(far.ctx, opts, pos, command)


def send(far, opts, pos, command):
    usage(far, len(pos) > 1, "send takes one TEXT (quote it)")
    b = far.terminal(opts)
    text = pos[0] if pos else sys.stdin.read()
    if opts.get("submit"):
        text = text.removesuffix("\n")
        if "\n" in text:
            modes = far.ask(b, "modes").get("modes") or []
            if any(m.get("number") == 2004 and m.get("set") for m in modes):
                text = "\x1b[200~" + text.replace("\x1b[201~", "") + "\x1b[201~"
        text += "\r"
    if b["kind"] == "plugin":
        return far.ask(b, "input", {"parts": far.rx.input_parts(text)})
    for at in range(0, len(text), 65536):
        far.ask(b, "write", {"data": text[at:at + 65536]})


def capture(far, opts, pos, command):
    main, fmt = far.main, opts.get("format", "text")
    usage(far, fmt not in ("text", "vt", "html"), "--format is text, html or vt")
    b = far.terminal(opts)
    try:
        text = far.rx.formatted(far.ctl, b["session"]["id"], b["id"], {"format": fmt, "unwrap": bool(opts.get("unwrap"))}, b["kind"] == "plugin")
    except far.rx.Fail as e:
        raise far.failed(e)
    if opts.get("trim"):
        text = text.rstrip("\n ")
    if fmt != "vt" and sys.stdout.isatty():
        text = main.shown(text, "\n\t")
    sys.stdout.buffer.write(text.encode() + (b"" if text.endswith("\n") else b"\n"))
    sys.stdout.buffer.flush()


def ended(far, b, deadline):
    """the exit code of a block's program. None when time ran out, 1 when only its end was seen, as for a local block"""
    rx, ctl, sid = far.rx, far.ctl, b["session"]["id"]
    last = far.ask(b, "process").get("last_exit") if b["kind"] == "shell" else None
    if last:
        return int(last.get("exit_code") or 0)
    rx.join(ctl, sid)
    data, nonce = rx.open_stream(ctl, far.server, far.rex, sid, b["id"])
    stream, held = rx.Stream(nonce), getattr(data, "held", [])
    while True:
        for op, raw in held:
            for n in stream.feed(raw)[1]:
                if n.get("type") == "child_exited":
                    return int(n.get("exit_code") or 0)
        if data.closed:
            if data.closed[0] in (1000, 4000):
                return 1
            raise rx.Fail("lost the Rex server")
        left = None if deadline is None else deadline - time.monotonic()
        if left is not None and left <= 0:
            return None
        ready = select.select([data, ctl.ws], [], [], left)[0]
        held = data.pump() if data in ready else []
        if ctl.ws in ready:
            for op, raw in ctl.ws.pump():
                ctl.take(raw)
            ctl.events.clear()
            if ctl.ws.closed:
                raise rx.Fail("lost the Rex server")


def wait(far, opts, pos, command):
    main, ctx = far.main, far.ctx
    usage(far, len(pos) != 1, "wait takes one TARGET")
    limit = main.duration(opts.get("for"))
    deadline = None if limit is None else time.monotonic() + limit
    w = ctx.world
    scope = main.pick_session(ctx, opts) if opts.get("session") is not None else None
    pool = [b for b in w.blocks if scope is None or b["session"] is scope]
    if opts.get("window") is not None:
        inside = main.pick_window(ctx, opts)
        pool = [b for b in pool if b["window"] is inside]
    block = main.match("block", pos[0], pool)
    if block:
        if not block["kind"]:
            raise main.Fail(main.FAILED, f"rex: {block['id']} has no terminal")
        try:
            code = ended(far, block, deadline)
        except (far.rx.Fail, OSError) as e:
            raise main.Fail(main.UNREACHABLE, "rex: " + far.rx.clean(e))
        if code is None:
            raise SystemExit(main.FAILED)
        if opts.get("json"):
            main.emit(json.dumps({"exit_code": code, **({"error": f"exit status {code}"} if code else {})}, separators=(",", ":")))
        raise SystemExit(code % 256)
    target, kind = main.match("window", pos[0], scope["windows"] if scope else w.windows(), positional=scope is not None), "window"
    if target is None:
        target, kind = main.match("session", pos[0], w.sessions), "session"
    if target is None:
        raise main.Fail(main.NOT_FOUND, f'Error: target "{pos[0]}" not found')
    # an empty session stays listed on a rex server, and counts as ended here as it does for dactyl-core
    while any(x["id"] == target["id"] and x["blocks"] for x in (w.windows() if kind == "window" else w.sessions)):
        if deadline is not None and time.monotonic() >= deadline:
            raise SystemExit(main.FAILED)
        time.sleep(0.5)
        try:
            w = far.look()
        except (far.rx.Fail, OSError) as e:
            raise main.Fail(main.UNREACHABLE, "rex: " + far.rx.clean(e))
    if opts.get("json"):
        main.emit(json.dumps({kind + "_id": target["id"]}, separators=(",", ":")))


def api_call(far, opts, pos, command):
    usage(far, not pos or len(pos) > 2, "api call takes METHOD [ARGS]")
    args = far.main.json_arg(pos[1] if len(pos) > 1 else None)
    if opts.get("session") is not None:
        sid = far.main.pick_session(far.ctx, opts)["id"]
        if args.setdefault("session_id", sid) != sid:
            raise far.main.Fail(far.main.FAILED, "Error: session_id does not match --session")
    far.main.emit_json(far.call(pos[0], args))


def same(name):
    """the command as it is for dactyl-core: it reads nothing but ctx.world"""
    return lambda far, opts, pos, command: getattr(far.main, name)(far.ctx, opts, pos, command)


COMMANDS = {
    ("session", "ls"): same("cmd_session_ls"), ("session", "inspect"): same("cmd_session_inspect"), ("session", "new"): session_new,
    ("session", "rename"): session_rename, ("session", "kill"): session_kill,
    ("window", "ls"): same("cmd_window_ls"), ("window", "new"): window_new, ("window", "rename"): window_rename, ("window", "close"): window_close,
    ("block", "ls"): block_ls, ("block", "send"): send, ("block", "capture"): capture, ("block", "rename"): block_rename,
    ("block", "close"): block_close,
    ("wait",): wait, ("api", "call"): api_call,
}


def run(main, ctx, server, path, opts, pos, command):
    if path not in COMMANDS:
        name = re.sub(r"^ssh://(?:[^@/]*@)?([^/]*).*", r"\1", ctx.machine)
        raise main.Fail(main.FAILED, f"rex: '{' '.join(path)}' is not supported on {name}, which has no dactyl-core and is reached through its Rex server")
    if not rexhosts.BRIDGE:
        raise main.unsupported("-S with a rex server (the bridge to Rex servers is not installed)")
    # the window and its focus are this computer's
    ctx._app_status = False
    far = Far(main, ctx, server)
    try:
        COMMANDS[path](far, opts, pos, command)
    finally:
        far.ctl.ws.close()
    return main.OK
