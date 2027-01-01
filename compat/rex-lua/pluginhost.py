"""the one process that runs a rex plugin's program and serves every block of it.

usage (called by pluginpane.py, which is what runs in a block's terminal):
  pluginhost.py NAME CONFIG CORE

STREAM.md describes the protocol spoken with the program. the first block starts this process and it ends
soon after the last block leaves. blocks talk to it in json lines, and it hands each one the open connection of
its terminal stream, so what a program draws does not pass through here.
"""
import base64
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import queue
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

import blockapi
import plugins
import rexplugin

ME = os.path.join(plugins.HERE, "pluginhost.py")
CLI = os.path.join(plugins.HERE, "..", "rex-cli", "rex")
CREATE, SNAPSHOT, LAST_SNAPSHOT, OPEN, CLOSE = 30.0, 10.0, 2.0, 5.0, 3.0
START, ACK, DIAL, API = 10.0, 5.0, 5.0, 60.0
PING = (15.0, 10.0)
FIRST_SNAPSHOT, SNAPSHOT_EVERY = 0.3, 600.0
LINGER, LOOK_AGAIN, GIVE_UP = 2.0, 0.3, 5.0
RESTART_GRACE, STOP_GRACE = 5.0, 1.0
LOG_SIZE = 1 << 20
PREFACE = 17
OURS = ("DC_SCOPE", "DC_RUNTIME", "DC_TERMINAL_ID", "DC_TERMINAL_SOCKET", "OSC7577_TOKEN", "REX_BLOCK",
        "HC_SCOPE", "HC_RUNTIME", "HC_TERMINAL_ID", "HC_TERMINAL_SOCKET")


def base_path(name, config, core):
    key = hashlib.sha256(json.dumps([name, os.path.abspath(config), core]).encode()).hexdigest()[:10]
    return os.path.join(plugins.runtime_dir(), "h-" + key)


def spawn(name, config, core):
    """start the process on its own, outside the terminal that asked for it"""
    env = {k: v for k, v in os.environ.items() if k not in OURS}
    env["DC_SOCKET"] = core
    done = subprocess.Popen([sys.executable, "-B", ME, name, os.path.abspath(config), core], env=env, cwd="/",
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    done.wait()


def command_folder():
    """a folder whose only program is this copy's rex, so a plugin that runs rex reaches dactyl"""
    folder = os.path.join(plugins.runtime_dir(), "bin")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    link, target = os.path.join(folder, "rex"), os.path.realpath(CLI)
    if not os.path.islink(link) or os.readlink(link) != target:
        fresh = "%s.%d" % (link, os.getpid())
        os.symlink(target, fresh)
        os.replace(fresh, link)
    return folder


def log_path(name):
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    folder = os.path.join(base, "dactyl", "plugin-logs")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    return os.path.join(folder, name + ".log")


def ask_core(core, method, params):
    """the whole answer of one call to dactyl-core. raises OSError or ValueError"""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(1)
        s.connect(core)
        s.sendall(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode() + b"\n")
        with s.makefile("r") as lines:
            return json.loads(lines.readline())


def core_says(core, address):
    """live, gone, or down when no core answers"""
    try:
        answer = ask_core(core, "terminal.get", {"terminal": address})
    except (OSError, ValueError):
        return "down"
    if "error" in answer:
        kind = ((answer["error"] or {}).get("data") or {}).get("kind")
        return "gone" if kind == "not_found" else "live"
    return "live" if (answer.get("result") or {}).get("state") == "live" else "gone"


class Client:
    """the connection of one block's process"""

    def __init__(self, sock):
        self.sock, self.buffer, self.block = sock, b"", None
        sock.settimeout(1)

    def fileno(self):
        return self.sock.fileno()

    def send(self, message, fd=None):
        data = json.dumps(message).encode() + b"\n"
        with contextlib.suppress(OSError):
            if fd is not None:
                data = data[socket.send_fds(self.sock, [data], [fd]):]
            self.sock.sendall(data)

    def read(self):
        """the messages that arrived, or None at the end"""
        try:
            data = self.sock.recv(65536)
        except OSError:
            data = b""
        if not data:
            return None
        self.buffer += data
        *lines, self.buffer = self.buffer.split(b"\n")
        return [json.loads(line) for line in lines]


class Block:
    def __init__(self, join, client):
        self.ident, self.block_id, self.address = join["ident"], join["block_id"], join.get("address")
        self.flavor, self.options, self.session_id = join["flavor"], join["options"], join["session_id"]
        self.folder = join.get("folder") or "/"
        self.client, self.offer = client, None
        self.ready = False
        self.seq, self.acks = 0, {}
        self.stream = self.snapshotting = self.left = None
        self.snapshot_at = 0.0
        self.looks = 0.0

    def tell(self, message, fd=None):
        if self.client:
            self.client.send(message, fd)


class Host:
    def __init__(self, name, config, core, listener):
        self.name, self.config, self.core, self.listener = name, config, core, listener
        self.path = base_path(name, config, core)
        self.pipes = self.log = self.data = None
        self.welcomed = self.server_down = False
        self.offers, self.blocks, self.waiting = {}, {}, {}
        self.clients, self.dials, self.tokens = [], [], {}
        self.number = self.streams = 0
        self.ping_at = 0.0
        self.scratch = None
        self.empty_since = time.monotonic()
        self.told = None
        self.results = queue.Queue()
        self.wake, self.waker = os.pipe()
        os.set_blocking(self.waker, False)
        self.load(plugins.report(config))
        self.watch = plugins.Watch(plugins.watched(config, self.found), self.watching())
        self.asked = self.state().get("asked", 0)

    # ---- the configuration

    def load(self, found):
        self.found = found
        decl = plugins.declarations(found).get(self.name)
        self.gone = not decl or decl.get("contract") != "rex"
        if not self.gone:
            self.decl = decl
        elif not hasattr(self, "decl"):
            self.decl = decl or {"name": self.name, "command": []}
        self.built = plugins.program_stamp(self.decl, self.config)
        self.stamp = [plugins.fingerprint(self.decl), self.built]
        try:
            every, limit = (float(x) for x in str(plugins.setting(found, "dactyl.plugin_ping", "")).split(","))
            self.ping = (every, limit)
        except ValueError:
            self.ping = PING

    def watching(self):
        return plugins.setting(self.found, "dactyl.watch", True) is not False

    def state(self):
        return plugins.state_of(self.decl)

    def look(self, why):
        found = plugins.report(self.config)
        broken = plugins.error_of(found) or (self.name in found["broken"] and "the entry for %s has a mistake" % self.name)
        if broken:
            self.everyone({"note": "Still running the old version. " + broken})
            return
        before, was_gone = self.stamp, self.gone
        self.load(found)
        self.watch.files, self.watch.enabled = plugins.watched(self.config, found), self.watching()
        self.watch.seen = self.watch.stamps()
        if self.gone or was_gone or self.stamp[0] != before[0] or why == "reload" and self.stamp != before:
            self.stop(RESTART_GRACE, SNAPSHOT)

    # ---- the program

    def everyone(self, message):
        for client in self.clients:
            client.send(message)

    def start(self):
        if self.state()["crashes"]:
            plugins.change_state(self.decl, lambda st: st.update(state="ready"))
        self.started, self.welcomed, self.told = time.monotonic(), False, None
        self.asked = self.state().get("asked", 0)
        output, theirs = os.pipe()
        try:
            endpoint = self.path + ".data"
            self.data = listen(endpoint)
            env = rexplugin.environment(self.decl)
            env["REX_BIN_DIR"] = command_folder()
            env["PATH"] = env["REX_BIN_DIR"] + os.pathsep + env.get("PATH", os.defpath)
            env.update(TERM="dumb", REX_SERVER="unix://" + self.core, REX_RUNTIME_DIR=plugins.runtime_dir())
            self.scratch = tempfile.mkdtemp(prefix="scratch-", dir=plugins.runtime_dir())
            self.pipes = rexplugin.Pipes(self.decl["command"], env, rexplugin.state_dir(self.name),
                                         stdout=theirs, stderr=theirs)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            os.close(output)
            self.drop()
            self.crashed("cannot start: " + (getattr(e, "strerror", None) or str(e)))
            return
        finally:
            os.close(theirs)
        os.set_blocking(output, False)
        self.log = output
        self.ping_at = self.started + self.ping[0]
        self.pipes.send(rexplugin.hello(self.decl, self.scratch, endpoint))

    def drop(self):
        """forget the program that ran, which has ended"""
        self.pipes, self.welcomed = None, False
        for number, (then, _, _) in list(self.waiting.items()):
            if self.waiting.pop(number, None):
                then({"error": {"code": "plugin_crashed", "message": "the plugin stopped"}})
        for dial in self.dials:
            dial[0].close()
        self.dials, self.tokens = [], {}
        for block in self.blocks.values():
            block.ready = False
            block.acks, block.stream, block.snapshotting = {}, None, None
        if self.data:
            self.data.close()
            with contextlib.suppress(OSError):
                os.unlink(self.path + ".data")
        if self.log is not None:
            os.close(self.log)
        if self.scratch:
            shutil.rmtree(self.scratch, ignore_errors=True)
        self.data = self.log = self.scratch = None

    def crashed(self, why):
        ran = time.monotonic() - self.started
        if self.pipes:
            self.output()
            self.pipes.end(0)
            self.drop()
        plugins.crashed(self.decl, self.found, ran, why, self.built)
        self.announce()

    def announce(self):
        """tell the blocks why no program runs"""
        st = self.state()
        config = os.path.basename(self.config)
        if self.gone:
            text = "%s is no longer declared in %s." % (self.name, config)
        elif st["state"] == "disabled":
            text = "%s is disabled in %s." % (self.name, config)
        elif st["state"] == "gave_up" and not st["crashes"]:
            text = "%s cannot run: %s. q closes." % (self.name, st.get("exit"))
        elif st["state"] == "gave_up":
            text = "%s gave up after %d crashes (%s). r tries again, q closes." % (self.name, st["crashes"], st.get("exit"))
        elif st["state"] == "crashed":
            left = max(1, round(st["retry_at"] - time.time()))
            text = "%s crashed (%s). Starting again in %d s." % (self.name, st.get("exit"), left)
        else:
            return False
        if self.told is None or st["state"] != "crashed":
            if text != self.told:
                self.told = text
                self.everyone({"down": text})
        return True

    def stop(self, grace, limit):
        """end the program, its blocks saved first"""
        if not self.pipes:
            return
        if self.server_down:
            self.pipes.send({"type": "stopping"})
        self.settle([self.snapshot(b, limit) for b in list(self.blocks.values()) if b.ready], limit)
        if self.pipes:
            self.pipes.end(grace)
            self.output()
            self.drop()
            self.told = None
            self.everyone({"down": None})

    def settle(self, numbers, seconds):
        """serve the program alone until these requests are answered"""
        end = time.monotonic() + seconds
        while self.pipes and time.monotonic() < end and any(n in self.waiting for n in numbers):
            select.select([self.pipes.rfd], [], [], 0.05)
            self.listen_to_program()
            if self.pipes and self.pipes.eof:
                return

    def request(self, kind, then, timeout, block=None, **fields):
        self.number += 1
        message = {"type": kind, "id": self.number, **fields}
        if timeout:
            message["timeout_ms"] = int(timeout * 1000)
        if block:
            message["block_id"] = block.block_id
        self.waiting[self.number] = (then, time.monotonic() + timeout if timeout else None, block)
        self.pipes.send(message)
        return self.number

    def event(self, block, kind, payload):
        if self.pipes and block.ready:
            block.seq += 1
            block.acks[block.seq] = time.monotonic() + ACK
            self.pipes.send({"type": "block.event", "block_id": block.block_id, "seq": block.seq,
                             "event": {"type": kind, "payload": payload}})

    # ---- blocks

    def saved(self, block, end):
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
        return os.path.join(base, "dactyl", "blocks", block.ident + end)

    def place(self, block):
        """create the block in the running program, or restore it"""
        offer = block.offer or self.offers.get(block.flavor)
        if not offer:
            return block.tell({"refused": "%s offers no %s." % (self.name, block.flavor)})
        if offer.get("problem"):
            return block.tell({"refused": offer["problem"][1]})
        block.offer = offer
        fields = {"session_id": block.session_id, "creator": offer["creator"], "flavor": offer["short"],
                  "options": block.options}
        restore = os.path.exists(self.saved(block, ".made"))
        if restore:
            fields["dir"] = tempfile.mkdtemp(prefix="restore-", dir=plugins.runtime_dir())
            if os.path.isdir(self.saved(block, ".snapshot")):
                shutil.copytree(self.saved(block, ".snapshot"), fields["dir"], dirs_exist_ok=True)
        else:
            fields["caller"] = caller()

        def done(reply):
            if restore:
                shutil.rmtree(fields["dir"], ignore_errors=True)
            if reply.get("error"):
                if self.pipes:
                    block.tell({"refused": "The plugin did not %s the block: %s" % (
                        "restore" if restore else "create", rexplugin.error_text(reply)[1])})
                return
            block.ready = True
            with open(self.saved(block, ".made"), "w"):
                pass
            block.snapshot_at = time.monotonic() + (SNAPSHOT_EVERY if restore else FIRST_SNAPSHOT)
            self.tell_joined(block)
            self.event(block, "session_attached", {"session_id": block.session_id, "block_id": block.block_id})

        self.request("block.restore" if restore else "block.create", done, CREATE, block, **fields)

    def tell_joined(self, block):
        block.tell({"joined": True, "draws": "terminal" in (block.offer.get("ui") or []),
                    "methods": block.offer.get("methods") or {}, "events": block.offer.get("events"),
                    "creator": block.offer["creator"]})

    def snapshot(self, block, limit=SNAPSHOT):
        if block.snapshotting in self.waiting:
            return block.snapshotting
        folder = tempfile.mkdtemp(prefix="snapshot-", dir=os.path.dirname(self.saved(block, "")))
        block.snapshot_at = time.monotonic() + SNAPSHOT_EVERY

        def done(reply):
            if reply.get("error") or not os.path.exists(self.saved(block, ".made")):
                shutil.rmtree(folder, ignore_errors=True)
                return
            shutil.rmtree(self.saved(block, ".snapshot"), ignore_errors=True)
            os.rename(folder, self.saved(block, ".snapshot"))

        block.snapshotting = self.request("block.snapshot", done, limit, block, dir=folder)
        return block.snapshotting

    def forget(self, block):
        """the block is closed for good"""
        self.blocks.pop(block.ident, None)
        for token, (held, _, _) in list(self.tokens.items()):
            if held is block:
                del self.tokens[token]
        if self.pipes and block.ready:
            self.settle([self.request("block.close", lambda _: None, CLOSE, block)], CLOSE)
        block.ready = False
        with contextlib.suppress(OSError):
            os.unlink(self.saved(block, ".made"))
        shutil.rmtree(self.saved(block, ".snapshot"), ignore_errors=True)
        block.tell({"left": True})

    def open_stream(self, block, size):
        self.streams += 1
        number, raw = self.streams, secrets.token_bytes(16)
        self.tokens[raw] = (block, number, None)

        def done(reply):
            if reply.get("error"):
                self.tokens.pop(raw, None)
                if self.pipes:
                    block.tell({"open_failed": rexplugin.error_text(reply)[1]})
            elif raw in self.tokens:
                self.tokens[raw] = (block, number, time.monotonic() + DIAL)

        self.request("terminal.open", done, OPEN, block, stream_id=number,
                     token=base64.urlsafe_b64encode(raw).rstrip(b"=").decode(), size=size,
                     env=["TERM=xterm-256color", "COLORTERM=truecolor"])

    def cancel_stream(self, block, cause):
        if self.pipes and block.stream is not None:
            self.pipes.send({"type": "data.cancel", "block_id": block.block_id, "stream_id": block.stream, "cause": cause})
        block.stream = None

    def dialled(self, dial):
        """the first bytes of a data connection say which stream it is"""
        conn = dial[0]
        try:
            data = conn.recv(PREFACE - len(dial[1]))
        except BlockingIOError:
            return
        except OSError:
            data = b""
        dial[1] += data
        if data and len(dial[1]) < PREFACE:
            return
        self.dials.remove(dial)
        raw = next((t for t in self.tokens if hmac.compare_digest(b"\x01" + t, dial[1])), None)
        if raw:
            block, number, _ = self.tokens.pop(raw)
            block.stream = number
            conn.setblocking(True)
            block.tell({"stream": number}, conn.fileno())
        conn.close()

    # ---- what a block's process asks for

    def on_client(self, client):
        try:
            messages = client.read()
        except ValueError:
            messages = None
        for m in messages or []:
            self.on_message(client, m)
        if messages is None:
            self.clients.remove(client)
            client.sock.close()
            block = client.block
            if block and block.client is client:
                self.left(block)

    def left(self, block):
        """a block's process ended without closing the block: its pane was closed, or the server is stopping"""
        block.client = None
        block.left = time.monotonic()
        self.cancel_calls(block)
        if block.ready:
            self.snapshot(block, LAST_SNAPSHOT)

    def cancel_calls(self, block, number=None):
        for n, (then, _, owner) in list(self.waiting.items()):
            if owner is block and getattr(then, "call", None) is not None and number in (None, then.call):
                del self.waiting[n]
                self.pipes.send({"type": "cancel", "id": n, "cause": "abandoned"})

    def on_message(self, client, m):
        kind, block = m.get("do"), client.block
        if kind == "join":
            return self.join(client, m)
        if not block or self.blocks.get(block.ident) is not block:
            return
        if kind == "close":
            self.forget(block)
        elif kind == "call":
            self.call(block, m)
        elif kind == "cancel":
            self.cancel_calls(block, m["n"])
        elif not block.ready:
            return
        elif kind == "open":
            self.cancel_stream(block, "other")
            self.open_stream(block, m["size"])
        elif kind == "event":
            self.event(block, m["type"], m["payload"])

    def join(self, client, m):
        known = self.blocks.get(m["ident"])
        if known and known.block_id == m["block_id"]:
            client.block, known.client, known.left = known, client, None
        else:
            client.block = self.blocks[m["ident"]] = Block(m, client)
        if m["stamp"] != self.stamp:
            self.look("reload")
        block = client.block
        if block.ready:
            self.tell_joined(block)
        elif self.welcomed:
            self.place(block)
        elif not self.pipes:
            self.told = None

    def call(self, block, m):
        def fail(code, text):
            block.tell({"answer": m["n"], "ok": False, "code": code, "error": text})

        if not block.ready:
            return fail("block_unavailable", "the block is not running")
        name, args = m["method"], m["args"]
        method = (block.offer.get("methods") or {}).get(name)
        if method is None:
            return fail("method_not_found", "the block has no method named %s" % name)
        bad = blockapi.mismatch(args, method.get("input_schema"), empty=True)
        if bad:
            return fail("bad_request", bad)

        def done(reply):
            if reply.get("error"):
                return fail(*rexplugin.error_text(reply))
            block.tell({"answer": m["n"], "ok": True, "result": reply.get("result", {})})

        done.call = m["n"]
        self.request("block.call", done, None, block, method=name, args=args, caller=caller())

    # ---- what the program says

    def listen_to_program(self):
        if not self.pipes:
            return
        self.output()
        for message in self.pipes.read():
            if not self.pipes:
                return
            try:
                self.on_program(message)
            except (KeyError, TypeError, AttributeError, ValueError) as e:
                self.write_log("dactyl: a %s message was not understood: %r\n" % (str(message.get("type"))[:40], e))

    def on_program(self, m):
        kind = m.get("type")
        if kind == "welcome":
            return self.on_welcome(m)
        if kind == "reply":
            then = self.waiting.pop(m.get("id"), None)
            return then and then[0](m)
        if kind == "ping":
            return self.pipes.send({"type": "reply", "id": m.get("id"), "result": {}})
        block = next((b for b in self.blocks.values() if b.block_id == m.get("block_id")), None)
        if kind == "ack":
            if block:
                # one ack covers the events before it
                block.acks = {n: end for n, end in block.acks.items() if n > m.get("seq", 0)}
        elif kind == "block.action":
            self.pipes.send({"type": "ack", "block_id": m.get("block_id"), "seq": m.get("seq")})
            if block:
                self.action(block, m.get("action") or {})
        elif kind == "block.fault" and block:
            block.ready = False
            self.cancel_stream(block, "other")
            block.tell({"refused": "The block failed: %s. rex api call server.plugin_restart starts %s again." % (
                str(m.get("message") or "no reason given")[:300], self.name)})
            self.write_log("%s: block.fault: %s\n%s\n" % (block.block_id, m.get("message"), m.get("stack") or ""))
        elif kind == "data.closed" and block:
            block.tell({"ended": m.get("stream_id"), "count": m.get("count"), "result": m.get("terminal_result"),
                        "message": m.get("message")})
            if block.stream == m.get("stream_id"):
                block.stream = None
        elif kind not in ("bye", "ack", "block.fault", "data.closed") and "id" in m:
            self.pipes.send({"type": "reply", "id": m["id"], "error": {
                "code": "unsupported", "message": "dactyl does not answer %s requests" % str(kind)[:80]}})

    def on_welcome(self, m):
        problem = rexplugin.revision_problem(m)
        if problem:
            self.pipes.end(STOP_GRACE)
            self.drop()

            def edit(st):
                st.update(state="gave_up", exit=problem, program=self.built,
                          last_error={"message": problem, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})

            plugins.change_state(self.decl, edit)
            self.told = None
            return
        self.offers = {e["flavor"]: e for e in rexplugin.flavor_entries(m, [], self.name)}
        self.welcomed = True
        for block in list(self.blocks.values()):
            if block.client:
                self.place(block)

    def action(self, block, action):
        kind, payload = action.get("type"), action.get("payload") or {}
        if kind == "event":
            name = str(payload.get("name"))
            block.tell({"emit": name, "payload": payload.get("payload")})
            for other in self.blocks.values():
                if other is not block and other.session_id == block.session_id:
                    self.event(other, "block_event", {"block_id": block.block_id, "creator_name": block.offer["creator"],
                                                      "name": name, "payload": payload.get("payload")})
        elif kind == "close":
            block.tell({"close": True})
            self.forget(block)
        elif kind == "checkpoint":
            if block.ready:
                self.snapshot(block)
        elif kind == "api":
            threading.Thread(target=self.run_api, args=(block, payload), daemon=True).start()

    def run_api(self, block, payload):
        """a call the block makes to the server, answered with an api_response event"""
        method, args = str(payload.get("method") or ""), payload.get("args") or {}
        env = {k: v for k, v in os.environ.items() if k not in OURS}
        env.update(REX_SERVER="unix://" + self.core, REX_BLOCK=block.block_id)
        if method.startswith("session.") and block.session_id:
            args.setdefault("session_id", block.session_id)
        try:
            done = subprocess.run([sys.executable, "-B", CLI, "api", "call", method, json.dumps(args)], env=env,
                                  cwd=block.folder if os.path.isdir(block.folder) else "/", stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=API)
            if done.returncode:
                text = done.stderr.strip().removeprefix("Error: ")
                code, _, rest = text.partition(": ")
                known = rest and code.replace("_", "").isalpha() and code.islower()
                answer = {"error": {"code": code if known else "internal", "message": rest if known else text}}
            else:
                answer = {"result": json.loads(done.stdout or "{}")}
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            answer = {"error": {"code": "internal", "message": str(e)}}
        self.results.put((block, dict(answer, id=payload.get("id"))))
        os.write(self.waker, b".")

    def output(self):
        """what the program prints goes to its log, and to blocks that have no terminal ui"""
        while self.log is not None:
            try:
                data = os.read(self.log, 65536)
            except BlockingIOError:
                return
            if not data:
                os.close(self.log)
                self.log = None
                return
            text = data.decode("utf-8", "replace")
            self.write_log(text)
            for block in self.blocks.values():
                offer = block.offer or self.offers.get(block.flavor) or {}
                if not offer.get("ui"):
                    block.tell({"output": text})

    def write_log(self, text):
        path = log_path(self.name)
        with contextlib.suppress(OSError):
            if os.path.exists(path) and os.path.getsize(path) > LOG_SIZE:
                os.replace(path, path + ".old")
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as f:
                f.write(text)

    # ---- time

    def check_program(self, now):
        code = self.pipes.process.poll()
        if code is None and self.pipes.eof:
            with contextlib.suppress(subprocess.TimeoutExpired):
                code = self.pipes.process.wait(0.5)
        if code is not None:
            return self.crashed("exited with status %d" % code if code >= 0 else "killed by signal %d" % -code)
        if self.pipes.eof:
            return self.crashed("closed its pipe")
        if not self.welcomed:
            if now - self.started > START:
                self.crashed("no welcome within %d seconds" % START)
            return
        if now >= self.ping_at:
            self.ping_at = now + self.ping[0]

            def ponged(reply):
                if (reply.get("error") or {}).get("code") == "timeout":
                    self.crashed("did not answer a ping within %g seconds" % self.ping[1])

            self.request("ping", ponged, self.ping[1])
        if any(now > end for b in self.blocks.values() for end in b.acks.values()):
            return self.crashed("block_unresponsive: an event was not acknowledged within %d seconds" % ACK)
        for number, (then, end, _) in list(self.waiting.items()):
            if end and now > end and self.waiting.pop(number, None):
                self.pipes.send({"type": "cancel", "id": number, "cause": "deadline"})
                then({"error": {"code": "timeout", "message": "the plugin did not answer in time"}})
                if not self.pipes:
                    return
        for raw, (block, number, end) in list(self.tokens.items()):
            if end and now > end:
                del self.tokens[raw]
                self.pipes.send({"type": "data.cancel", "block_id": block.block_id, "stream_id": number, "cause": "deadline"})
                block.tell({"open_failed": "the plugin did not connect its data stream"})
        for block in self.blocks.values():
            if block.ready and now >= block.snapshot_at:
                self.snapshot(block)
        if now - self.started >= plugins.timing(self.found)[1] and self.state()["crashes"]:
            plugins.change_state(self.decl, plugins.healthy)

    def check_left(self, now):
        for block in [b for b in self.blocks.values() if b.left is not None and now >= b.looks]:
            block.looks = now + LOOK_AGAIN
            says = core_says(self.core, block.address) if block.address else "down"
            if says == "gone":
                self.forget(block)
            elif says == "down" or now - block.left > GIVE_UP:
                self.server_down = self.server_down or says == "down"
                if block.snapshotting in self.waiting:
                    self.settle([block.snapshotting], LAST_SNAPSHOT)
                self.blocks.pop(block.ident, None)

    def run(self):
        while True:
            now = time.monotonic()
            why = self.watch.poll()
            if why:
                self.look(why)
            if not self.gone and self.state().get("asked", 0) != self.asked:
                self.stop(RESTART_GRACE, SNAPSHOT)
                self.asked, self.told = self.state().get("asked", 0), None
            self.check_left(now)
            if self.pipes:
                self.check_program(now)
            elif not self.announce() and any(b.client for b in self.blocks.values()):
                self.start()
            if self.clients or self.blocks:
                self.empty_since = now
            elif self.server_down or now - self.empty_since > LINGER:
                return
            for dial in [d for d in self.dials if now > d[2]]:
                self.dials.remove(dial)
                dial[0].close()
            waits = [self.wake, self.listener, *self.clients, *[d[0] for d in self.dials]]
            waits += [self.data] if self.data else []
            waits += [self.pipes.rfd] if self.pipes and not self.pipes.eof else []
            waits += [self.log] if self.log is not None else []
            self.serve(select.select(waits, [], [], 0.1)[0])

    def serve(self, ready):
        if self.wake in ready:
            os.read(self.wake, 4096)
        while not self.results.empty():
            block, answer = self.results.get()
            self.event(block, "api_response", answer)
        self.listen_to_program()
        if self.data in ready and self.data:
            conn = self.data.accept()[0]
            conn.setblocking(False)
            self.dials.append([conn, b"", time.monotonic() + DIAL])
        for dial in [d for d in self.dials if d[0] in ready]:
            self.dialled(dial)
        if self.listener in ready:
            self.clients.append(Client(self.listener.accept()[0]))
        for client in [c for c in self.clients if c in ready]:
            self.on_client(client)


def caller():
    return {"client_id": "client:dactyl", "principal": {"kind": "peer", "transport": "unix", "uid": os.getuid()}}


def listen(path):
    with contextlib.suppress(OSError):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX)
    old = os.umask(0o177)
    try:
        server.bind(path)
    except OSError as e:
        server.close()
        raise OSError(e.errno, "the socket path %s cannot be used: %s" % (path, e)) from None
    finally:
        os.umask(old)
    server.listen(16)
    return server


def main(argv):
    name, config, core = argv
    if os.fork():
        os._exit(0)
    path = base_path(name, config, core)
    lock = os.open(path + ".lock", os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    errors = os.open(log_path(name), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(errors, 2)
    os.close(errors)
    listener = listen(path + ".sock")
    host = Host(name, config, core, listener)

    def leave(*_):
        host.server_down = True
        raise SystemExit

    signal.signal(signal.SIGTERM, leave)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        host.run()
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        listener.close()
        with contextlib.suppress(OSError):
            os.unlink(path + ".sock")
        host.stop(STOP_GRACE, LAST_SNAPSHOT)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
