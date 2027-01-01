#!/usr/bin/env python3
"""rex plugins that draw a terminal block, in dactyl-core terminals. run by smoke.sh, which sets up the throwaway server"""
import base64
import fcntl
import glob
import json
import os
import pty
import random
import re
import select
import struct
import subprocess
import sys
import termios
import time
import zlib

from harness import check, finish, run, until, program

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..")
REX = os.path.join(TOP, "..", "rex-cli", "rex")
LUA = os.path.join(TOP, "dactyl-lua")
PLUGIN = os.path.join(HERE, "stream_plugin.py")
if os.environ.get("DC_SESSION") != "rexlua" or os.environ["XDG_RUNTIME_DIR"].startswith("/run/"):
    sys.exit("run this through smoke.sh")
sys.path.insert(0, TOP)
import openclaims  # noqa: E402
import plugins  # noqa: E402


def rex(*argv):
    return run(sys.executable, "-B", REX, *argv)


def rexj(*argv):
    code, out, err = rex(*argv)
    try:
        return json.loads(out)
    except ValueError:
        return {"code": code, "out": out, "err": err}


root = os.path.abspath("streams")
os.makedirs(root)
log, deaf = root + "/wire.log", root + "/deaf"
config = os.path.join(os.environ["XDG_CONFIG_HOME"], "dactyl", "init.lua")
os.makedirs(os.path.dirname(config), exist_ok=True)


def declare(name="stream", more="", settings=""):
    env = '{ STREAM_LOG = %s, STREAM_DEAF = %s%s }' % (json.dumps(log), json.dumps(deaf), more)
    with open(config + ".new", "w") as f:
        f.write('rex.set("dactyl.plugin_backoff", "0.5,0.5,0.5")\nrex.set("dactyl.plugin_ping", "1,1")\n%s\n'
                'rex.plugin{ name = "%s", command = { %s }, env = %s, settings = { depth = 3 } }\n'
                % (settings, name, json.dumps(PLUGIN), env))
    os.replace(config + ".new", config)


def wire(*kinds):
    """the messages the program read, or those of these types"""
    try:
        with open(log) as f:
            found = [json.loads(line) for line in f]
    except OSError:
        return []
    return [m for m in found if not kinds or m["type"] in kinds]


def new(flavor, options="{}", *more):
    code, out, err = rex("block", "new", "-b", base, "example.stream." + flavor, options, "--json", *more)
    return json.loads(out)["block_ids"][0] if code == 0 else err


def screen(block):
    return rex("block", "capture", "-b", block)[1]


def shows(block, text, seconds=10):
    return until(lambda: text in screen(block), seconds)


def call(block, *argv):
    return rex("block", "call", *argv, "-b", block)


def press(block, *keys):
    return rex("block", "send-key", "-b", block, *keys)


def address(block):
    return block.split(":", 1)[1]


def dcore(*argv):
    return run("dcore", *argv)


declare()
base = rexj("new", "streams", "--json", "--", "sleep", "600")["block_ids"][0]
types = {t["flavor"]: t for t in rexj("block", "types", "--json").get("block_types", [])}
check("the plugin's flavors are block types", types.get("example.stream.echo", {}).get("state") == "available", types)
check("a ui that is no terminal is unavailable", types["example.stream.web"]["state"] == "unavailable: ui_unsupported", types)
code, out, err = rex("block", "new", "-b", base, "example.stream.web")
check("and its block is refused with the ui named", code == 1 and "com.example.web" in err and "ui_unsupported" in err, err)
code, out, err = rex("block", "new", "-b", base, "example.stream.echo", '{"wrong": 1}')
check("options are held to the flavor's schema", code == 1 and "bad_request" in err and "wrong" in err, err)

# drawing, typing and resizing
open(log, "w").close()
echo = new("echo", '{"word": "hello"}')
check("a terminal block draws in its pane", shows(echo, "echo hello #1"), screen(echo))
hello = wire("hello")[0]
check("hello names the endpoint, the folders and the settings", hello["settings"] == {"depth": 3} and os.path.isdir(hello["state_dir"])
      and os.path.isdir(hello["scratch_dir"]) and os.path.exists(hello["data_endpoint"]), hello)
made = wire("block.create")[0]
check("block.create names the block, its flavor and who asked", made["block_id"] == echo and made["flavor"] == "echo"
      and made["creator"] == "example.stream" and made["options"] == {"word": "hello"} and made["caller"]["client_id"], made)
opened = wire("terminal.open")[0]
check("terminal.open has a token of 16 bytes and the terminal's variables", len(opened["token"]) == 22
      and "TERM=xterm-256color" in opened["env"] and opened["timeout_ms"] == 5000, opened)
rex("block", "send", "-b", echo, "x")
check("rex send reaches the program", shows(echo, "key 'x'"), screen(echo))
press(echo, "enter")
check("rex send-key reaches the program", shows(echo, r"key '\r'"), screen(echo))
press(echo, "q")
check("a key that closes other blocks is the program's own", shows(echo, "key 'q'"), screen(echo))
rex("block", "call", "resize", '{"columns": 70, "rows": 20}', "-b", echo)
check("a new size is reported", shows(echo, "size 70x20"), screen(echo))
cells = rexj("api", "call", "terminal.modes", json.dumps({"terminal": address(echo)}))
check("with the terminal's cell size", "cell %dx%d" % (cells["cell_width_px"], cells["cell_height_px"]) in screen(echo),
      (cells, screen(echo)))
check("the block hears that it is in a session", until(lambda: any(m["event"]["type"] == "session_attached" for m in wire("block.event"))))

# methods and events
check("a method answers", json.loads(call(echo, "count")[1])["count"] == 3, call(echo, "count"))
code, out, err = call(echo, "say")
check("arguments are held to the method's schema", code == 1 and "bad_request" in err and "text" in err, err)
code, out, err = call(echo, "nosuch")
check("an unknown method", code == 1 and "nosuch" in err, err)
import blockapi  # noqa: E402
path, info = blockapi.find(address(echo))
check("the block says which plugin made it", info and (info["plugin"], info["creator"]) == ("stream", "example.stream"), info)
listener = blockapi.connect(path, 5)
lines = listener.makefile("r")
listener.sendall(b'{"subscribe": true}\n')
lines.readline()
call(echo, "say", '{"text": "there"}')
check("an event it emits reaches a subscriber", json.loads(lines.readline()) == {"event": "said", "payload": {"text": "there"}})
code, out, err = run(LUA, "do", "-b", echo, "-e", 'rex.call("block.method", { block_id = "%s", method = "say", args = { text = "there" } }) '
                     'local ev = rex.wait("example.stream.said", nil, 8) return ev and ev.creator_name .. " " .. ev.text' % echo)
check("and a script that waits for it", out.strip() == '"example.stream there"', (out, err))
listener.close()
check("and what it draws outside input shows", shows(echo, "said there"), screen(echo))
call(echo, "api", '{"method": "session.view"}')
check("a call it makes to the server is answered", shows(echo, '"result"'), screen(echo))
call(echo, "api", '{"method": "session.nosuch"}')
check("and a wrong one gets an error", shows(echo, '"error"'), screen(echo))

# one process, many blocks
second = new("echo", '{"word": "two"}')
shows(second, "echo two")
one, two = json.loads(call(echo, "count")[1]), json.loads(call(second, "count")[1])
check("one process serves both blocks", one["pid"] == two["pid"] and one["blocks"] == 2 and len(wire("hello")) == 1, (one, two))
waits = subprocess.Popen([sys.executable, "-B", REX, "block", "call", "wait", "-b", second], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
until(lambda: any(m["method"] == "wait" for m in wire("block.call")))
waits.kill()
waits.wait()
check("a caller that leaves cancels its call", until(lambda: any(m["cause"] == "abandoned" for m in wire("cancel"))), wire("cancel"))
rex("block", "close", second)
check("closing a pane closes that block alone", until(lambda: [m["block_id"] for m in wire("block.close")] == [second]), wire("block.close"))
check("the other goes on", json.loads(call(echo, "count")[1])["pid"] == one["pid"])

# what a program finds when it runs rex, as plugins do to open files and splits
env = program(one["pid"])[1]
check("it is not taken for a program of the first block", not {"DC_TERMINAL_ID", "DC_SCOPE", "OSC7577_TOKEN"} & set(env)
      and env["TERM"] == "dumb" and env["REX_SERVER"].startswith("unix:///"), env)
env.pop("DC_SOCKET")
found = subprocess.run(["rex", "--autostart=false", "block", "list", "-A", "-q"], env=dict(env, REX_BLOCK=echo), capture_output=True, text=True)
check("rex on its PATH reaches this server", echo in found.stdout, (found, env["PATH"]))
check("and so does the one REX_BIN_DIR names", os.path.samefile(os.path.join(env.get("REX_BIN_DIR", "/"), "rex"), REX), env.get("REX_BIN_DIR"))
split = subprocess.run(["rex", "--autostart=false", "split", "--json", "--", "sleep", "600"], env=dict(env, REX_BLOCK=echo),
                       capture_output=True, text=True)
check("and splits beside its own block", split.returncode == 0 and json.loads(split.stdout)["anchor_block_id"] == echo, split)
rex("block", "close", json.loads(split.stdout or '{"block_ids": [""]}')["block_ids"][0])

# the ways a stream ends
press(echo, "s")
check("a stopped terminal says how to go on", shows(echo, "stopped. Press a key"), screen(echo))
press(echo, "a")
check("and the next key opens a new stream", shows(echo, "echo hello #3"), screen(echo))
press(echo, "f")
check("a failed terminal gives the reason", shows(echo, "failed: no luck"), screen(echo))
press(echo, "a")
shows(echo, "echo hello #4")
press(echo, "h")
check("a stream that ends without a word is an error", shows(echo, "ended without a reason"), screen(echo))
press(echo, "a")
check("a key starts it again", shows(echo, "echo hello #5"), screen(echo))
third = new("echo", '{"word": "three"}')
shows(third, "echo three")
press(third, "d")
check("a done terminal closes the block", until(lambda: third in [m["block_id"] for m in wire("block.close")])
      and until(lambda: third not in rex("block", "ls", "-A", "-q")[1]), rex("block", "ls", "-A"))
third = new("echo")
shows(third, "echo -")
call(third, "finish")
check("so does the plugin's own close action", until(lambda: third not in rex("block", "ls", "-A", "-q")[1]), rex("block", "ls", "-A"))
broken = new("echo", '{"word": "bad"}')
shows(broken, "echo bad")
call(broken, "fault")
check("a fault takes one block down", shows(broken, "The block failed: it broke"), screen(broken))
check("and is told apart from the plugin", json.loads(call(echo, "count")[1])["pid"] == one["pid"])
code, out, err = call(broken, "count")
check("a failed block takes no calls", code == 1 and "block_unavailable" in err, err)
closes = len(wire("block.close"))
rex("block", "close", broken)
time.sleep(1.5)
check("and is not closed a second time", len(wire("block.close")) == closes, wire("block.close"))

# pictures, in a terminal of the test's own: dactyl-core leaves them to whoever shows the pane
class Term:
    def __init__(self, flavor):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execv(sys.executable, [sys.executable, "-B", plugins.ME, "run", "example.stream." + flavor, "--config", config,
                                      "--id", flavor + "-pty", "--options", "{}"])
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 60, 0, 0))
        self.seen = b""

    def has(self, want, seconds=10):
        end = time.monotonic() + seconds
        while want not in self.seen and time.monotonic() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                self.seen += os.read(self.fd, 65536)
        return want in self.seen

    def press(self, data):
        os.write(self.fd, data)

    def ended(self):
        # macos keeps a program that ended until its terminal is read
        while select.select([self.fd], [], [], 2)[0]:
            try:
                if not os.read(self.fd, 65536):
                    break
            except OSError:
                break
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


t = Term("picture")
check("it asks the terminal how large a cell is", t.has(b"\x1b[16t"), t.seen)
t.press(b"\x1b[6;21")
time.sleep(0.05)
t.press(b";11t")
check("and passes the answer on", t.has(b"size 60x20 cell 11x21"), t.seen)
pixels = base64.b64encode(bytes([200, 40, 40]) * 64)
check("a kitty picture passes unchanged", t.has(b"\x1b_Ga=T,f=24,s=8,v=8,i=77,c=6,r=3;" + pixels + b"\x1b\\"), t.seen)
t.press(b"\x1b_Gi=77;OK\x1b\\")
check("and so does the terminal's answer", t.has(b"picture i=77;OK"), t.seen)
t.press(b"\x1b[I")
check("focus is an event", until(lambda: any(m["event"] == {"type": "focus", "payload": {"action": "in"}} for m in wire("block.event"))))
t.press(b"y")
check("and no input, as the program did not ask for it", t.has(b"key 'y'") and b"[I'" not in t.seen, t.seen)
fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 21, 61, 61 * 8, 21 * 16))
check("a pty that knows its pixels is not asked", t.has(b"size 61x21 cell 8x16"), t.seen)
t.press(b"d")
check("the pictures are removed at the end", t.has(b"\x1b_Ga=d,d=A"), t.seen)
check("with status 0", t.ended() == 0)

# the window takes no pictures in shared memory, so they are put into the stream
t = Term("memory")
t.has(b"\x1b[16t")
t.press(b"\x1b[6;21;11t")
check("the text around a picture in shared memory stays in order", t.has(b"last\r\n")
      and re.sub(rb"(\x1b_G.*?\x1b\\)+", b"|", t.seen, flags=re.S).endswith(b"before|between|after|last\r\n"), t.seen[-400:])
sent = {}
for keys, data in re.findall(rb"\x1b_G([^;]*);([^\x1b]*)\x1b\\", t.seen):
    keys = dict(k.split(b"=") for k in keys.split(b","))
    if b"d" not in keys:
        sent.setdefault(keys.get(b"i", b"5"), [keys, b""])[1] += data
check("it is sent in the stream, compressed and in parts", sent[b"5"][0] == {b"a": b"t", b"q": b"2", b"f": b"32", b"s": b"64", b"v": b"32", b"i": b"5",
      b"o": b"z", b"m": b"1"} and zlib.decompress(base64.b64decode(sent[b"5"][1])) == random.Random(1).randbytes(8192), sent.get(b"5"))
check("from its offset, however the command was cut", b"t" not in sent[b"6"][0] and zlib.decompress(base64.b64decode(sent[b"6"][1])) == b"abc" * 8,
      sent.get(b"6"))
check("one whose memory is missing passes unchanged", sent[b"7"][0].get(b"t") == b"s", sent.get(b"7"))
check("no shared memory is left behind", not glob.glob("/dev/shm/dstream-*"), glob.glob("/dev/shm/dstream-*"))
t.press(b"d")
t.has(b"\x1b_Ga=d,d=A")
check("with status 0", t.ended() == 0)

# files: rex open leaves them to the desktop's app, and session.open_items gives them to the block that claims them
opener = root + "/opener"
with open(opener, "w") as f:
    f.write('#!/bin/sh\necho "$1" >> %s/opened\n' % root)
os.chmod(opener, 0o755)
os.environ.update(REX_OPENER=opener, REX_BLOCK=echo)
for name, content in (("a.txt", b"a"), ("b.md", b"b"), ("words", b"plain words"), ("no.txt", b"x"), ("c.bin", b"\0\1")):
    with open(os.path.join(root, name), "wb") as f:
        f.write(content)


def listed():
    return {b["block_id"]: b["flavor"] for b in rexj("block", "list", "-A", "--json")["blocks"]}


def opened_by(*argv):
    before = listed()
    done = rex(*argv)
    return {k: v for k, v in listed().items() if k not in before}, done


def open_items(*names):
    return opened_by("api", "call", "session.open_items", json.dumps({"items": [{"path": os.path.join(root, n)} for n in names]}))


def close_all(blocks):
    for one in blocks:
        rex("block", "close", one)


got, done = opened_by("open", root + "/a.txt", root + "/c.bin", "https://example.com/")
with open(root + "/opened") as f:
    outside = f.read().split()
check("rex open uses the desktop's app, claimed type or not", not got and done[0] == 0
      and outside == [root + "/a.txt", root + "/c.bin", "https://example.com/"], (got, outside))
got, done = open_items("a.txt", "b.md", "words")
viewer = next(iter(got), "")
check("open_items gives text files to the block that claims text", list(got.values()) == ["example.stream.viewer"]
      and json.loads(done[1])["block_ids"] == list(got), (got, done))
check("all in one block, as the claim takes many", shows(viewer, "opened file a.txt text/plain")
      and "opened file b.md text/markdown" in screen(viewer) and "opened file words text/plain" in screen(viewer), screen(viewer))
sent = [m for m in wire("block.call") if m["method"] == "open"][-1]["args"]
check("each item with its path and size", sent["items"][0] == {"kind": "file", "name": "a.txt", "mime": "text/plain", "size": 1,
      "path": root + "/a.txt"} and sent["index"] == 0, sent)
code, out, err = call(viewer, "drop", '{"at": {"x": 1, "y": 2}, "items": [{"kind": "file", "name": "d.txt", "mime": "text/plain"}]}')
check("a drop is a method call like any other", code == 0 and shows(viewer, "dropped file d.txt"), err)
close_all(got)
got, done = open_items("c.bin")
check("a fallback claim takes the rest", list(got.values()) == ["example.stream.anything"] and done[0] == 0, (got, done))
close_all(got)
got, done = opened_by("api", "call", "session.open_items", json.dumps({"items": [{"path": root + "/c.bin"}], "direction": "vertical"}))
check("a direction is taken", list(got.values()) == ["example.stream.anything"], (got, done))
close_all(got)
got, done = open_items("no.txt")
check("a file every block declines is not opened", not got and done[0] != 0, (got, done))
found = {"block_types": [], "settings": [], "plugins": [
    {"name": n, "flavors": [{"flavor": n + ".view", "open": [{"types": t}]}]}
    for n, t in (("b", ["image/*"]), ("a", ["image/*"]), ("any", ["*/*"]), ("png", ["image/png"]))]}
order = [f for f, _ in openclaims.claims(found, "image/png")]
check("the closest claim is first, then the plugin named first", order == ["png.view", "b.view", "a.view", "any.view"], order)
found["settings"] = [{"key": "open.handlers.image/*", "value": "any.view"}, {"key": "open.handlers.image/png", "value": "a.view"},
                     {"key": "open.handlers.text/csv", "value": "b.view"}, {"key": "open.handlers.image/png", "value": "b.view"}]
order = [f for f, _ in openclaims.claims(found, "image/png")]
check("open.handlers comes before every claim", order == ["b.view", "any.view", "png.view", "a.view"], order)
declare(settings='rex.set("open.handlers.text/plain", "example.stream.anything")')
rex("config", "reload")
got, done = open_items("a.txt")
check("and picks the block when the file sets it", list(got.values()) == ["example.stream.anything"], (got, done))
close_all(got)
declare()
rex("config", "reload")

# a block a plugin starts opens in the folder of the block that asked
before = listed()
call(echo, "api", json.dumps({"method": "session.new_split", "args": {"anchor_id": echo, "direction": "vertical", "side": "after",
                              "layout": {"block": {"flavor": "com.superlogical.terminal.shell"}}}}))
until(lambda: len(listed()) > len(before))
made = next((b for b in rexj("block", "list", "-A", "--json")["blocks"] if b["block_id"] not in before), {})
check("a split asked for by a plugin starts in its block's folder", made.get("cwd") == os.getcwd(), made)
rex("block", "close", made.get("block_id", ""))

# pictures sent while nobody shows the pane
gallery = new("gallery")
time.sleep(1)
call(gallery, "paint")
time.sleep(0.5)
check("a painted gallery draws once", "drawn for" not in screen(gallery), screen(gallery))
terminal, side = pty.openpty()
fcntl.ioctl(side, termios.TIOCSWINSZ, struct.pack("HHHH", 120, 200, 0, 0))
viewer = subprocess.Popen(["dcore", "attach", address(gallery)], stdin=side, stdout=side, stderr=side, start_new_session=True)
os.close(side)
seen = bytearray()


def viewer_sees(text):
    if select.select([terminal], [], [], 0.1)[0]:
        seen.extend(os.read(terminal, 65536))
    return text in seen


check("a viewer that comes later gets the picture drawn again", until(lambda: viewer_sees(b"\x1b_Ga=T,f=24"), 10), bytes(seen[-600:]))
check("at the size the pane has", until(lambda: viewer_sees(b"drawn for ") and "drawn for " in screen(gallery), 5), screen(gallery))
viewer.kill()
viewer.wait()
os.close(terminal)
rex("block", "close", gallery)
del os.environ["REX_BLOCK"]
check("rex block list shows each block's flavor", "example.stream.echo" in rex("block", "list", "-A")[1]
      and listed()[base] == "com.superlogical.terminal.shell", rex("block", "list", "-A"))

# restarts
starts = len(wire("hello"))
restarted = rex("do", "-e", 'rex.plugin.restart("stream")')
check("rex.plugin.restart", restarted[0] == 0, restarted)
check("the block comes back with what it saved", shows(echo, "echo hello+restored"), screen(echo))
check("after a snapshot and a shutdown", wire("shutdown")[-1]["grace_ms"] == 5000 and wire("block.restore")[0]["block_id"] == echo
      and wire("block.restore")[0]["options"] == {"word": "hello"}, wire("shutdown"))
starts = len(wire("hello"))
open(deaf, "w").close()
check("a plugin that misses its pings is started again", until(lambda: len(wire("hello")) > starts, 15), wire("ping"))
status = rexj("server", "status", "--json")["plugins"][0]
check("and rex server status says why", "did not answer a ping" in status["last_error"]["message"], status)
os.unlink(deaf)
check("the block is drawn again", shows(echo, "+restored", 15), screen(echo))
pid = json.loads(call(echo, "count")[1])["pid"]
os.kill(pid, 9)
check("a killed plugin too", until(lambda: call(echo, "count")[0] == 0 and json.loads(call(echo, "count")[1])["pid"] != pid, 15), screen(echo))

# a server restart
made = rexj("api", "call", "session.new_split", json.dumps({"anchor_id": base, "direction": "vertical", "side": "after", "layout": {
    "block": {"flavor": "example.stream.echo", "options": {"word": "api"}}}}))
other = made["block_ids"][0]
check("the server's own call starts such a block too", shows(other, "echo api"), made)
finished = len(wire("block.close"))
shutdowns, restores = len(wire("shutdown")), len(wire("block.restore"))
dcore("server", "stop")
check("the server's end stops the plugin", until(lambda: len(wire("shutdown")) > shutdowns, 15) and wire("stopping")
      and wire("shutdown")[-1]["grace_ms"] == 1000, wire("stopping", "shutdown"))
time.sleep(1)
# a restored program is started from the user's shell, and zsh asks questions in a home without its files
os.environ["SHELL"] = "/bin/sh"
dcore("server", "start")
check("the next server restores the block", until(lambda: len(wire("block.restore")) > restores, 20)
      and until(lambda: {echo, other} <= {m["block_id"] for m in wire("block.restore")[restores:]}), dcore("ls", "--json"))
check("which draws and types", shows(echo, "+restored") and press(echo, "z")[0] == 0 and shows(echo, "key 'z'"), screen(echo))
check("in both panes", shows(other, "echo api+restored"), screen(other))
rex("block", "close", other)
until(lambda: other in [m["block_id"] for m in wire("block.close")])
finished += 1
check("and was never closed", len(wire("block.close")) == finished, wire("block.close"))
base = rexj("new", "streams2", "--json", "--", "sleep", "600")["block_ids"][0]

# a wrong revision
declare(more=", STREAM_REVISION = \"999\"")
rex("config", "reload")
check("a revision above the host's is not run", shows(echo, "speaks revisions 0 to 69"), screen(echo))
starts = len(wire("hello"))
time.sleep(2)
check("nor tried again", len(wire("hello")) == starts)
declare()
rex("config", "reload")
check("until its entry changes", shows(echo, "echo hello+restored", 15), screen(echo))

rex("block", "close", echo)
check("the plugin ends after its last block", until(lambda: wire()[-1]["type"] == "shutdown", 10), wire()[-3:])
rex("block", "close", base)
finish("rex plugin streams")
