#!/usr/bin/env python3
# run: python3 clients/linux/tools/test_bring_over.py
import base64
import contextlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SETUP = ROOT / "clients/linux/setup"
TOOL = SETUP / "bring-over.py"

# a window that keeps its spaces in a file. a folder named "refused" is turned down
WINDOW = '''#!%s
import json, os, sys, time
home = os.environ["HERDR_APP_HOME"]
path = os.path.join(home, "window.json")
if not os.path.exists(path):
    sys.exit("herdr-app isn't running")
w = json.load(open(path))
def new(kind):
    w["next"] += 1
    return kind + str(w["next"])
def block(ident, **content):
    return {"type": "block", "id": ident, "content": content}
def mirror():
    spaces = [{**{k: v for k, v in s.items() if k != "tabs"}, "tabs": [{"id": t["id"], "name": t.get("name", ""), "root": {"type": "row", "children": [
        block(x["pane"], terminal=x["terminal"]) for x in t["terminals"]] + [block(m, mod="dactyl-files") for m in t.get("mods", [])]}}
        for t in s["tabs"]]} for s in w["spaces"]]
    at = os.path.join(os.environ["XDG_STATE_HOME"], "dactyl-core/default")
    os.makedirs(at, exist_ok=True)
    json.dump({"herdr-app": {"value": {"spaces": spaces}}}, open(at + "/docs.json", "w"))
def tab(space, a):
    pane = new("p")
    t = {"id": new("t"), "name": a.get("name") or "", "terminals": [{"pane": pane, "terminal": new("x")}], "folder": a.get("folder")}
    space["tabs"].append(t)
    return t
out = {}
if sys.argv[1] == "status":
    out = {"layout": w["layout"]}
elif sys.argv[1] == "ls":
    out = None if w.get("muted") else {"spaces": w["spaces"]}
else:
    name = sys.argv[2]
    a = json.loads(sys.argv[3]) if sys.argv[3].startswith("{") else {sys.argv[3][2:]: sys.argv[4]}
    w["did"].append([name, a])
    if name == "space.new":
        time.sleep(w.get("slow", 0))
        if w.get("stop_in"):
            open(os.path.join(home, "dactyl/bring-over.stop"), "w").write(w["stop_in"])
        s = {"id": new("s"), "name": a.get("name") or "", "folder": a["folder"], "tabs": []}
        w["spaces"].append(s)
        out = {"space": s["id"], "tab": tab(s, {"name": a.get("tab"), "folder": a["folder"]})["id"]}
    elif name == "tab.new":
        if a["folder"].endswith("refused"):
            sys.exit("no such folder")
        if a["folder"].endswith("cut-short"):
            os.kill(os.getppid(), 9)
            sys.exit()
        out = {"tab": tab(next(s for s in w["spaces"] if s["id"] == a["space"]), a)["id"]}
    elif name == "pane.split":
        t = next(t for s in w["spaces"] for t in s["tabs"] if any(x["pane"] == a["pane"] for x in t["terminals"]))
        t["terminals"].append({"pane": new("p"), "terminal": new("x")})
        out = {"pane": t["terminals"][-1]["pane"]}
    elif name == "space.close":
        w["spaces"] = [s for s in w["spaces"] if s["id"] != a["id"]]
        w["muted"] = w.get("mute")
        if w.get("hang"):
            json.dump(w["hang"], open(os.environ["HOME"] + "/extra.json", "w"))
    elif name == "app.theme" and a["name"] == "ink" and w.get("no_ink"):
        sys.exit("no theme named ink")
    elif name == "app.theme" and os.path.exists(os.path.join(home, f"layouts/{w['layout']}.json")):
        picked = os.path.join(home, f"layouts/.state/{w['layout']}.json")
        state = json.load(open(picked)) if os.path.exists(picked) else {}
        theme = state.get("theme") or json.load(open(os.path.join(home, f"layouts/{w['layout']}.json"))).get("theme") or {}
        os.makedirs(os.path.dirname(picked), exist_ok=True)
        json.dump({**state, "theme": {**theme, "light" if a["name"].endswith(("-light", "paper")) else "dark": a["name"]}}, open(picked, "w"))
json.dump(w, open(path + ".new", "w"))
os.replace(path + ".new", path)
if sys.argv[1] == "do":
    mirror()
print(json.dumps(out))
''' % sys.executable

CORE = '''#!%s
import json, os, sys
open(os.environ["HOME"] + "/core.log", "a").write(json.dumps(sys.argv[1:]) + "\\n")
home = os.environ["HOME"]
def held(name, fallback):
    try:
        return json.load(open(home + "/" + name))
    except OSError:
        return fallback
if sys.argv[1] == "ls":
    docs = json.load(open(os.environ["XDG_STATE_HOME"] + "/dactyl-core/default/docs.json"))
    made = [x["content"]["terminal"] for s in docs["herdr-app"]["value"]["spaces"] for t in s["tabs"] for x in t["root"].get("children", [t["root"]]) if "terminal" in x.get("content", {})]
    print(json.dumps({"terminals": [{"address": a} for a in made + list(held("extra.json", {}))]}))
    sys.exit()
if sys.argv[1] == "get":
    extra = held("extra.json", {})
    if sys.argv[2] in extra:
        print(json.dumps(extra[sys.argv[2]]))
        sys.exit()
    pid = 1000000 + int(sys.argv[2][1:])
    io = f"{home}/proc/{pid}/io"
    if not os.path.exists(io):
        os.makedirs(os.path.dirname(io))
        open(io, "w").write("rchar: 100\\n")
    busy = sys.argv[2] in held("busy.json", [])
    print(json.dumps({"pid": pid, "state": "live", "foreground": {"pid": 7 if busy else pid, "name": "vim" if busy else "zsh"}}))
    sys.exit()
if sys.argv[1] == "read":
    print("$ ")
    sys.exit()
target = sys.argv[4]
if "bare" in target:
    print(json.dumps({"error": {"kind": "hc_missing", "message": target + " has no dcore", "hint": ""}}), file=sys.stderr); sys.exit(1)
if "off" in target:
    print(json.dumps({"error": {"kind": "unreachable", "message": "cannot reach " + target + ": timed out", "hint": ""}}), file=sys.stderr); sys.exit(1)
print("{}")
''' % sys.executable

# remembers the server and says it is connected
BRIDGE = '''import json, os, sys
state = os.path.join(os.environ["XDG_STATE_HOME"], "dactyl/rex")
os.makedirs(state)
json.dump({"servers": [{"id": "aa", "target": sys.argv[3], "want": True}]}, open(state + "/servers.json", "w"))
json.dump({"state": "connected"}, open(state + "/aa.status.json", "w"))
'''

spec = importlib.util.spec_from_file_location("rex_bridge_test", ROOT / "compat/rex-bridge/test.py")
rex_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rex_test)


class Rex(rex_test.Fake):
    """a rex server with a split window, a floating pane, a pane on another computer and a files pane"""

    def __init__(self, path, work):
        self.work, self.version, self.colors = work, {"rex_version": "1.1.0", "commit": "c0"}, bytes.fromhex("fafafa202020c04040")
        self.shift, self.columns = 0, 80
        super().__init__(str(path), 57)

    def block(self, ident, host="here", **more):
        return {**rex_test.SHELL, "block_id": ident, "host_id": host, **more}

    def control(self, msg, send):
        method, p = msg.get("method"), msg.get("payload") or {}
        palette = bytes.fromhex("".join(c[1:] for c in ANSI))

        def reply(payload):
            send(1, json.dumps({"type": "response", "id": msg["id"], "payload": payload}).encode())

        def split(direction, before, after):
            return {"split": {"direction": direction, "ratio": 0.5, "before": before, "after": after}}

        if method == "server.version":
            return reply(self.version)
        if method == "server.status":
            return reply({"host_id": "here"})
        if method == "session.list":
            return reply({"sessions": [{"session_id": "session:s1"}]})
        if method in ("session.view", "session.attach"):
            view = {"session_id": "session:s1", "label": "lantern", "windows": [
                {"window_id": "window:w1", "label": "dev", "layers": [
                    {"kind": "tiled", "layout": split("vertical", {"block_id": "a"}, split("horizontal", {"block_id": "b"}, {"block_id": "files"})),
                     "blocks": [self.block("a"), self.block("b"), {**rex_test.FILES, "block_id": "files"}]},
                    {"kind": "floating", "layout": {"block_id": "c"}, "blocks": [self.block("c", host="far")]}]},
                {"window_id": "window:w2", "label": "Window 0123abcd", "layers": [{"kind": "tiled", "layout": {"block_id": "d"}, "blocks": [self.block("d")]}]}]}
            return reply(view if method == "session.view" else {"view": view})
        if method == "com.superlogical.terminal.process":
            return reply({"foreground": {"cwd": str(self.work / ("api" if p["block_id"] == "d" else "site"))}})
        if method == "com.superlogical.terminal.format":
            return reply({"content": "".join(f"\x1b]4;{i};rgb:{c[1:3]}/{c[3:5]}/{c[5:7]}\x1b\\" for i, c in enumerate(ANSI))})
        if method == "data.connect":
            records = b"".join(b"\x01" + self.colors[n:n + 3] + bytes(4) for n in (0, 3, 6))
            head = b"GHOSTSNP\x01\x00\x01\x00" + bytes(8) + struct.pack("<HH", self.columns, 24)
            snapshot = (head.ljust(83, b"\0") + records).ljust(123 + (self.columns + 7) // 8 + self.shift, b"\0") + palette + bytes(400)
            self.opening = b"\x81" + bytes(23) + struct.pack("<Q", 7), snapshot
        super().control(msg, send)


ANSI = ["#202020", "#a02020", "#208020", "#a08020", "#2040a0", "#802080", "#208080", "#b0b0b0"] * 2
SECRET = "hunter2-not-for-anyone"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value))


def pane(ident, terminal):
    return {"type": "block", "id": ident, "content": {"terminal": terminal}}


class BringOver(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="bring-over-test-"))
        self.addCleanup(shutil.rmtree, self.home)
        self.app = self.home / ".herdr-app-dactyl"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for name, text in (("herdr-app", WINDOW), ("dactyl-core", CORE)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        # hc must never be asked: asking can start herdr-core
        (self.bin / "hc").write_text('#!/bin/sh\necho called >>"$HOME/hc.log"\n')
        (self.bin / "hc").chmod(0o755)
        for folder in ("work/site", "work/api"):
            (self.home / folder).mkdir(parents=True)
        self.env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "XDG_CONFIG_HOME": str(self.home / ".config"),
                    "XDG_STATE_HOME": str(self.home / ".state"), "XDG_DATA_HOME": str(self.home / ".data"),
                    "XDG_RUNTIME_DIR": str(self.home / "run"), "DACTYL_PROC": str(self.home / "proc"), "TMPDIR": tempfile.gettempdir(), "PYTHONDONTWRITEBYTECODE": "1"}
        (self.home / "run").mkdir(mode=0o700)
        (self.home / "proc").mkdir()

    def tool(self, *args, **env):
        return subprocess.run([sys.executable, str(TOOL), *args], env={**self.env, **env}, capture_output=True, text=True, timeout=60)

    def find(self, **env):
        done = self.tool("find", "--json", **env)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.said = done.stdout
        found = json.loads(done.stdout)
        self.items = {i["id"]: i for s in found["sources"] for i in s["items"]}
        return found

    def apply(self, *items, **env):
        done = self.tool("apply", *items, **env)
        self.assertEqual(done.stderr, "")
        lines = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([x["item"] for x in lines], [i for i in items if not i.startswith("--")])
        self.assertEqual(done.returncode, int(any(x["state"] in ("failed", "partly") for x in lines)))
        return lines[0] if len(lines) == 1 else lines

    def dactyl(self, layout="dactyl"):
        for name in ("keys.json", "settings.json", "dactyl/x"):
            write(self.app / name, {})
        sys.path.insert(0, str(SETUP))
        import merge
        with contextlib.redirect_stdout(io.StringIO()):
            merge.main(str(ROOT / "clients/linux"), str(self.app), False)
        write(self.app / "shared.json", {"layout": layout})
        for name in ("dactyl", "dactyl-glass"):
            write(self.app / f"layouts/{name}.json", {"theme": {"dark": name, "light": name + "-light"}})
        write(self.app / "window.json", {"layout": layout, "spaces": [], "next": 0, "did": []})

    def window(self):
        return json.loads((self.app / "window.json").read_text())

    def herdr(self):
        w = self.home / "work"
        write(self.home / ".state/herdr-core/default/docs.json", {"herdr-app": {"version": 3, "value": {"spaces": [
            {"id": "old1", "name": "site", "folder": str(w / "site"), "tabs": [
                {"id": "a", "name": "dev", "root": {"type": "row", "children": [pane("b1", "t1"), pane("b2", "t2")]}},
                {"id": "b", "name": None, "root": pane("b3", "t3")}]},
            {"id": "old2", "name": "gone", "folder": str(w / "api/removed/deep"), "tabs": [{"id": "c", "name": None, "root": pane("b4", "t4")}]}]}}})
        write(self.home / ".state/herdr-core/default/terminals.json", {"terminals": {
            "1": {"address": "t1", "cwd": str(w), "last_cwd": str(w / "site"), "argv": ["tool", "--token", SECRET]},
            "3": {"address": "t3", "cwd": str(w), "foreground": {"cwd": str(w / "api"), "argv": [SECRET]}}}})
        write(self.home / ".state/herdr-core/default/machines.json", [
            {"name": "box", "target": "me@box.example"}, {"name": "shop", "target": "me@bare.example:2222"}, {"name": "den", "target": "me@off.example"},
            {"name": "run", "target": f"tool --key {SECRET}", "via": True}, {"name": "brief", "target": "x", "temporary": True}])
        write(self.home / ".config/herdr-space-folders.json", {"list": [{"id": "g1", "name": "Clients"}], "of": {"old1": "g1"}})
        app = self.home / ".config/herdr-app"
        write(app / "shared.json", {"layout": "main"})
        write(app / "layouts/main.json", {})
        write(app / "layouts/.state/main.json", {"theme": {"dark": "harbor", "light": "paper"}})
        write(app / "themes/harbor.json", {"background": "#101418", "foreground": "#e0e4e8", "ansi": ANSI, "selection": "#30405080"})
        write(app / "settings.json", {"font": "Iosevka", "font_size": 15, "zoom": 1.1, "telemetry": True, "layouts": {"main": {}}})
        herdr_keys = json.loads((SETUP / ("herdr-keys.macos.json" if sys.platform == "darwin" else "herdr-keys.json")).read_text())
        write(app / "keys.json", {"global": {**herdr_keys["global"], "f2": "pane.zoom", "f7": "tab.new", "f8": "app.palette", "f9": "files.open",
                                             "ctrl-alt-p": "tab.next"}, "terminal": {**herdr_keys["terminal"], "f6": "send:x"}})

    def everything(self, folder):
        return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.rglob("*")) if p.is_file()}

    def test_nothing(self):
        self.assertEqual(self.find(), {"version": 1, "in_use": False, "large": 20, "found": False, "ready": 0, "sources": [], "unreadable": []})
        self.assertFalse(self.app.exists())

    def test_programs_that_were_only_started_once(self):
        home = str(self.home)
        write(self.home / ".state/herdr-core/default/docs.json", {"herdr-app": {"value": {"spaces": [
            {"id": "x", "name": None, "folder": home, "tabs": [{"id": "a", "name": None, "root": pane("b", "t1")}]}]}}})
        write(self.home / ".config/herdr-app/layouts/main.json", {"theme": {"dark": "graphite", "light": "paper"}})
        shutil.copy(SETUP / "herdr-keys.json", self.home / ".config/herdr-app/keys.json")
        write(self.home / ".config/herdr-app/settings.json", {"telemetry": True})
        write(self.home / ".config/herdr/session.json", {"version": 3, "workspaces": [
            {"id": "w1", "identity_cwd": home, "tabs": [{"layout": {"Pane": 1}, "panes": {"1": {"cwd": home}}}]}]})
        write(self.home / ".config/herdr/config.toml", "[theme]\n# name = \"gruvbox\"\n[ui]\nname = \"gruvbox\"\n")
        write(self.home / ".config/rex/init.lua", "-- nothing yet\n")
        if sys.platform == "darwin":
            shutil.copy(SETUP / "herdr-keys.macos.json", self.home / ".config/herdr-app/keys.json")
        found = self.find()
        # a computer without lua cannot tell what the file has
        self.assertEqual([i for i in self.items if i != "rex.config"], [], found)

    def test_find_herdr(self):
        self.herdr()
        self.dactyl()
        before = self.everything(self.home)
        found = self.find()
        self.assertEqual(before, self.everything(self.home))
        self.assertEqual([(s["id"], s["name"]) for s in found["sources"]], [("herdr", "Herdr")])
        got = self.items["herdr.sessions"]
        self.assertEqual([got[k] for k in ("state", "chosen", "count", "left", "tabs", "panes", "groups")], ["ready", True, 2, 2, 3, 4, 1])
        got = self.items["herdr.theme"]
        self.assertEqual((got["names"], got["chosen"], got["replaces"]), (["harbor"], True, False))
        self.assertEqual(got["themes"], [{"name": "harbor", "half": "dark", "background": "#101418", "foreground": "#e0e4e8"}])
        got = self.items["herdr.settings"]
        self.assertEqual((got["font"], got["font_size"], got["left"], got["kept"]), ("Iosevka", 15, 3, 0))
        got = self.items["herdr.keys"]
        # f9 is a panel Dactyl does not have, ctrl-alt-p is Dactyl's own
        self.assertEqual((sorted(got["names"]), got["taken"], got["unsupported"], got["skipped"]), (["f2", "f6", "f7", "f8"], 1, 1, 2))
        got = self.items["herdr.machines"]
        self.assertEqual((got["names"], got["chosen"], got["skipped"]), (["box", "shop", "den"], False, 1))
        self.assertNotIn(SECRET, self.said)
        self.assertNotIn("example", self.said)

    def test_dry_run_changes_nothing(self):
        self.herdr()
        self.dactyl()
        before = self.everything(self.home)
        got = self.apply("herdr.sessions", "herdr.keys", "nope", "--dry-run")
        self.assertEqual([(x["state"], x.get("count")) for x in got], [("would", 2), ("would", 4), ("failed", None)])
        self.assertEqual(before, self.everything(self.home))

    def test_sessions(self):
        self.herdr()
        self.dactyl()
        theirs = self.everything(self.home / ".config"), self.everything(self.home / ".state/herdr-core")
        self.assertEqual(self.apply("herdr.sessions"), {"item": "herdr.sessions", "state": "done", "count": 2, "failed": 0})
        spaces = self.window()["spaces"]
        self.assertEqual([(s["name"], [(t["name"], len(t["terminals"])) for t in s["tabs"]]) for s in spaces], [("site", [("dev", 2), ("", 1)]), ("gone", [("", 1)])])
        w = self.home / "work"
        self.assertEqual([t["folder"] for s in spaces for t in s["tabs"]], [str(w / "site"), str(w / "api"), str(w / "api")])
        groups = json.loads((self.app / "dactyl/groups.json").read_text())
        self.assertEqual(groups["of"], {spaces[0]["id"]: "g1"})
        self.assertEqual(theirs, (self.everything(self.home / ".config"), self.everything(self.home / ".state/herdr-core")))
        self.assertFalse((self.home / "hc.log").exists())
        # what dactyl-core keeps says which ones are still there
        write(self.home / ".state/dactyl-core/default/docs.json", {"herdr-app": {"value": {"spaces": [{"id": s["id"]} for s in spaces]}}})
        self.find()
        self.assertEqual((self.items["herdr.sessions"]["state"], self.items["herdr.sessions"]["chosen"]), ("done", False))
        self.assertEqual(self.apply("herdr.sessions")["state"], "already")
        self.assertEqual(len(self.window()["spaces"]), 2)

    def test_one_session_that_fails(self):
        self.herdr()
        self.dactyl()
        (self.home / "work/refused").mkdir()
        path = self.home / ".state/herdr-core/default/terminals.json"
        terminals = json.loads(path.read_text())
        terminals["terminals"]["3"]["foreground"]["cwd"] = str(self.home / "work/refused")
        write(path, terminals)
        got = self.apply("herdr.sessions", "herdr.settings")
        self.assertEqual([(x["state"], x.get("count"), x.get("failed")) for x in got], [("partly", 1, 1), ("done", 3, None)])
        self.assertEqual([s["name"] for s in self.window()["spaces"]], ["gone"])
        write(self.home / ".state/dactyl-core/default/docs.json", {"herdr-app": {"value": {"spaces": self.window()["spaces"]}}})
        terminals["terminals"]["3"]["foreground"]["cwd"] = str(self.home / "work")
        write(path, terminals)
        self.assertEqual(self.apply("herdr.sessions")["count"], 1)
        self.assertEqual(sorted(s["name"] for s in self.window()["spaces"]), ["gone", "site"])

    def failing(self, name):
        """the second tab of the first session is in a folder of this name"""
        self.herdr()
        self.dactyl()
        (self.home / "work" / name).mkdir()
        path = self.home / ".state/herdr-core/default/terminals.json"
        terminals = json.loads(path.read_text())
        terminals["terminals"]["3"]["foreground"]["cwd"] = str(self.home / "work" / name)
        write(path, terminals)

    def shown(self):
        write(self.home / ".state/dactyl-core/default/docs.json", {"herdr-app": {"value": {"spaces": self.window()["spaces"]}}})

    def test_a_run_that_was_cut_short(self):
        self.failing("cut-short")
        self.assertEqual(self.apply("herdr.sessions")["state"], "failed")
        self.assertEqual(len(self.window()["spaces"]), 1)
        self.shown()
        (self.home / "work/cut-short").rmdir()
        self.assertEqual(self.apply("herdr.sessions")["count"], 2)
        half, site, gone = self.window()["spaces"]
        self.assertEqual([(s["name"], len(s["tabs"])) for s in (half, site, gone)], [("site", 1), ("site", 2), ("gone", 1)])
        self.assertEqual(json.loads((self.app / "dactyl/groups.json").read_text())["of"], {site["id"]: "g1"})

    def test_what_was_rearranged_stays(self):
        self.failing("refused")
        write(self.home / ".config/herdr-space-folders.json", {"list": [{"id": "g1", "name": "Clients"}, {"id": "g2", "name": "Mine"}], "of": {"old1": "g1", "old2": "g1"}})
        self.assertEqual(self.apply("herdr.sessions")["state"], "partly")
        self.shown()
        gone, = self.window()["spaces"]
        path = self.app / "dactyl/groups.json"
        moved = {**json.loads(path.read_text()), "of": {gone["id"]: "g2"}}
        write(path, moved)
        (self.home / "work/refused").rmdir()
        window = self.window()
        write(self.app / "window.json", {**window, "spaces": [{"id": "mine", "name": "", "folder": "/", "tabs": []}, gone], "did": []})
        got = self.apply("herdr.sessions")
        self.assertEqual((got["state"], got["count"]), ("done", 1))
        site = self.window()["spaces"][-1]
        self.assertEqual(json.loads(path.read_text())["of"], {gone["id"]: "g2", site["id"]: "g1"})
        self.assertEqual([a["id"] for name, a in self.window()["did"] if name == "space.move"], [site["id"]])
        self.assertEqual(json.loads(Path(got["backup"], "dactyl/groups.json").read_text()), moved)

    def test_the_window_knows_better_than_the_saved_layout(self):
        self.herdr()
        self.dactyl()
        self.assertEqual(self.apply("herdr.sessions")["count"], 2)
        self.assertEqual(self.apply("herdr.sessions"), {"item": "herdr.sessions", "state": "already"})

    def test_odd_names(self):
        self.herdr()
        self.dactyl()
        path = self.home / ".state/herdr-core/default/docs.json"
        docs = json.loads(path.read_text())
        docs["herdr-app"]["value"]["spaces"][0]["name"] = 'it\'s "odd"\nmade \x1b]2;x\x07\ud800'
        write(path, docs)
        self.assertEqual(self.apply("herdr.sessions"), {"item": "herdr.sessions", "state": "done", "count": 2, "failed": 0})
        self.assertEqual(self.window()["spaces"][0]["name"], 'it\'s "odd"made ]2;x')

    def test_no_window(self):
        self.herdr()
        self.dactyl()
        (self.app / "window.json").unlink()
        got = self.apply("herdr.sessions", "herdr.theme", "herdr.keys")
        self.assertEqual([(x["state"], x.get("why")) for x in got], [("failed", "no-window"), ("failed", "no-window"), ("done", None)])

    def test_theme(self):
        self.herdr()
        self.dactyl()
        self.assertEqual(self.apply("herdr.theme")["state"], "done")
        theme = json.loads((self.app / "themes/dactyl-my-harbor.json").read_text())
        self.assertEqual((theme["background"], theme["ansi"][1]), ("#101418", "#A02020"))
        self.assertEqual(self.window()["did"], [["app.theme", {"name": "dactyl-my-harbor"}]])
        write(self.app / "layouts/.state/dactyl.json", {"theme": {"dark": "dactyl-my-harbor"}})
        self.assertEqual(self.apply("herdr.theme")["state"], "already")
        write(self.app / "layouts/.state/dactyl.json", {"theme": {"dark": "dactyl-night"}})
        self.find()
        got = self.items["herdr.theme"]
        self.assertEqual((got["state"], got["replaces"], got["chosen"]), ("ready", True, False))
        kept = self.apply("herdr.theme")["backup"]
        self.assertEqual(json.loads(Path(kept, "layouts/.state/dactyl.json").read_text())["theme"], {"dark": "dactyl-night"})

    def test_the_backup_brings_the_theme_back(self):
        self.herdr()
        self.dactyl()
        kept = self.apply("herdr.theme")["backup"]
        write(self.app / "layouts/.state/dactyl.json", {"theme": {"dark": "dactyl-my-harbor"}})
        shutil.copytree(kept, self.app, dirs_exist_ok=True)
        self.find()
        self.assertEqual(self.items["herdr.theme"]["state"], "ready")
        self.assertEqual(json.loads((self.app / "layouts/.state/dactyl.json").read_text()), {"theme": {"dark": "dactyl", "light": "dactyl-light"}})

    def test_two_dark_themes(self):
        self.herdr()
        self.dactyl()
        write(self.home / ".config/herdr-app/layouts/.state/main.json", {"theme": {"dark": "harbor", "light": "moss"}})
        self.find()
        self.assertEqual(self.items["herdr.theme"]["names"], ["harbor"])
        self.apply("herdr.theme")
        self.assertEqual(self.window()["did"], [["app.theme", {"name": "dactyl-my-harbor"}]])
        lines = [f"palette = {i}={c}" for i, c in enumerate(ANSI)]
        for name in ("One", "Two"):
            write(self.home / f".config/ghostty/themes/{name}", "\n".join([*lines, "background = #101418", "foreground = #e0e4e8"]))
        write(self.home / ".config/ghostty/config", "theme = light:One,dark:Two\n")
        self.find()
        self.assertEqual(self.items["ghostty.theme"]["names"], ["Two"])

    def test_theme_in_a_glass_window(self):
        self.herdr()
        self.dactyl("dactyl-glass")
        self.assertEqual(self.apply("herdr.theme")["state"], "done")
        self.assertEqual(self.window()["did"], [["app.theme", {"name": "dactyl-glass-my-harbor"}]])
        self.assertTrue((self.app / "themes/dactyl-glass-my-harbor.json").exists())
        write(self.home / ".config/herdr-app/layouts/.state/main.json", {"theme": "ink"})
        self.assertEqual(self.apply("herdr.theme")["why"], "glass")

    def test_settings_and_keys(self):
        self.herdr()
        self.dactyl()
        own = json.loads((self.app / "settings.json").read_text())
        write(self.app / "settings.json", {**own, "zoom": 1.5})
        before = json.loads((self.app / "keys.json").read_text())
        settings, keys = self.apply("herdr.settings", "herdr.keys")
        self.assertEqual((settings["count"], settings["skipped"], keys["count"], keys["skipped"]), (2, 1, 4, 2))
        self.assertEqual(json.loads((self.app / "settings.json").read_text()), {**own, "zoom": 1.5, "font": "Iosevka", "font_size": 15})
        now = json.loads((self.app / "keys.json").read_text())
        changed = {(s, k): v for s, binds in now.items() for k, v in binds.items() if before[s].get(k) != v}
        self.assertEqual({k[1]: v if isinstance(v, str) else v["args"]["name"] for k, v in changed.items()},
                         {"f2": "pane.zoom", "f7": "tab.new", "f8": "dactyl-palette", "f6": "send:x"})
        self.assertEqual(json.loads(Path(keys["backup"], "keys.json").read_text()), before)
        self.assertEqual([x["state"] for x in self.apply("herdr.settings", "herdr.keys")], ["already", "already"])

    def test_an_error_nobody_foresaw_is_one_sentence(self):
        self.herdr()
        self.dactyl()
        (self.app / "keys.json").chmod(0o444)
        self.app.chmod(0o555)
        try:
            got = self.apply("herdr.keys")
        finally:
            self.app.chmod(0o755)
        self.assertEqual((got["state"], got["why"]), ("failed", "failed"))
        self.assertRegex(got["message"], r"^[\w.-]+ could not be read or saved$")
        self.assertIn("Errno", got["detail"])

    def test_a_key_changed_in_dactyl_stays(self):
        self.herdr()
        self.dactyl()
        keys = json.loads((self.app / "keys.json").read_text())
        keys["global"]["f2"], keys["global"]["f7"] = None, "tab.close"
        write(self.app / "keys.json", keys)
        self.assertEqual((self.apply("herdr.keys")["count"], self.apply("herdr.keys")["state"]), (2, "already"))
        now = json.loads((self.app / "keys.json").read_text())["global"]
        self.assertEqual((now["f2"], now["f7"]), (None, "tab.close"))

    def test_machines(self):
        self.herdr()
        self.dactyl()
        got = self.apply("herdr.machines", HC_SESSION="", DC_SESSION="")
        self.assertEqual((got["state"], got["count"], got["failed"]), ("partly", 1, 2))
        self.assertEqual([(m["name"], m["state"], m.get("why")) for m in got["machines"]], [("box", "done", None), ("shop", "failed", "needs-dactyl-core"), ("den", "failed", "failed")])
        self.assertEqual(got["machines"][2]["message"], "cannot reach den: timed out")
        ran = [json.loads(line) for line in (self.home / "core.log").read_text().splitlines()]
        self.assertFalse(any("--install" in argv for argv in ran))
        write(self.home / ".state/dactyl-core/default/machines.json", [{"name": "mine", "target": "me@box.example"}])
        self.find()
        self.assertEqual(self.items["herdr.machines"]["left"], 2)

    def test_herdr_in_the_terminal(self):
        self.dactyl()
        w = self.home / "work"
        panes = {str(n): {"cwd": str(w / "api"), "launch_argv": [SECRET]} for n in (1, 2, 3)}
        tree = {"Split": {"direction": "Horizontal", "ratio": 0.5, "first": {"Pane": 1},
                          "second": {"Split": {"direction": "Vertical", "ratio": 0.5, "first": {"Pane": 2}, "second": {"Pane": 3}}}}}
        write(self.home / ".config/herdr/session.json", {"version": 3, "workspaces": [{"id": "w1", "custom_name": "api", "identity_cwd": str(w / "api"), "tabs": [
            {"custom_name": "logs", "layout": tree, "panes": panes}, {"custom_name": None, "layout": {"Pane": 1}, "panes": panes}]}]})
        write(self.home / ".config/herdr/sessions/side/session.json", {"workspaces": [{"id": "w1", "identity_cwd": str(w / "site"), "layout": {"Pane": 1}, "panes": panes}]})
        write(self.home / ".config/herdr/config.toml", "[theme]\nname = \"gruvbox\" # warm\n\n[keys]\nprefix = \"ctrl+a\"\n")
        write(self.home / ".state/herdr/client/endpoints.json", {"version": 1, "ssh": [
            {"id": "1", "label": "Build box", "target": "ssh://me@box.example:22", "session": "default", "enabled": True},
            {"id": "2", "label": "old", "target": "old", "session": "default", "enabled": False}]})
        found = self.find()
        self.assertEqual([s["name"] for s in found["sources"]], ["Herdr in the terminal"])
        got = self.items["herdr-terminal.sessions"]
        self.assertEqual((got["count"], got["tabs"], got["panes"]), (2, 3, 5))
        self.assertEqual((self.items["herdr-terminal.theme"]["names"], self.items["herdr-terminal.theme"]["chosen"]), (["gruvbox"], True))
        self.assertEqual(self.items["herdr-terminal.machines"]["names"], ["Build box"])
        self.assertNotIn(SECRET, self.said)
        got = self.apply("herdr-terminal.sessions", "herdr-terminal.theme", "herdr-terminal.machines")
        self.assertEqual([x["state"] for x in got], ["done"] * 3)
        did = self.window()["did"]
        self.assertEqual([a["direction"] for name, a in did if name == "pane.split"], ["right", "down"])
        self.assertIn(["app.theme", {"name": "dactyl-gruvbox-dark"}], did)
        self.assertEqual(json.loads((self.app / "settings.json").read_text())["appearance"], "dark")
        self.assertIn("Build-box", (self.home / "core.log").read_text())

    def test_both_herdrs_tick_one_theme(self):
        self.herdr()
        self.dactyl()
        write(self.home / ".config/herdr/config.toml", "[theme]\nname = \"rose-pine\"\n")
        self.find()
        self.assertEqual([self.items[i]["chosen"] for i in ("herdr.theme", "herdr-terminal.theme")], [True, False])

    def test_damaged_files(self):
        self.herdr()
        self.dactyl()
        for name in (".state/herdr-core/default/docs.json", ".config/herdr-app/keys.json"):
            write(self.home / name, "{")
        write(self.home / ".state/herdr-core/default/machines.json", {"a": 1})
        found = self.find()
        self.assertEqual(found["unreadable"], ["herdr.sessions", "herdr.keys", "herdr.machines"])
        self.assertEqual(sorted(self.items), ["herdr.settings", "herdr.theme"])

    def test_files_that_cannot_be_read(self):
        self.herdr()
        self.dactyl()
        settings = self.home / ".config/herdr-app/settings.json"
        settings.unlink()
        os.mkfifo(settings)
        keys = self.home / ".config/herdr-app/keys.json"
        with open(keys, "wb") as f:
            f.truncate(33 << 20)
        docs = self.home / ".state/herdr-core/default/docs.json"
        docs.unlink()
        docs.symlink_to(self.home)
        write(self.home / ".config/ghostty/config", "font-size = inf\n")
        self.assertEqual(self.find()["unreadable"], ["herdr.sessions", "herdr.settings", "herdr.keys"])
        self.assertEqual(sorted(self.items), ["herdr.machines", "herdr.theme"])

    def test_a_ghostty_config_that_cannot_be_read(self):
        self.dactyl()
        folder = self.home / ".config/ghostty"
        folder.mkdir(parents=True)
        os.mkfifo(folder / "config")
        self.assertEqual(self.find()["unreadable"], ["ghostty.theme", "ghostty.settings"])
        write(folder / "config.ghostty", "font-family = Iosevka\nfont-size = nan\n")
        self.assertEqual(self.find()["unreadable"], [])
        self.assertEqual((self.items["ghostty.settings"]["font"], self.items["ghostty.settings"]["font_size"]), ("Iosevka", None))

    def test_dactyl_on_herdr_itself(self):
        self.herdr()
        self.assertFalse(json.loads(self.tool("find", "--json", "--home", str(self.home / ".config/herdr-app")).stdout)["found"])
        self.dactyl()
        write(self.app / "dactyl/core", "herdr\n")
        self.find()
        self.assertEqual(sorted(self.items), ["herdr.keys", "herdr.settings", "herdr.theme"])

    def clone(self, below, link):
        write(self.home / ".data/rex" / below / ".git/HEAD", "1" * 40 + "\n")
        write(self.home / ".data/rex" / below / ".git/config", f'[remote "origin"]\n\turl = {link}\n' if link else "")
        write(self.home / ".data/rex" / below / "init.lua", 'rex.action{ name = "clock", title = "Clock", run = function() end }\n')

    def test_rex(self):
        self.dactyl()
        self.clone("plugins/me/clock", "git@github.com:me/clock.git")
        write(self.home / ".config/rex/init.lua", f'-- {SECRET}\nrex.action{{ name = "hello", title = "Hello", run = function() end }}\n'
              'rex.bind("ctrl+shift+h", "hello")\nrex.host{ label = "box", endpoints = { "ssh://me@box.example" } }\nrex.host{ label = "near", endpoints = { "tcp://x:1" } }\n')
        found = self.find()
        self.assertEqual([s["name"] for s in found["sources"]], ["Rex"])
        got = self.items["rex.plugins"]
        self.assertEqual((got["state"], got["chosen"], got["names"]), ("ready", False, ["me/clock"]))
        self.assertNotIn(SECRET, self.said)
        if not any(map(shutil.which, ("luajit", "lua5.1", "lua"))):
            return self.assertEqual(self.items["rex.config"]["why"], "no-lua")
        got = self.items["rex.config"]
        self.assertEqual([got[k] for k in ("state", "why", "chosen", "keys", "actions", "names", "problems")], ["automatic", None, False, 1, 1, ["Hello"], 0])
        got = self.items["rex.machines"]
        self.assertEqual((got["names"], got["skipped"], got["chosen"]), (["box"], 1, False))
        write(self.home / ".config/dactyl/init.lua", "")
        self.find()
        self.assertEqual([self.items["rex.config"][k] for k in ("state", "why")], ["no", "own-init"])

    @unittest.skipUnless(any(map(shutil.which, ("luajit", "lua5.1", "lua"))), "no lua")
    def test_a_plugin_rex_loads_needs_nothing(self):
        self.dactyl()
        self.clone("lazy/clock", "https://github.com/me/clock")
        write(self.home / ".config/rex/init.lua", f'dofile("{self.home}/.data/rex/lazy/clock/init.lua")\n')
        self.find()
        self.assertEqual([self.items["rex.plugins"][k] for k in ("state", "automatic")], ["automatic", 1])
        self.assertEqual(self.apply("rex.plugins")["why"], "not-found")

    def rex(self):
        (self.home / "run/rex").mkdir(mode=0o700)
        server = Rex(self.home / "run/rex/server.sock", self.home / "work")
        self.addCleanup(server.sock.close)
        return server

    def test_running_rex(self):
        self.dactyl()
        server = self.rex()
        found = self.find()
        self.assertEqual([s["name"] for s in found["sources"]], ["Rex"])
        got = self.items["rex.sessions"]
        self.assertEqual([got[k] for k in ("state", "chosen", "count", "left", "tabs", "panes", "names", "way", "live")],
                         ["ready", True, 1, 1, 2, 4, ["lantern"], "live", False])
        got = self.items["rex.theme"]
        self.assertEqual((got["chosen"], got["themes"]), (True, [{"name": "Rex", "half": "light", "background": "#fafafa", "foreground": "#202020"}]))
        self.assertNotIn(str(self.home), self.said)
        self.assertEqual([x["state"] for x in self.apply("rex.sessions:copy", "rex.theme")], ["done", "done"])
        space, = self.window()["spaces"]
        self.assertEqual([(t["name"], len(t["terminals"]), t["folder"]) for t in space["tabs"]],
                         [("dev", 3, str(self.home / "work/site")), ("", 1, str(self.home / "work/api"))])
        self.assertIn(["app.theme", {"name": "dactyl-my-rex"}], self.window()["did"])
        changing = ("set_theme", "write", "input", "resize", "close", "create", "destroy", "own_block", "new_")
        self.assertEqual([m for m, _p in server.calls if any(w in m for w in changing)], [])

    def test_rex_sessions_shown_live(self):
        self.dactyl()
        server = self.rex()
        write(self.app / "dactyl/rex/dactyl-rex", BRIDGE)
        self.assertEqual(self.apply("rex.sessions"), {"item": "rex.sessions", "state": "done", "count": 1})
        self.find()
        self.assertEqual([self.items["rex.sessions"][k] for k in ("state", "left", "chosen", "live")], ["done", 0, False, True])
        self.assertEqual(self.apply("rex.sessions")["state"], "already")
        self.assertEqual(self.apply("rex.theme")["state"], "done")

    def test_rex_that_is_not_running(self):
        self.dactyl()
        write(self.home / ".state/rex/servers/aa/snapshot/snapshot.db", "")
        self.find()
        self.assertEqual([self.items["rex.sessions"][k] for k in ("state", "why", "count", "chosen")], ["no", "not-running", None, False])
        self.assertEqual([x["why"] for x in self.apply("rex.sessions", "rex.sessions:copy")], ["not-running"] * 2)

    def test_a_slow_rex_does_not_hold_up_the_rest(self):
        self.herdr()
        self.dactyl()
        server = self.rex()
        answer = server.control
        for silent, wait in (("", 1.5), ("block_creator.list", None), ("com.superlogical.terminal.format", None)):
            def control(msg, send):
                if silent in msg.get("method", ""):
                    if wait is None:
                        return
                    time.sleep(wait)
                answer(msg, send)
            server.control = control
            start = time.monotonic()
            self.assertIn("herdr", [s["id"] for s in self.find()["sources"]])
            self.assertLess(time.monotonic() - start, 12, silent)

    def test_rex_colors_of_a_terminal_of_any_width(self):
        self.dactyl()
        server = self.rex()
        for server.columns in (40, 81, 100, 300):
            self.find()
            self.assertEqual(self.items["rex.theme"]["themes"][0]["background"], "#fafafa", server.columns)

    def test_rex_colors_it_cannot_be_sure_of(self):
        self.dactyl()
        server = self.rex()
        server.shift = 1
        self.find()
        self.assertEqual(list(self.items), ["rex.sessions"])
        server.shift, server.colors = 0, bytes.fromhex("282c34ffffffffffff")
        self.find()
        self.assertEqual(list(self.items), ["rex.sessions"])

    def test_dactyl_answering_as_rex_is_not_rex(self):
        self.dactyl()
        self.rex().version = {"rex_version": "1.0.1"}
        self.assertFalse(self.find()["found"])

    def test_ghostty(self):
        self.dactyl()
        lines = [f"palette = {i}={c}" for i, c in enumerate(ANSI)]
        folder = self.home / ".config/ghostty"
        write(folder / "themes/Quiet Harbor", "\n".join([*lines, "background = #101418", "foreground = #e0e4e8"]))
        write(folder / "config", f"# mine\ntheme = Quiet Harbor\nfont-family = \"Iosevka\"\nfont-family = Other\nconfig-file = ?more\nconfig-file = ?config\ncommand = {SECRET}\n")
        write(folder / "more", "font-size = 12\nbackground = #181818\n")
        self.assertEqual([s["name"] for s in self.find()["sources"]], ["Ghostty"])
        got = self.items["ghostty.theme"]
        self.assertEqual((got["names"], got["chosen"], got["themes"][0]["background"]), (["Quiet Harbor"], True, "#181818"))
        got = self.items["ghostty.settings"]
        self.assertEqual((got["font"], got["font_size"]), ("Iosevka", 12 if sys.platform == "darwin" else 16))
        self.assertNotIn(SECRET, self.said)
        self.assertEqual([x["state"] for x in self.apply("ghostty.theme", "ghostty.settings")], ["done", "done"])
        self.assertIn(["app.theme", {"name": "dactyl-my-quiet-harbor"}], self.window()["did"])
        write(folder / "config", "theme = dark:Quiet Harbor,light:Not There\n")
        self.find()
        self.assertEqual(self.items["ghostty.theme"]["count"], 1)

    def test_it_is_fast(self):
        self.herdr()
        self.dactyl()
        took = []
        for _ in range(3):
            start = time.monotonic()
            self.find()
            took.append(time.monotonic() - start)
        self.assertLess(min(took), 1, "find took too long")

    # ---- a window in use, stopping, and taking a copy back

    def docs(self, *spaces):
        write(self.home / ".state/dactyl-core/default/docs.json", {"herdr-app": {"value": {"spaces": list(spaces)}}})

    def copied(self):
        return json.loads((self.app / "dactyl/bring-over.run.json").read_text())

    def removed(self, *args):
        done = self.tool("remove", *args)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def change(self, what):
        """the person does something in the window, which writes the layout down again"""
        window = self.window()
        what(window["spaces"])
        write(self.app / "window.json", window)
        self.docs(*[{**{k: v for k, v in s.items() if k != "tabs"}, "tabs": [{"id": t["id"], "name": t["name"], "root": {"type": "row", "children": [
            pane(x["pane"], x["terminal"]) for x in t["terminals"]] + [{"type": "block", "id": m, "content": {"mod": "dactyl-files"}} for m in t.get("mods", [])]}}
            for t in s["tabs"]]} for s in window["spaces"]])

    def many(self, n):
        self.dactyl()
        write(self.home / ".config/herdr/session.json", {"workspaces": [
            {"id": f"w{i}", "identity_cwd": str(self.home / "work/site"), "custom_name": f"kite {i}", "tabs": [{"layout": {"Pane": 1}, "panes": {}}]} for i in range(n)]})

    def state(self):
        return json.loads(self.tool("state").stdout)

    def test_a_window_in_use_has_nothing_heavy_ticked(self):
        self.dactyl()
        self.herdr()
        self.find()
        self.assertEqual([self.items[i]["chosen"] for i in ("herdr.sessions", "herdr.theme", "herdr.settings")], [True, True, True])
        self.assertEqual((self.items["herdr.sessions"]["terminals"], self.items["herdr.sessions"]["large"]), (4, False))
        self.docs({"id": "mine", "name": "mine", "tabs": [{"id": "t", "root": pane("b", "x")}]})
        self.assertTrue(self.find()["in_use"])
        self.assertEqual([self.items[i]["chosen"] for i in ("herdr.sessions", "herdr.theme", "herdr.settings", "herdr.keys")], [False, False, False, True])

    def test_many_terminals_are_not_ticked(self):
        self.many(21)
        self.find()
        self.assertEqual([self.items["herdr-terminal.sessions"][k] for k in ("terminals", "large", "chosen")], [21, True, False])

    def test_stopped_between_sessions_then_removed(self):
        self.dactyl()
        self.herdr()
        write(self.app / "window.json", {**self.window(), "stop_in": "r1"})
        out = json.loads(self.tool("apply", "herdr.sessions", "herdr.theme", "--run", "r1").stdout.splitlines()[0])
        self.assertEqual((out["state"], out["count"]), ("stopped", 1))
        spaces = self.window()["spaces"]
        self.assertEqual([(s["name"], len(s["tabs"])) for s in spaces], [("site", 2)])
        self.assertEqual((self.state()["total"], self.state()["made"], self.state()["stopped"], self.state()["running"]), (2, 1, True, False))
        self.assertNotIn("app.theme", [d[0] for d in self.window()["did"]])
        write(self.app / "window.json", {**self.window(), "stop_in": ""})
        self.tool("apply", "herdr.sessions", "--run", "r1b")
        self.assertEqual((self.state()["total"], self.state()["made"], len(self.copied()["sessions"])), (1, 1, 2))
        self.assertEqual(self.removed(), {"removed": 2, "used": 0, "changed": 0, "unknown": 0})
        self.assertEqual(self.window()["spaces"], [])
        mapping = json.loads((self.app / "dactyl/migrated-from-herdr-core.json").read_text())
        self.assertEqual((mapping["spaces"], mapping["panes"], mapping["grouped"]), ({}, {}, []))
        self.assertEqual(json.loads((self.app / "dactyl/groups.json").read_text())["of"], {})

    def test_counting_removes_nothing(self):
        self.many(3)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        record = self.copied()
        self.assertEqual(self.removed("--dry-run")["removed"], 3)
        self.assertEqual((len(self.window()["spaces"]), self.copied()), (3, record))

    def test_a_session_with_anything_done_in_it_stays(self):
        self.many(12)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        made = self.window()["spaces"]
        first = lambda spaces, i: spaces[i]["tabs"][0]["terminals"][0]["terminal"]
        pid = 1000000 + int(first(made, 1)[1:])
        write(self.home / "busy.json", [first(made, 2)])
        write(self.home / "proc" / str(pid) / "io", "x")
        (self.home / "proc" / str(pid) / "io").write_text("rchar: 101\n")
        write(self.home / "extra.json", {
            "t900": {"address": "t900", "labels": {"rex.layer": json.dumps({"window": made[3]["tabs"][0]["id"]})}},
            "t901": {"address": "t901", "labels": {"herdr.space": made[4]["id"]}},
            "t902": {"address": "t902", "parent": first(made, 5), "labels": {}}})

        def work(spaces):
            spaces[6]["name"] = "my own work"
            spaces[7]["tabs"][0]["mods"] = ["files"]
            spaces[8]["tabs"].append({"id": "web", "name": "web", "terminals": [], "mods": ["browser"]})
            spaces[9]["tabs"][0]["terminals"] = []
            spaces[9]["name"] = "kept"
            spaces[10], spaces[11] = spaces[11], spaces[10]
        self.change(work)
        self.assertEqual(self.removed(), {"removed": 1, "used": 2, "changed": 9, "unknown": 0})
        self.assertEqual([s["id"] for s in self.window()["spaces"]], [made[i]["id"] for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 10)])

    def test_grouped_and_moved_sessions_stay(self):
        self.many(3)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        made = [s["id"] for s in self.window()["spaces"]]
        write(self.app / "dactyl/groups.json", {"list": [], "of": {made[0]: "mine"}})
        self.change(lambda spaces: spaces.insert(0, spaces.pop(2)))
        self.assertEqual(self.removed(), {"removed": 1, "used": 0, "changed": 2, "unknown": 0})
        self.assertEqual([s["id"] for s in self.window()["spaces"]], [made[2], made[0]])

    def test_one_moved_session_does_not_keep_the_others(self):
        self.many(5)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        self.change(lambda spaces: spaces.insert(0, spaces.pop()))
        said = {"removed": 4, "used": 0, "changed": 1, "unknown": 0}
        self.assertEqual((self.removed("--dry-run"), self.removed()), (said, said))

    def test_what_was_closed_is_noted_when_the_window_stops_answering(self):
        self.many(3)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        write(self.app / "window.json", {**self.window(), "mute": True})
        self.assertEqual(self.removed(), {"removed": 1, "used": 0, "changed": 0, "unknown": 2})
        self.assertEqual(len(self.copied()["sessions"]), 2)

    def test_something_opened_over_a_session_meanwhile_keeps_it(self):
        self.many(3)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        last = self.window()["spaces"][2]["id"]
        write(self.app / "window.json", {**self.window(), "hang": {"t901": {"address": "t901", "labels": {"herdr.space": last}}}})
        self.assertEqual(self.removed(), {"removed": 2, "used": 0, "changed": 1, "unknown": 0})

    def test_another_process_under_the_same_number_stays(self):
        self.many(2)
        boot = self.home / "proc/sys/kernel/random/boot_id"
        boot.parent.mkdir(parents=True)
        boot.write_text("one\n")
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        pid = 1000000 + int(self.window()["spaces"][0]["tabs"][0]["terminals"][0]["terminal"][1:])
        (self.home / "proc" / str(pid) / "stat").write_text(f"{pid} (a b) c) " + " ".join(str(n) for n in range(30)) + "\n")
        self.assertEqual(self.removed(), {"removed": 1, "used": 1, "changed": 0, "unknown": 0})

    def test_what_cannot_be_told_stays(self):
        self.many(2)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1", DACTYL_PROC=str(self.home / "none"))
        self.assertEqual(self.removed(), {"removed": 0, "used": 0, "changed": 0, "unknown": 2})

    def test_only_what_the_copy_made_is_removed(self):
        self.dactyl()
        self.herdr()
        window = self.window()
        window["spaces"] = [{"id": "mine", "name": "mine", "tabs": [{"id": "m", "name": "", "terminals": [{"pane": "mp", "terminal": "x0"}]}]}]
        write(self.app / "window.json", window)
        self.change(lambda spaces: None)
        self.tool("apply", "herdr.sessions", "--run", "r2")
        self.assertNotIn("space.move", [d[0] for d in self.window()["did"]])
        self.change(lambda spaces: spaces[1]["tabs"][0]["terminals"].append({"pane": "added", "terminal": "x99"}))
        self.assertEqual(self.removed(), {"removed": 1, "used": 0, "changed": 1, "unknown": 0})
        self.assertEqual([s["id"] for s in self.window()["spaces"]][0], "mine")
        self.assertEqual(len(self.window()["spaces"]), 2)

    def test_a_later_copy_keeps_the_record_of_the_earlier_one(self):
        self.dactyl()
        self.herdr()
        settings = (self.app / "settings.json").read_text()
        self.tool("apply", "herdr.sessions", "--run", "1")
        self.tool("apply", "herdr.settings", "--run", "2")
        self.tool("apply", "herdr.keys", "--run", "3")
        self.tool("apply", "herdr.theme", "--run", "4")
        self.assertEqual(len(self.copied()["sessions"]), 2)
        self.assertEqual(self.removed()["removed"], 2)
        self.tool("restore")
        self.assertEqual(json.loads((self.app / "settings.json").read_text()), json.loads(settings))

    def test_a_retry_after_a_partly_failed_copy_keeps_both(self):
        self.dactyl()
        self.herdr()
        layout = self.home / ".state/herdr-core/default/docs.json"
        doc = json.loads(layout.read_text())
        (self.home / "work/refused").mkdir()
        doc["herdr-app"]["value"]["spaces"].append({"id": "old3", "name": "bad", "folder": str(self.home / "work/site"), "tabs": [
            {"id": "y", "root": pane("q1", "u1")}, {"id": "z", "root": pane("q2", "u2")}]})
        layout.write_text(json.dumps(doc))
        terminals = self.home / ".state/herdr-core/default/terminals.json"
        held = json.loads(terminals.read_text())
        held["terminals"]["9"] = {"address": "u2", "cwd": str(self.home / "work/refused")}
        terminals.write_text(json.dumps(held))
        self.tool("apply", "herdr.sessions", "--run", "1")
        self.tool("apply", "herdr.sessions", "--run", "2")
        self.assertEqual(len(self.copied()["sessions"]), 2)

    def test_a_copy_after_a_killed_one_keeps_its_record(self):
        self.dactyl()
        self.herdr()
        layout = self.home / ".state/herdr-core/default/docs.json"
        doc = json.loads(layout.read_text())
        (self.home / "work/cut-short").mkdir()
        doc["herdr-app"]["value"]["spaces"].append({"id": "old3", "name": "cut", "folder": str(self.home / "work/site"), "tabs": [
            {"id": "y", "root": pane("q1", "u1")}, {"id": "z", "root": pane("q2", "u2")}]})
        layout.write_text(json.dumps(doc))
        write(self.home / ".state/herdr-core/default/terminals.json", {"terminals": {"9": {"address": "u2", "cwd": str(self.home / "work/cut-short")}}})
        self.tool("apply", "herdr.sessions", "--run", "1")
        made = [m["space"] for m in self.copied()["sessions"]]
        self.assertEqual((len(made), self.state()["running"]), (2, False))
        self.tool("apply", "herdr.keys", "--run", "2")
        self.assertEqual([m["space"] for m in self.copied()["sessions"]], made)

    def test_an_unreadable_record_is_kept_aside(self):
        self.dactyl()
        self.herdr()
        path = self.app / "dactyl/bring-over.run.json"
        path.write_text('{"run": "1", "sess')
        self.tool("apply", "herdr.keys", "--run", "2")
        self.assertEqual(Path(str(path) + ".unreadable").read_text(), '{"run": "1", "sess')
        self.assertEqual(list(self.copied()["files"]), ["keys.json"])

    def test_state_says_whether_a_copy_runs(self):
        import fcntl
        self.dactyl()
        self.assertFalse(self.state()["running"])
        (self.app / "dactyl").mkdir(exist_ok=True)
        with open(self.app / "dactyl/bring-over.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertTrue(self.state()["running"])
        self.assertFalse(self.state()["running"])

    def test_a_copy_that_outlives_its_caller_is_still_running(self):
        self.many(3)
        write(self.app / "window.json", {**self.window(), "slow": 1})
        caller = subprocess.Popen([sys.executable, str(TOOL), "apply", "herdr-terminal.sessions", "--run", "1"], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if self.window()["did"]:
                break
            time.sleep(0.05)
        caller.kill()
        caller.wait()
        self.assertTrue(self.state()["running"])
        for _ in range(300):
            if not self.state()["running"]:
                break
            time.sleep(0.1)
        self.assertEqual(self.state()["made"], 3)

    def test_only_a_small_copy_into_a_new_window_is_brief(self):
        self.many(21)
        self.tool("apply", "herdr-terminal.sessions", "--run", "1")
        self.assertFalse(self.state()["brief"])
        self.removed()
        write(self.home / ".config/herdr/session.json", {"workspaces": [{"id": "z", "identity_cwd": str(self.home / "work/api"), "custom_name": "z", "tabs": [{"layout": {"Pane": 1}, "panes": {}}]}]})
        self.tool("apply", "herdr-terminal.sessions", "--run", "2")
        self.assertTrue(self.state()["brief"])

    def test_theme_and_settings_are_put_back(self):
        self.dactyl()
        self.herdr()
        before = json.loads((self.app / "settings.json").read_text())
        keys = json.loads((self.app / "keys.json").read_text())
        done = self.tool("apply", "herdr.theme", "herdr.settings", "herdr.keys", "--run", "r3")
        self.assertEqual(done.returncode, 0, done.stdout)
        now = json.loads((self.app / "settings.json").read_text())
        self.assertEqual(now["font"], "Iosevka")
        write(self.app / "settings.json", {**now, "font_size": 22, "sounds": False})
        did = len(self.window()["did"])
        back = json.loads(self.tool("restore").stdout)
        self.assertEqual(back["kept"], ["font size"])
        self.assertEqual(json.loads((self.app / "settings.json").read_text()), {**before, "font_size": 22, "sounds": False})
        self.assertEqual(json.loads((self.app / "keys.json").read_text()), keys)
        self.assertEqual(self.copied()["files"], {})
        self.assertTrue((Path(back["backup"]) / "settings.json").is_file())
        self.assertIn(["app.theme", {"name": "dactyl"}], self.window()["did"][did:])

    def test_a_second_restore_takes_nothing_picked_since(self):
        self.dactyl()
        self.herdr()
        self.tool("apply", "herdr.settings", "--run", "1")
        path = self.app / "settings.json"
        copied = json.loads(path.read_text())
        write(path, {**copied, "font_size": 22})
        self.tool("restore")
        mine = {**json.loads(path.read_text()), "font": copied["font"]}
        write(path, mine)
        self.tool("restore")
        self.assertEqual(json.loads(path.read_text()), mine)

    def test_a_file_that_cannot_be_read_is_not_written_over(self):
        self.dactyl()
        self.herdr()
        self.tool("apply", "herdr.settings", "herdr.keys", "--run", "1")
        broken = {}
        for name in ("settings.json", "keys.json"):
            path = self.app / name
            broken[name] = path.read_text().rstrip()[:-1] + ",}"
            path.write_text(broken[name])
        back = json.loads(self.tool("restore").stdout)
        self.assertEqual((back["restored"], back["kept"], back["unread"]), (0, [], ["settings", "shortcuts"]))
        self.assertEqual({name: (self.app / name).read_text() for name in broken}, broken)
        self.assertEqual(sorted(self.copied()["files"]), ["keys.json", "settings.json"])

    def test_a_theme_picked_since_stays(self):
        self.dactyl()
        self.herdr()
        self.tool("apply", "herdr.theme", "--run", "1")
        state = self.app / "layouts/.state/dactyl.json"
        copied = json.loads(state.read_text())["theme"]
        write(state, {"theme": {**copied, "dark": "dactyl-black"}})
        did = len(self.window()["did"])
        back = json.loads(self.tool("restore").stdout)
        self.assertEqual(json.loads(state.read_text())["theme"]["dark"], "dactyl-black")
        self.assertNotIn(["app.theme", {"name": "dactyl"}], self.window()["did"][did:])
        self.assertIn("theme", back["kept"])

    def test_restore_without_a_settings_file_before(self):
        self.dactyl()
        self.herdr()
        (self.app / "settings.json").unlink()
        self.tool("apply", "herdr.settings", "--run", "1")
        now = json.loads((self.app / "settings.json").read_text())
        write(self.app / "settings.json", {**now, "sounds": False})
        back = json.loads(self.tool("restore").stdout)
        self.assertEqual((back["restored"], json.loads((self.app / "settings.json").read_text())), (1, {"sounds": False}))
        self.assertEqual(self.copied()["files"], {})


if __name__ == "__main__":
    unittest.main()
