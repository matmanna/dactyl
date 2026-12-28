"""what each plugin has to do to count as working, taken from its own readme

every case says how the plugin is set up, the actions and keys it should add, what its main action does
from the command line (runs) and what it does for a person at the window (window)
"""
import json, os, re, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

from drive import CONFIG, HOME, REPO, WORK, clean, need

QUINCE = WORK + "/orchard.quince"


def spelled(key):
    """one spelling for a key: rex writes ctrl+space>f and cmd, the window ctrl-space f and super"""
    out = []
    for press in str(key).lower().replace(">", " ").split():
        parts = press.replace("-", "+").split("+")
        parts = [{"cmd": "super", "meta": "super", "control": "ctrl", "return": "enter"}.get(p, p) for p in parts]
        out.append("+".join(sorted(parts[:-1]) + parts[-1:]))
    return " ".join(out)


def loads(b):
    def body():
        got = json.loads(b.run("rex", "config", "check", "--json").stdout)
        need(got.get("exists"), "the config file was not read")
        said = [(i.get("level"), "%s: %s" % (i.get("at", "?"), i.get("text", i))) for i in got.get("issues", [])]
        wrong = [text for level, text in said if level not in ("warning", "warn", "info")]
        need(not wrong, "; ".join(wrong)[:500])
        warned = [text for _, text in said]
        return "%d actions, %d keys%s" % (got.get("actions", 0), got.get("bindings", 0), ", warned: " + "; ".join(warned)[:200] if warned else "")
    return body


def commands(b, names):
    def body():
        have = {a.get("name") for a in b.json("actions").get("actions", [])}
        missing = [n for n in names if n not in have]
        need(not missing, "not listed by `rex actions`: " + ", ".join(missing))
        return ", ".join(names)
    return body


def keys(b, wanted):
    """the window has to hold the key: being listed in the file is not enough"""
    def missing():
        listed = b.json("keymap")
        listed = listed.get("bindings", listed) if isinstance(listed, dict) else listed
        have = {}
        for row in listed:
            # a row read from the config file says what was asked for, not what the window took
            if str(row.get("source", "")).split(":")[0].endswith(".lua"):
                continue
            pressed = row.get("keys") or row.get("key") or []
            for k in [pressed] if isinstance(pressed, str) else [" ".join(pressed), *pressed]:
                have.setdefault(spelled(k), []).append(json.dumps(row))
        # a build may name the plugin's action itself, or its own command that runs a key of the config file
        return [k for k, action in wanted.items() if not any(re.search(action + "|rex_key|dactyl-scripts", row) for row in have.get(spelled(k), []))]

    def body():
        b.until(lambda: not missing(), 6, lambda: "the window has no binding for " + ", ".join("%s (%s)" % (k, wanted[k]) for k in missing()))
        return ", ".join(wanted)
    return body


def in_folder(b, cwd, before=()):
    """a terminal in that folder, in a session that was not there before"""
    return next((x for x in b.blocks() if x.get("cwd") == cwd and x.get("session_id") not in before), None)


def session_ids(b):
    return {s["session_id"] for s in b.sessions()}


def shown(b, session_id):
    """whether the window is showing it"""
    return b.status().get("space") == session_id.removeprefix("session:")


def went_to(b, cwd, before=()):
    """a session for the folder was opened, and the window switched to it"""
    found = b.until(lambda: in_folder(b, cwd, before), 10, "choosing it opened no session in " + cwd.removeprefix(WORK + "/"))
    b.until(lambda: shown(b, found["session_id"]), 5, "choosing it opened a session, but the window did not switch to it")


def new_block(b, before, text, seconds=12):
    """a terminal that was not there before and shows the text"""
    seen = {}

    def look():
        for x in b.blocks():
            if x["block_id"] not in before:
                seen[x["block_id"]] = b.capture(x["block_id"])
                if text in seen[x["block_id"]]:
                    return x["block_id"]
    return b.until(look, seconds, lambda: "no new terminal shows %r: %s" % (text, "; ".join(clean(v)[-300:] or "(empty)" for v in seen.values()) or "none opened"))


def ids(b):
    return {x["block_id"] for x in b.blocks()}


def act(b, name, *args):
    return b.rex("do", name, "-b", b.home, *args, timeout=45)


def answer(b, *lines):
    """answers the prompts an action asks in the window: types each line and presses enter"""
    for text in lines:
        b.shot("prompt")
        b.type(text)
        time.sleep(1.2)
        b.key("Return")
        time.sleep(1.5)


def serve(b):
    """for programs that talk to rex's server themselves: the setting that answers rex's apps, and its server"""
    b.ok("dactyl", "rex-apps", "on")
    b.rex("server", "start")


def standard(b, action_names, key_names, runs, window):
    b.check("loads", loads(b))
    b.check("commands", commands(b, action_names))
    if key_names:
        b.check("keys", keys(b, key_names))
    b.check("runs", runs)
    b.check("window", window)
    b.shot("window")


def start(b, setup=None):
    """a plugin's own install command runs with the window open, as it would for a person"""
    b.ok("dcore", "server", "status")
    b.open_window()
    if setup:
        b.check("setup", setup)
    b.run("rex", "config", "reload")


def worktrunk(b):
    b.install(to="rex-worktrunk")
    b.config('require("rex-worktrunk").setup{ base = "@" }\nrex.bind("ctrl+space>g", "worktree")\nrex.bind("ctrl+space>d", "worktree_remove")\n')
    start(b)

    def runs():
        act(b, "worktree_go", "path=" + QUINCE)
        found = b.until(lambda: in_folder(b, QUINCE), 5, "no terminal opened in the worktree")
        b.until(lambda: shown(b, found["session_id"]), 5, "the window did not switch to the worktree's session")
        act(b, "worktree_close", "path=" + QUINCE)
        b.until(lambda: not in_folder(b, QUINCE), 5, "the worktree's session did not close")
        return "opened and closed a session for the worktree"

    def window():
        b.palette("Worktree: switch / create")
        answer(b, "quince")
        went_to(b, QUINCE)
        return "picked a worktree, the window went to its session"
    standard(b, ["worktree", "worktree_remove", "worktree_go", "worktree_close"], {"ctrl+space>g": "worktree", "ctrl+space>d": "worktree_remove"}, runs, window)


def sessionizer(b):
    b.install(to="rex-sessionizer")
    b.config('require("rex-sessionizer").setup{ work_dir = "~/work" }\nrex.bind("ctrl+space>f", "sessionizer")\n')
    start(b)

    def runs():
        act(b, "sessionizer_go", "path=banana")
        found = b.until(lambda: in_folder(b, WORK + "/banana"), 5, "no session opened in the project")
        b.until(lambda: shown(b, found["session_id"]), 5, "the window did not switch to the project's session")
        return "opened a session for the project"

    def window():
        b.palette("Switch Project")
        answer(b, "cherry")
        went_to(b, WORK + "/cherry")
        return "picked a project, the window went to its session"
    standard(b, ["sessionizer", "sessionizer_go"], {"ctrl+space>f": "sessionizer"}, runs, window)


def projects(b):
    b.install("projects.lua", to="projects.lua")
    b.config('require("projects").setup{ roots = { "~/work" } }\n')
    start(b)

    def runs():
        # its actions only ask, so from the command line the most to see is that nothing raises
        act(b, "remove_project")
        return "remove_project with an empty list ends quietly"

    def window():
        before = session_ids(b)
        b.palette("New Session in Project")
        answer(b, "orchard", "Current")
        went_to(b, REPO, before)
        return "picked a project and a checkout, the window went to its session"
    standard(b, ["new_project_session", "remove_project"], {"alt+cmd+n": "new_project_session"}, runs, window)


def navigator(b):
    pack = HOME + "/.local/share/nvim/site/pack/core/opt/rex-navigator.nvim"
    os.makedirs(os.path.dirname(pack))
    os.symlink("/tmp/plugin", pack)
    b.write(HOME + "/.config/nvim/init.lua", "vim.cmd.packadd('rex-navigator.nvim')\nrequire('rex-navigator').setup()\n")
    b.config("dofile(os.getenv('HOME') .. '/.local/share/nvim/site/pack/core/opt/rex-navigator.nvim/rex/navigator.lua').setup()\n")
    start(b)
    names = ["left", "down", "up", "right"]
    b.run("rex", "split", "-b", b.home, "--split=right")
    time.sleep(2)

    def ends():
        listed = [x["block_id"] for x in b.blocks()]
        need(len(listed) == 2, "a split did not open")
        return b.home, next(x for x in listed if x != b.home)

    def runs():
        left, right = ends()
        b.rex("focus", right)
        time.sleep(1)
        b.rex("do", "rex_navigate_left", "-b", right)
        b.until(lambda: b.focused() == left, 5, "the focus did not move left")
        return "moved the focus to the split on the left"

    def window():
        left, right = ends()
        b.rex("focus", left)
        time.sleep(1)
        b.key("ctrl+l")
        b.until(lambda: b.focused() == right, 5, "ctrl+l did not move the focus to the split on the right")
        b.rex("focus", left)
        time.sleep(1)
        b.enter("nvim -O ~/work/banana/notes.txt ~/work/cherry/notes.txt")
        time.sleep(2)
        need("cherry" in b.capture(left), "neovim did not start")
        b.key("ctrl+l")
        time.sleep(1.5)
        need(b.focused() == left, "ctrl+l left neovim before its last window")
        b.key("ctrl+l")
        b.until(lambda: b.focused() == right, 5, "ctrl+l did not leave neovim from its last window")
        return "moved between splits and through neovim's windows"
    standard(b, ["rex_navigate_" + n for n in names], {"ctrl+" + k: "rex_navigate_" + n for k, n in zip("hjkl", names)}, runs, window)


def annotate(b):
    b.install("annotate.lua", to="annotate.lua")
    b.config('require("annotate").setup()\n')
    start(b)
    notes = HOME + "/.local/state/rex-annotate.json"

    def runs():
        act(b, "annotate_add", "quote=plant a walnut", "note=in march")
        with open(notes) as f:
            need("plant a walnut" in f.read(), "the note was not kept")
        act(b, "annotate_paste")
        b.until(lambda: "plant a walnut" in b.capture(b.home), 5, lambda: "the notes were not pasted into the terminal, it shows: " + b.capture(b.home)[-200:])
        time.sleep(1)
        need("not found" not in b.capture(b.home), "the pasted notes were also submitted: the shell ran them")
        b.key("ctrl+c")
        return "kept a note and pasted it into the terminal"

    def window():
        # the first row of the window's terminal, where the pane starts
        b.key("ctrl+c")
        b.enter("clear; echo prune the plum in january")
        b.palette("Annotate: Toggle Annotate Mode")
        panel = new_block(b, {b.home}, "ANNOTATE MODE")
        b.drag(71, 159, 200)
        time.sleep(3)
        answer(b, "not sure")
        b.until(lambda: "not sure" in b.capture(panel), 5, "the note on the selected text is not in the annotate pane")
        return "selecting text asked for a note, and the annotate pane lists it"
    standard(b, ["annotate_" + n for n in ("add", "paste", "copy", "review", "mode")],
             {"cmd+shift+m": "annotate_mode", "cmd+shift+a": "annotate_add", "cmd+shift+enter": "annotate_paste"}, runs, window)


def rexamine(b):
    def setup():
        b.ok("rexamine", "setup", timeout=60)
        need(os.path.exists(CONFIG + "/init.lua"), "`rexamine setup` wrote no init.lua")
        return "`rexamine setup` added the module"
    start(b, setup)

    def runs():
        before = ids(b)
        act(b, "rexamine")
        opened = new_block(b, before, "walnut")
        act(b, "rexamine")
        b.until(lambda: opened not in ids(b), 5, "running it again did not close the pane")
        return "showed the change beside the terminal, and closed again"

    def window():
        before = ids(b)
        b.key("ctrl+alt+super+d")
        new_block(b, before, "walnut")
        time.sleep(1)
        b.key(*["j"] * 9)
        b.key("c")
        time.sleep(0.7)
        b.type("why a walnut")
        b.shot("prompt")
        b.key("Return")
        b.until(lambda: "why a walnut" in b.capture(b.home), 8, "the comment did not reach the terminal it was opened from")
        time.sleep(1)
        need("not found" not in b.capture(b.home), "the pasted comment was also submitted: the shell ran it")
        return "its key opened the diff, and a comment was pasted into the terminal"
    standard(b, ["rexamine"], {"ctrl+alt+cmd+d": "rexamine"}, runs, window)


def plannotator(b):
    def setup():
        b.ok("plannotator-tui", "rex", "install")
        b.config('require("plannotator.annotate").setup{}\n')
        return "`plannotator-tui rex install` wrote its module"
    start(b, setup)

    def runs():
        before = ids(b)
        act(b, "annotate_open")
        new_block(b, before, "README")
        return "opened the folder's documents"

    def window():
        before = ids(b)
        b.key("ctrl+super+o")
        new_block(b, before, "README")
        return "its key opened the folder's documents"
    standard(b, ["annotate_last", "annotate_open", "annotate_review", "annotate_terminal"],
             {"shift+cmd+o": "annotate_last", "ctrl+cmd+o": "annotate_open", "ctrl+cmd+p": "annotate_review_pick"}, runs, window)


def leaf(b):
    def setup():
        b.ok("leaf", "rex", "install", timeout=60)
        return "`leaf rex install` added its block"
    start(b, setup)

    def runs():
        act(b, "leaf_diff")
        b.until(lambda: any("walnut" in b.capture(x) for x in ids(b)), 15, "no terminal shows the diff: " + b.capture(b.home)[-300:])
        return "showed the change"

    def window():
        b.key("q")
        time.sleep(1)
        b.palette("Leaf: Open Document")
        answer(b, "README")
        b.until(lambda: any("made-up list" in b.capture(x) for x in ids(b)), 12, "choosing a document did not open it")
        return "picked a document, it opened"
    standard(b, ["leaf_open", "leaf_diff", "leaf_git"], {}, runs, window)


def file_viewer(b):
    def setup():
        b.ok("file-viewer", "setup", "rex")
        return "`file-viewer setup rex` added its module"
    start(b, setup)

    def runs():
        before = ids(b)
        act(b, "file_viewer_split")
        new_block(b, before, "trees.txt")
        return "listed the folder in a split"

    def window():
        before = ids(b)
        b.palette("File Viewer: Open at Directory")
        time.sleep(2)
        b.shot("prompt")
        b.enter(WORK + "/banana")
        new_block(b, before, "notes.txt")
        return "asked for a folder in a floating pane and opened it"
    standard(b, ["file_viewer_split", "file_viewer_tab", "file_viewer_at", "file_viewer_at_tab"],
             {"alt+f": "file_viewer_split", "alt+shift+f": "file_viewer_tab", "alt+d": "file_viewer_at"}, runs, window)


def neorex(b):
    b.config('pcall(dofile, os.getenv("HOME") .. "/.local/state/neorex/rex.lua")\n')
    b.write(HOME + "/.config/nvim/init.lua", 'vim.g.neorex_config = { ui = { select = "rex", input = "rex" } }\n')
    b.ok("dcore", "server", "status")
    serve(b)
    start(b)
    b.enter("neorex README.md")
    time.sleep(4)

    def runs():
        b.until(lambda: "made-up list" in b.capture(b.home), 8, lambda: "neorex did not show the file: " + b.capture(b.home)[-400:])
        return "showed a file in the terminal"

    def window():
        before = ids(b)
        b.type(":vsplit trees.txt")
        b.key("Return")
        new_block(b, before, "walnut")
        return ":vsplit opened a second terminal beside the first"
    standard(b, ["neorex_prompt"], {}, runs, window)


def namedrop(b):
    def setup():
        b.ok("sh", "/tmp/programs/namedrop/namedrop-1.14.3-x86_64-unknown-linux-gnu/scripts/install.sh", "--yes", "--host", "rex", timeout=90)
        return "its installer finished"
    b.ok("dcore", "server", "status")
    serve(b)
    # its installer asks to be run in a pane, so there has to be one
    b.run("rex", "new", "garden", "--cwd", REPO)
    start(b, setup)

    def runs():
        act(b, "namedrop_activate")
        out = b.ok("namedrop", "name", "@build", "--type", "terminal", "--pane", b.home, env={"REX_BLOCK": b.home})
        return "named a terminal: " + clean(out)[:120]

    def window():
        before = ids(b)
        b.palette("Namedrop Doctor")
        new_block(b, before, "Doctor")
        return "its report opened"
    standard(b, ["namedrop_activate", "namedrop_name", "namedrop_doctor", "namedrop_about"], {"alt+shift+cmd+i": "namedrop_name", "alt+shift+cmd+h": "namedrop_doctor"}, runs, window)


def rexboard(b):
    start(b)
    b.enter("printf '\\033]7501;state=blocked:kind=permission:app=codex:msg=cGljayBhIHRyZWU=\\007'; cat")

    def runs():
        rows = json.loads(b.ok("rexboard", "ls", "--direct", "--json", timeout=40))
        need(rows, "the board lists no agent")
        row = rows[0]
        need(row.get("state") == "blocked" and row.get("msg") == "pick a tree", "the agent's row is wrong: " + json.dumps(row)[:300])
        return "listed the waiting agent and what it asks"

    def window():
        b.rex("split", "-b", b.home, "--split=right", "--focus", "--", "rexboard")
        board = new_block(b, {b.home}, "pick a tree", 20)
        b.rex("focus", board)
        time.sleep(1)
        b.key("Return")
        b.until(lambda: b.focused() == b.home, 8, "enter did not jump to the agent's terminal")
        return "the board listed the agent and jumped to it"
    standard(b, [], {}, runs, window)


def rex_pack(b):
    b.install("extensions", "pack", to="pack")
    b.config('require("pack")\n')
    start(b)
    rows = {"parent": "made-up", "rows": [{"id": "job-1", "label": "prune the plum", "status": "working", "model": "demo", "age": "2m", "activity": "Reading trees.txt", "detail": ["Reading trees.txt"], "placement": "detached", "epoch": 1}]}

    def opened():
        before = ids(b)
        b.rex("block", "new", "dev.rexpack.board", "-b", b.home)
        return b.until(lambda: next((x for x in ids(b) if x not in before), None), 10, "the board did not open")

    def runs():
        board = opened()
        b.until(lambda: "rex-pack" in b.capture(board) or "workers" in b.capture(board).lower(), 8, lambda: "the board drew nothing it should: " + b.capture(board)[-300:])
        b.rex("block", "call", "-b", board, "exchange", json.dumps({"data": json.dumps(rows)}))
        b.until(lambda: "prune the plum" in b.capture(board), 8, lambda: "the worker is not listed: " + b.capture(board)[-300:])
        return "drew the board and listed a worker"

    def window():
        board = next((x for x in ids(b) if x != b.home), None)
        need(board, "no board is open")
        b.rex("focus", board)
        time.sleep(1)
        b.key("Return")
        b.until(lambda: "Recent activity" in b.capture(board), 5, "enter did not open the worker")
        return "enter opened the worker"
    standard(b, [], {}, runs, window)


class Memory(BaseHTTPRequestHandler):
    """stands in for agentmemory's own server, with made-up memories"""
    kept = [{"id": "m1", "title": "Trees are pruned in winter", "content": "Prune the plum in January.", "type": "fact", "updatedAt": "2026-12-01"}]

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if "/health" in self.path:
            self.reply({"status": "healthy", "version": "0.0.0"})
        else:
            self.reply({"memories": self.kept, "latestCount": len(self.kept)})

    def do_POST(self):
        sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        if self.path.endswith("/remember"):
            self.kept.append({"id": "m%d" % (len(self.kept) + 1), "content": sent.get("content") or sent.get("text")})
        self.reply({"results": [], "success": True})

    def log_message(self, *args):
        pass


def agentmemory(b):
    server = HTTPServer(("127.0.0.1", 3111), Memory)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    b.install("integrations", "rex", "agentmemory", to="agentmemory")
    b.config('require("agentmemory").setup()\n')
    start(b)

    def runs():
        act(b, "agentmemory_save", "text=walnuts go last")
        need(any("walnuts go last" in str(m) for m in Memory.kept), "the memory was not sent")
        return "sent a memory to its server"

    def window():
        b.palette("agentmemory: Search Memories")
        answer(b, "Trees are pruned", "Paste")
        b.until(lambda: "Prune the plum" in b.capture(b.home), 8, "the chosen memory was not pasted into the terminal")
        return "picked a memory, it was pasted"
    standard(b, ["agentmemory_" + n for n in ("search", "save", "continue", "viewer", "status")], {}, runs, window)


def rex_sandbox(b):
    """its two cloud programs are stand-ins, and a sandbox is a folder on this machine with an ssh server

    it is tried with what a sandbox can hold: rex's server, as a real one does, dactyl-core, or neither
    """
    for name in ("boat", "onecli", "ssh"):
        os.symlink("/tmp/acceptance/standins/" + name, "/tmp/w/stub/" + name)

    def setup():
        b.ok("sh", "/tmp/plugin/install.sh", timeout=60)
        said = b.ok("rex-sandbox", "doctor")
        need("missing" not in said, "its doctor found: " + said[-300:])
        return "installed with its own installer"
    start(b, setup)

    def on(name):
        """the blocks that run on a sandbox"""
        ids = [h["id"] for h in b.json("hosts")["hosts"] if h["label"] == name]
        return [x for x in b.blocks() if x.get("host") in ids]

    def one(kind):
        b.write("/tmp/w/boat/holds", kind)
        b.rex("do", "sandbox_new", "name=docs-tidy", timeout=60)
        found = b.until(lambda: on("docs-tidy"), 25, "the session has no terminal on the sandbox (%s)" % kind)[0]
        way = b.json("hosts")["hosts"][0]["way"]
        need(way == {"core": "dactyl-core"}.get(kind, kind), "the sandbox is reached through " + way)
        b.until(lambda: on("docs-tidy")[0]["availability"]["state"] == "available", 10, "the terminal is not available (%s)" % kind)
        b.rex("send", "-b", found["block_id"], "echo on-$(hostname)\n")
        b.until(lambda: "on-docs-tidy" in b.capture(found["block_id"]), 8, "the terminal does not answer from the sandbox (%s)" % kind)
        need(("Plain ssh connection" in b.capture(found["block_id"])) == (kind == "ssh"), "the tab says the wrong thing about itself (%s)" % kind)
        b.rex("window", "new", "-s", found["session_id"])
        b.until(lambda: len(on("docs-tidy")) == 2, 15, "a new tab of the session did not move to the sandbox (%s)" % kind)
        if kind == "rex":
            need(len(b.json("-S", "docs-tidy", "block", "ls", "-A")["blocks"]) == 2, "its rex server does not have both terminals")
            b.rex("-S", "docs-tidy", "send", "-s", "docs-tidy", "echo sent-$(hostname)\n")
            b.until(lambda: any("sent-docs-tidy" in b.capture(x["block_id"]) for x in on("docs-tidy")), 8, "`rex -S docs-tidy send` did not reach its tab")
        b.ok("rex-sandbox", "delete", "docs-tidy", "--yes", timeout=60)
        need(not on("docs-tidy") and not b.json("hosts")["hosts"], "deleting it left its session or its host (%s)" % kind)

    def runs():
        for kind in ("core", "ssh", "rex"):
            one(kind)
        return "with dactyl-core, plain ssh and a rex server in the sandbox: made it, a new tab moved to it, deleted it"

    def window():
        b.palette("Sandbox: New Session")
        answer(b, "api-fix")
        b.until(lambda: any("Starting" in x["label"] for x in b.blocks()) or on("api-fix"), 10, "no tab shows the steps")
        found = b.until(lambda: on("api-fix"), 25, "the session has no terminal on the sandbox")[0]
        b.until(lambda: shown(b, found["session_id"]), 5, "the window did not switch to the session")
        b.until(lambda: len(b.blocks()) == 2, 10, "the tab with the steps did not close")
        b.palette("Sandbox: Sessions")
        answer(b, "api-fix", "Sleep")
        asleep = b.until(lambda: next((x for x in b.blocks() if x["label"] == "Asleep api-fix"), None), 25, "no tab says that it sleeps")
        need(asleep["session_id"] == found["session_id"], "the tab is in another session")
        b.until(lambda: b.focused() == asleep["block_id"] and "Enter" in b.capture(asleep["block_id"]), 10, "the tab that says it sleeps is not ready for a key")
        b.key("Return")
        b.until(lambda: [x["block_id"] for x in b.blocks() if x["session_id"] == found["session_id"]] == [found["block_id"]], 30, "its terminal did not come back")
        return "made one from the palette, put it to sleep and woke it"
    standard(b, ["sandbox_new", "sandbox_sessions"], {}, runs, window)


CASES = {
    "rex-worktrunk": worktrunk, "rex-sessionizer": sessionizer, "rex-projects": projects, "rex-navigator": navigator, "rex-annotate": annotate,
    "rexamine": rexamine, "plannotator-tui": plannotator, "leaf": leaf, "file-viewer": file_viewer, "neorex": neorex, "namedrop": namedrop,
    "rexboard": rexboard, "rex-pack": rex_pack, "agentmemory": agentmemory, "rex-sandbox": rex_sandbox,
}


def run(b):
    CASES[b.plugin["name"]](b)
