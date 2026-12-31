"""one block of a lua plugin: its terminal, keys, drawing, saved state and socket. the plugin's lua is in sharedhost.py"""
import json
import os
import sys
import time
import traceback

import luablock
import luahost as lua
import plugins
import sharedhost

POLL = 0.25
TRIES = 5


class Pane(luablock.Block):
    def __init__(self, ident, plugin, config, flavor, options, keys, user_files):
        super().__init__(ident)
        self.plugin, self.config, self.type_name = plugin, config, flavor
        self.options, self.keys = options, keys
        self.state = self.load_state()
        self.boot = {"config": config, "user_files": user_files}
        self.block_id = lua.current_block()
        self.space = self.session_id
        self.sock = self.pipe = None
        self.host = {}
        # what lua asked for next: "all", "input" or nothing
        self.asked = None
        # why no plugin process runs, as in plugins.Block
        self.parked = None
        self.decl, self.settings = None, []
        self.opened_at = 0.0
        self.tries = 0
        self.reloaded = os.environ.pop("DACTYL_BLOCK_RELOADED", None)
        self.program = None

    # ---- the plugin's process

    def attach(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DACTYL_LUA_IN", "DACTYL_LUA_OUT")}
        try:
            self.sock = sharedhost.connect(self.config, self.plugin)
        except (OSError, plugins.Error) as e:
            self.sock = None
            return self.fail("cannot start the plugin %s: %s" % (self.plugin, getattr(e, "strerror", None) or e))
        if not self.sock:
            return self.lost()
        self.sock.settimeout(None)
        self.host, self.parked, self.asked, self.program = {}, None, None, b""
        self.opened_at = time.monotonic()
        self.pipe = sharedhost.Pipe(self.sel, self.sock.fileno(), lambda: None, self.on_host)
        width, height = self.told_size = self.size()
        self.send({"open": {
            "flavor": self.type_name, "id": self.ident, "options": self.options, "state": self.state, "width": width,
            "height": height, "session_id": self.space, "block_id": self.block_id, "keys": self.keys,
        }, "env": env, "cwd": os.getcwd(), "pending": self.pending})

    def send(self, message):
        if self.pipe:
            self.pipe.send(json.dumps(message).encode() + b"\n")

    def detach(self):
        if self.pipe:
            self.pipe.close()
            self.sock.close()
        self.sock = self.pipe = self.asked = None
        self.prompts, self.incoming = [], [m for m in self.incoming if m["kind"] == "end"]
        for number in [n for n in self.conns if n not in self.subscribers]:
            self.answer(number, {"ok": False, "code": "block_unavailable", "error": "the plugin of the block stopped"})

    def on_host(self):
        try:
            data = os.read(self.pipe.fd, 262144)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            return self.lost()
        self.program += data
        *lines, self.program = self.program.split(b"\n")
        for line in lines:
            if not self.pipe:
                return
            req = json.loads(line.decode("utf-8", "replace"))
            value = getattr(self, "op_" + req["op"])(req)
            if req.get("rq"):
                self.send({"rq": req["rq"], "ok": True, "v": value})

    def lost(self):
        """the process ended without a word: it was killed, or it was ending when this block came"""
        known = self.host
        self.detach()
        if not known:
            self.tries += 1
            if self.tries < TRIES:
                return self.attach()
            return self.fail("the process of the plugin %s does not start, see %s"
                             % (self.plugin, sharedhost.log_path(self.plugin)))
        sharedhost.end_strays(known["pid"], known["instance"])
        plugins.crashed(self.decl, {"settings": self.settings}, time.monotonic() - self.opened_at, "its process was killed",
                        plugins.program_stamp(self.decl, self.config), known["instance"])
        self.park()

    def fail(self, text):
        """before the first drawing it is an error of the command, as for a block of its own"""
        text = luablock.clean(text)
        if self.screen and self.decl:
            self.detach()
            return self.park(text)
        self.restore()
        sys.stderr.write("Error: " + text + "\n")
        self.shutdown(1)

    def park(self, text=None):
        self.parked = text or ""
        self.save()
        self.give_up_at = None
        if not self.screen:
            self.open_screen({"title": self.type_name, "flavor": self.type_name})
        self.idle_line()

    def idle_line(self):
        """with no process: say why, and start one when it may"""
        if self.parked:
            return self.tell(self.parked)
        st = plugins.state_of(self.decl)
        if st["state"] == "gave_up":
            self.tell("%s gave up after %d crashes (%s). r tries again, q closes." % (self.plugin, st["crashes"], st.get("exit")))
        elif st["state"] == "crashed":
            left = max(1, round(st["retry_at"] - time.time()))
            if not (self.notice or "").startswith("%s crashed" % self.plugin):
                self.tell("%s crashed (%s). Starting again in %d s." % (self.plugin, st.get("exit"), left))
        else:
            self.tries = 0
            self.attach()

    def tell(self, text, seconds=None):
        """a line over the bottom of the block, also while the plugin does not answer"""
        self.notice_until = time.monotonic() + seconds if seconds and text else None
        if text == self.notice:
            return
        self.notice = text and luablock.clean(text)
        if self.screen:
            self.present(self.size())
            self.incoming.append(self.new_size())

    def new_size(self):
        width, height = self.size()
        return {"kind": "size", "width": width, "height": height}

    def present(self, size):
        lines = self.lines
        if self.notice:
            row = luablock.paint(luablock.fit(self.notice, size[0]), "reverse")
            self.lines = (lines + [""] * size[1])[:size[1] - 1] + [row]
        super().present(size)
        self.lines = lines

    # ---- what the process says

    def op_hello(self, req):
        self.host = req
        self.decl, self.settings = req["decl"], req["settings"]
        self.watch = plugins.Watch(req["files"] + self.user_files(),
                                   plugins.setting({"settings": self.settings}, "dactyl.watch", True) is not False)

    def open_screen(self, req):
        if self.server is None:
            super().op_block_start(dict(req, files=self.watch.files, watch=self.watch.enabled))

    def op_block_start(self, req):
        if self.server is None:
            self.open_screen(req)
            if self.reloaded:
                self.reloaded = None
                self.tell("Reloaded.", 3)
        else:
            self.api = req.get("api")
            modes = (luablock.MOUSE_ON if req.get("mouse") else "") + (luablock.FOCUS_ON if req.get("focus") else "")
            os.write(1, modes.encode())
            self.tell(None)

    def watch_files(self, req):
        self.flavor = req["flavor"]
        self.loaded = [plugins.digest(f) for f in self.watch.files]

    def op_block_next(self, req):
        self.give_up_at = None
        self.asked = "input" if req.get("input") else "all"

    def op_block_state(self, req):
        self.keep_state(req)

    def op_block_draw(self, req):
        if "tree" not in req:
            return self.keep_state(req)
        return super().op_block_draw(req)

    def op_block_prompt(self, req):
        super().op_block_prompt(req)
        self.present(self.size())

    def op_notice(self, req):
        self.tell(req.get("text"))

    def op_closed(self, req):
        self.shutdown(int(req.get("code") or 0))

    def op_failed(self, req):
        self.fail(req.get("text"))

    def op_crashed(self, req):
        self.detach()
        self.park()

    def op_parked(self, req):
        self.detach()
        self.park(req.get("text"))

    def op_reload(self, req):
        self.reload()

    def reload(self):
        self.save()
        self.detach()
        if self.server:
            self.server.close()
            os.unlink(self.sock_path)
        self.restore()
        os.environ["DACTYL_BLOCK_RELOADED"] = "1"
        os.execv(sys.executable, [sys.executable, "-B"] + sys.argv)

    # ---- its loop

    def pump(self, timeout):
        if self.give_up_at:
            left = max(0.0, self.give_up_at - time.monotonic())
            timeout = left if timeout is None else min(timeout, left)
        lua.Host.pump(self, self.until_silence(timeout))
        self.end_dropping()
        if self.give_up_at and time.monotonic() >= self.give_up_at:
            self.shutdown(1)

    def hand_on(self):
        """give lua what it asked for. a new size and the end do not wait for a callback"""
        for m in [m for m in self.incoming if m["kind"] in ("size", "end")]:
            self.incoming.remove(m)
            if m["kind"] == "end":
                self.send({"end": True})
            else:
                self.send({"size": {"width": m["width"], "height": m["height"]}})
        while self.asked:
            at = next((n for n, m in enumerate(self.incoming) if self.asked == "all" or m["kind"] == "input"
                       or (m["kind"] in ("key", "paste") and self.prompts)), None)
            if at is None:
                break
            m = self.incoming.pop(at)
            if m["kind"] in ("key", "paste") and self.prompts:
                if m["kind"] == "key":
                    self.type_into_prompt(m["keys"])
                else:
                    self.prompts[-1].paste(m["text"])
                self.present(self.size())
                continue
            self.asked = None
            self.send({"mail": m})
        self.idle = bool(self.asked)

    def wait_parked(self):
        """no process: keys, the configuration file and the time to try again"""
        incoming, self.incoming = self.incoming, []
        for m in incoming:
            if m["kind"] == "end":
                self.shutdown(0)
            elif m["kind"] == "size":
                self.present(self.size())
            elif m["kind"] == "call":
                self.answer(m["conn"], {"ok": False, "code": "block_unavailable", "error": self.notice or "the plugin stopped"})
            elif m["kind"] == "key":
                if "q" in m["keys"] or "ctrl+c" in m["keys"]:
                    self.shutdown(0)
                if "r" in m["keys"]:
                    try:
                        plugins.restart(self.config, self.plugin)
                        self.parked = None
                    except plugins.Error as e:
                        self.op_block_log({"text": str(e)})
        if self.watch.poll():
            self.look()
        if not self.pipe:
            self.idle_line()

    def look(self):
        found = plugins.report(self.config)
        broken = plugins.error_of({"issues": [i for i in found["issues"] if i.get("plugin") in (None, self.plugin)]})
        if broken:
            self.parked = "The configuration was not loaded. " + broken
            return
        decl = plugins.declarations(found).get(self.plugin)
        file = os.path.basename(self.config)
        if not decl:
            self.parked = "%s is no longer declared in %s." % (self.plugin, file)
        elif not decl.get("enabled", True):
            self.parked = "%s is disabled in %s." % (self.plugin, file)
        elif self.type_name not in [t["flavor"] for t in found["block_types"]]:
            self.parked = "%s is no longer declared" % self.type_name
        else:
            st = plugins.state_of(decl)
            if st["state"] in ("crashed", "gave_up") and st.get("program") != plugins.program_stamp(decl, self.config):
                plugins.change_state(decl, plugins.healthy)
            if self.parked or plugins.state_of(decl)["state"] == "ready":
                self.reload()

    def run(self):
        try:
            self.attach()
            while True:
                now = time.monotonic()
                if self.save_at and now >= self.save_at:
                    self.save()
                if self.notice_until and now >= self.notice_until:
                    self.tell(None)
                if self.pipe:
                    self.hand_on()
                    due = [t for t in (self.save_at, self.notice_until) if t]
                    self.pump(max(0.0, min(due) - now) if due else None)
                else:
                    self.wait_parked()
                    self.pump(0 if self.pipe else POLL)
        except KeyboardInterrupt:
            self.shutdown(130)
        except Exception:
            self.restore()
            traceback.print_exc()
            self.shutdown(1)
        except SystemExit as e:
            self.shutdown(e.code if isinstance(e.code, int) else 1)
