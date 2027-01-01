#!/usr/bin/env python3
"""real claude, codex, opencode, crush, pi and omp come back in the same session after dactyl-core loses them,
and what pi and omp say about their state reaches core

  python3 -B real-test.py [claude codex opencode crush pi omp]     DCORE=path for a dactyl-core not on PATH

not run by ci. needs linux with unprivileged user namespaces. everything runs in namespaces with
loopback only, an empty /home and a fake model server, so no real config, token or core is in reach.
"""
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AGENTS = ("claude", "codex", "opencode", "crush", "pi", "omp")
REPO = Path(__file__).resolve().parents[2]
HOME = "/home/t"
PROJECT = HOME + "/proj"
BIN = "/mnt/bin"


# -- outside: find the programs, then start this file again inside the namespaces

def outer(wanted):
    if sys.platform != "linux" or not all(map(shutil.which, ("unshare", "setpriv", "ip", "mount", "git"))):
        sys.exit("skip: needs linux with unshare, setpriv, ip, mount and git")
    core = os.environ.get("DCORE") or shutil.which("dactyl-core")
    if not core:
        sys.exit("skip: no dactyl-core (DCORE=path)")
    found = {}
    for name in wanted:
        if shutil.which(name):
            found[name] = os.path.realpath(shutil.which(name))
        else:
            print("skip %s: not installed" % name)
    if not found:
        return
    runtimes = {}
    for path in found.values():
        with open(path, "rb") as f:
            line = f.readline().split()
        # the one on this PATH: the system's can be too old
        if line[:1] == [b"#!/usr/bin/env"] and len(line) == 2 and shutil.which(line[1].decode()):
            name = line[1].decode()
            runtimes[name] = os.path.realpath(shutil.which(name))
    plan = {"repo": str(REPO), "core": os.path.realpath(core), "agents": found, "runtimes": runtimes}
    space = ["unshare", "--user", "--map-current-user", "--keep-caps", "--net", "--mount", "--pid", "--fork",
             "--kill-child", "--mount-proc"]
    os.execvpe("unshare", [*space, sys.executable, "-I", __file__, "--mount", json.dumps(plan)],
               {"PATH": "/usr/bin:/bin:/usr/sbin", "LANG": "C.UTF-8"})


def sh(*argv):
    subprocess.run(argv, check=True)


def bind(source, target):
    target = Path(target)
    if os.path.isdir(source):
        target.mkdir(parents=True, exist_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    sh("mount", "--rbind", source, str(target))


def mount(plan):
    sh("mount", "-t", "tmpfs", "tmpfs", "/mnt")
    for part in ("agents", "clients/linux/setup", "compat"):
        bind("%s/%s" % (plan["repo"], part), "/mnt/repo/" + part)
    bind(plan["core"], BIN + "/dactyl-core")
    for name, path in plan["runtimes"].items():
        bind(path, "%s/%s" % (BIN, name))
    for name, path in plan["agents"].items():
        head, modules, tail = path.partition("/node_modules/")
        if modules:
            bind(head + "/node_modules", "/mnt/%s/node_modules" % name)
            os.symlink("/mnt/%s/node_modules/%s" % (name, tail), "%s/%s" % (BIN, name))
        elif path.startswith(("/home/", "/root/", "/tmp/", "/mnt/")):
            bind(path, "%s/%s" % (BIN, name))
        else:
            os.symlink(path, "%s/%s" % (BIN, name))
    # the real home, runtime sockets and temporary files are gone from here on
    for hidden in ("/home", "/root", "/run/user", "/tmp"):
        if os.path.isdir(hidden):
            sh("mount", "-t", "tmpfs", "tmpfs", hidden)
    sh("ip", "link", "set", "lo", "up")
    plan["agents"] = list(plan["agents"])
    os.execvp("setpriv", ["setpriv", "--ambient-caps", "-all", "--inh-caps", "-all", sys.executable, "-I",
                          "/mnt/repo/agents/resume/real-test.py", "--run", json.dumps(plan)])


# -- the fake model server

SEEN = []


def event(kind, **data):
    return "event: %s\ndata: %s\n\n" % (kind, json.dumps({"type": kind, **data}))


def messages(model):
    message = {"id": "msg_%d" % len(SEEN), "type": "message", "role": "assistant", "model": model, "content": [],
               "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
    whole = {**message, "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"}
    stream = [
        event("message_start", message=message),
        event("content_block_start", index=0, content_block={"type": "text", "text": ""}),
        event("content_block_delta", index=0, delta={"type": "text_delta", "text": "ok"}),
        event("content_block_stop", index=0),
        event("message_delta", delta={"stop_reason": "end_turn", "stop_sequence": None}, usage={"output_tokens": 1}),
        event("message_stop"),
    ]
    return whole, stream


def responses(model):
    rid, mid = "resp_%d" % len(SEEN), "msg_%d" % len(SEEN)
    part = {"type": "output_text", "text": "ok", "annotations": []}
    item = {"id": mid, "type": "message", "role": "assistant", "status": "completed", "content": [part]}
    usage = {"input_tokens": 1, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 1,
             "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 2}
    start = {"id": rid, "object": "response", "model": model, "status": "in_progress", "output": []}
    done = {**start, "status": "completed", "output": [item], "usage": usage}
    at = {"item_id": mid, "output_index": 0, "content_index": 0}
    stream = [
        event("response.created", response=start),
        event("response.output_item.added", output_index=0, item={**item, "status": "in_progress", "content": []}),
        event("response.content_part.added", part={**part, "text": ""}, **at),
        event("response.output_text.delta", delta="ok", **at),
        event("response.output_text.done", text="ok", **at),
        event("response.content_part.done", part=part, **at),
        event("response.output_item.done", output_index=0, item=item),
        event("response.completed", response=done),
    ]
    return done, stream


def chat(model, ask=None):
    """answers ok, or what the prompt says: please wait, please run, please ask"""
    last = ((ask or {}).get("messages") or [{}])[-1]
    want = json.dumps(last.get("content")) if last.get("role") == "user" else ""
    tools = [t["function"]["name"] for t in (ask or {}).get("tools") or []]
    call = None
    if "please wait" in want:
        time.sleep(6)
    elif "please run" in want and "bash" in tools:
        call = "bash", {"command": "rm -rf build && echo cleaned"}
    elif "please ask" in want and "ask" in tools:
        call = "ask", {"questions": [{"id": "db", "question": "Which database?", "options": [{"label": "Postgres"}, {"label": "SQLite"}]}]}
    base = {"id": "chat_%d" % len(SEEN), "created": int(time.time()), "model": model}
    usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    whole = {**base, "object": "chat.completion", "usage": usage, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]}

    def chunk(delta, finish=None, **more):
        choice = {"index": 0, "delta": delta, "finish_reason": finish}
        return "data: %s\n\n" % json.dumps({**base, "object": "chat.completion.chunk", "choices": [choice], **more})

    if call:
        tool = {"index": 0, "id": base["id"], "type": "function", "function": {"name": call[0], "arguments": json.dumps(call[1])}}
        return whole, [chunk({"role": "assistant", "tool_calls": [tool]}), chunk({}, "tool_calls", usage=usage), "data: [DONE]\n\n"]
    return whole, [chunk({"role": "assistant", "content": "ok"}), chunk({}, "stop", usage=usage), "data: [DONE]\n\n"]


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, kind, body, status=200):
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply("application/json", b'{"object":"list","data":[{"id":"fake","object":"model"}],"models":[]}')

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        if self.headers.get("content-encoding") == "zstd":
            self.reply("application/json", b"{}", 415)
            return
        path = self.path.split("?")[0]
        text = raw.decode("utf-8", "replace")
        SEEN.append((path, text))
        try:
            ask = json.loads(text)
        except ValueError:
            ask = {}
        make = {"/v1/messages": messages, "/v1/responses": responses, "/v1/chat/completions": chat}.get(path)
        if path.endswith("/count_tokens"):
            self.reply("application/json", b'{"input_tokens":1}')
        elif not make:
            self.reply("application/json", b"{}", 404)
        elif "please fail" in json.dumps((ask.get("messages") or [""])[-1]):
            self.reply("application/json", b'{"error":{"message":"no such model","type":"invalid_request_error"}}', 400)
        else:
            name = ask.get("model", "fake")
            whole, stream = make(name, ask) if make is chat else make(name)
            if ask.get("stream"):
                self.reply("text/event-stream", "".join(stream).encode())
            else:
                self.reply("application/json", json.dumps(whole).encode())


def asked(word, after=0):
    return [text for _, text in SEEN[after:] if word in text]


# -- the scratch home

def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=1))


def environment(url):
    return {
        "HOME": HOME, "PATH": HOME + "/stub:" + BIN + ":/usr/bin:/bin", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
        "TERM": "xterm-256color", "USER": "t", "LOGNAME": "t", "TMPDIR": HOME + "/tmp", "DC_SESSION": "real",
        "XDG_RUNTIME_DIR": HOME + "/run", "XDG_STATE_HOME": HOME + "/.local/state",
        "XDG_CONFIG_HOME": HOME + "/.config", "XDG_DATA_HOME": HOME + "/.local/share",
        "XDG_CACHE_HOME": HOME + "/.cache", "HERDR_APP_HOME": HOME + "/app", "DO_NOT_TRACK": "1",
        "ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": "dummy", "DISABLE_AUTOUPDATER": "1",
        "DISABLE_TELEMETRY": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "FAKE_KEY": "dummy",
        "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1",
        "OPENCODE_DISABLE_LSP_DOWNLOAD": "1", "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1",
        "CRUSH_DISABLE_METRICS": "1", "CRUSH_DISABLE_PROVIDER_AUTO_UPDATE": "1",
        "PI_OFFLINE": "1", "PI_TELEMETRY": "0", "OMP_SKIP_SETUP": "1",
    }


def configure(url, env):
    for folder in (PROJECT, HOME + "/stub", env["TMPDIR"], env["XDG_RUNTIME_DIR"], HOME + "/.claude"):
        os.makedirs(folder, mode=0o700, exist_ok=True)
    write(HOME + "/stub/systemctl", "#!/bin/sh\nexit 0\n")
    os.chmod(HOME + "/stub/systemctl", 0o755)
    subprocess.run(["git", "init", "-q", PROJECT], env=env, check=True)
    # the hook, the reporter and config.toml, as a real install puts them
    subprocess.run([sys.executable, "-B", "/mnt/repo/clients/linux/setup/resume.py"], env=env, check=True,
                   capture_output=True)
    config = Path(env["XDG_CONFIG_HOME"]) / "dactyl-core" / "config.toml"
    # off, so an old screen cannot pass for a resumed conversation
    config.write_text(config.read_text().replace("restore_screen = true", "restore_screen = false"))
    write(HOME + "/.claude.json", {"hasCompletedOnboarding": True, "theme": "dark", "projects": {
        PROJECT: {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}}})
    write(HOME + "/.codex/config.toml", """model = "gpt-5.2"
model_provider = "fake"
check_for_update_on_startup = false

[analytics]
enabled = false

[model_providers.fake]
name = "fake"
base_url = "%s/v1"
env_key = "FAKE_KEY"
wire_api = "responses"

[projects."%s"]
trust_level = "trusted"
""" % (url, PROJECT))
    write(env["XDG_CONFIG_HOME"] + "/opencode/opencode.json", {
        "autoupdate": False, "share": "disabled", "model": "fake/fake", "small_model": "fake/fake",
        "provider": {"fake": {"npm": "@ai-sdk/openai-compatible", "options": {"baseURL": url + "/v1", "apiKey": "dummy"},
                              "models": {"fake": {"name": "fake"}}}}})
    model = {"model": "fake", "provider": "fake"}
    write(env["XDG_CONFIG_HOME"] + "/crush/crush.json", {
        "providers": {"fake": {"type": "openai-compat", "base_url": url + "/v1", "api_key": "dummy", "models": [
            {"id": "fake", "name": "fake", "context_window": 100000, "default_max_tokens": 1000}]}},
        "models": {"large": model, "small": model},
        "options": {"disable_provider_auto_update": True, "disable_metrics": True}})
    fake = {"providers": {"fake": {"baseUrl": url + "/v1", "api": "openai-completions", "apiKey": "dummy", "models": [
        {"id": "fake", "name": "fake", "contextWindow": 100000, "maxTokens": 1000,
         "input": ["text", "image"]}]}}}
    write(HOME + "/.pi/agent/models.json", fake)
    write(HOME + "/.pi/agent/settings.json", {"defaultProvider": "fake", "defaultModel": "fake", "enableInstallTelemetry": False})
    # pi asks before nothing by itself: its docs leave that to an extension
    write(HOME + "/.pi/agent/extensions/gate.ts", """export default function (pi) {
  pi.on("tool_call", async (event, ctx) => {
    if (event.toolName !== "bash") return;
    const yes = await ctx.ui.confirm("Run this command?", event.input.command, { blockedKind: "permission" });
    if (!yes) return { block: true, reason: "no" };
  });
}
""")
    # json is yaml too
    write(HOME + "/.omp/agent/models.yml", fake)
    write(HOME + "/.omp/agent/config.yml", {
        "modelRoles": {"default": "fake/fake"}, "startup": {"checkUpdate": False, "setupWizard": False},
        "marketplace": {"autoUpdate": "off"}, "tools": {"approvalMode": "always-ask"}})


# -- one real agent in a kept terminal

ID = {"claude": r"claude --resume (\S+)", "codex": r"codex resume (\S+)", "opencode": r"opencode -s (\S+)",
      "crush": r"crush --session (\S+)", "pi": r"pi --session (\S+)", "omp": r".*/(?:omp|\S+\.js) --restore (\S+)"}
FRESH = {"claude": "/clear", "codex": "/new", "opencode": "/new", "crush": "ctrl+n", "pi": "/new", "omp": "/new"}
# on screen once the agent takes typing
READY = {"claude": "Claude Code", "codex": "OpenAI Codex", "opencode": "ctrl+p commands", "crush": "ctrl+p commands",
         "pi": "(auto)", "omp": "\u2570\u2500"}
failed, words = [], ("quokka%03d" % n for n in itertools.count(1))


class Core:
    def __init__(self, env):
        self.env = env

    def __call__(self, *argv, ok=True):
        got = subprocess.run([BIN + "/dactyl-core", *argv], env=self.env, cwd=PROJECT, capture_output=True,
                             text=True, timeout=60)
        if ok and got.returncode:
            raise RuntimeError("dactyl-core %s: %s" % (" ".join(argv), got.stderr or got.stdout))
        return got.stdout

    def screen(self, name):
        return self("read", name, ok=False)

    def reported(self, name):
        """the command this terminal would get back, as core has it on disk"""
        state = json.loads(Path(self.env["XDG_STATE_HOME"], "dactyl-core", "real", "terminals.json").read_text())
        for terminal in state["terminals"].values():
            if terminal["name"] == name and terminal["state"] == "live":
                found = [w["record"] for w in (terminal.get("resume") or {}).get("words", {}).values() if w["record"]]
                # the outermost reporter is the one core starts again
                found = [r for r in found if not r["ancestors"]] or found
                return " ".join(found[-1]["argv"]) if found else None
        return None


def until(what, seconds=30):
    end = time.monotonic() + seconds
    while True:
        got = what()
        if got or time.monotonic() > end:
            return got
        time.sleep(0.2)


def check(name, ok, detail=""):
    if not ok:
        failed.append(name)
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok or not detail else ": %s" % str(detail)[-900:]),
          flush=True)
    return ok


class Agent:
    def __init__(self, core, kind, name):
        self.core, self.kind, self.name = core, kind, name
        core("run", "--bg", "--keep", "--no-parent", "--name", name, "--", kind)
        self.ready()

    def ready(self):
        if not until(lambda: READY[self.kind] in self.core.screen(self.name)):
            raise RuntimeError("%s did not come up:\n%s" % (self.name, self.core.screen(self.name)))
        time.sleep(4)

    def type(self, text, sent):
        self.core("send", self.name, text, "--force")
        # some take the enter that comes with a paste as a new line
        if not until(sent, 4):
            self.core("keys", self.name, "enter")
        return until(sent)

    def prompt(self, word):
        """the requests that carried this prompt"""
        after = len(SEEN)
        self.type("say " + word, lambda: asked(word, after))
        time.sleep(3)
        return asked(word, after)

    def fresh(self):
        how = FRESH[self.kind]
        if how.startswith("/"):
            self.core("send", self.name, how, "--force")
            time.sleep(2)
            if self.kind != "claude":
                # closes a completion menu that took the first enter
                self.core("keys", self.name, "enter")
        else:
            self.core("keys", self.name, how)
        time.sleep(3)

    def id_is(self, other=None):
        """waits for a report naming a session, other than the one given"""
        def new():
            got = self.core.reported(self.name)
            found = got and re.fullmatch(ID[self.kind], got)
            return found[1] if found and found[1] != other else None
        return until(new, 25)


def lose(core, agents):
    # core does not try a program it restarted a second time within 10 seconds
    time.sleep(11)
    core("server", "stop")
    core("server", "start")
    for a in agents:
        a.ready()


def knows(label, agent, own, *others):
    """after a loss: what the agent sends along with a new prompt is its own earlier conversation"""
    word = next(words)
    requests = agent.prompt(word)
    ok = any(own in r and not any(o in r for o in others) for r in requests)
    check(label, ok, "%d requests, screen:\n%s" % (len(requests), agent.core.screen(agent.name)))


def plain(core, kind):
    word = next(words)
    a = Agent(core, kind, kind + "-one")
    check("%s: the prompt reached the model" % kind, a.prompt(word), core.screen(a.name))
    first = a.id_is()
    check("%s: reports a command with a session id" % kind, first, core.reported(a.name))
    lose(core, [a])
    check("%s: relaunched with that id" % kind, first and a.id_is() == first, core.reported(a.name))
    check("%s: the earlier prompt is on screen" % kind, until(lambda: word in core.screen(a.name), 15),
          core.screen(a.name))
    knows("%s: plain resume keeps the conversation" % kind, a, word)
    # a second loss, of the relaunched program
    lose(core, [a])
    knows("%s: and again after a second loss" % kind, a, word)
    core("kill", a.name)


def two(core, kind):
    wa, wb = next(words), next(words)
    a, b = Agent(core, kind, kind + "-a"), Agent(core, kind, kind + "-b")
    # the one started second talks first
    b.prompt(wb)
    b_id = b.id_is()
    a.prompt(wa)
    a_id = a.id_is()
    check("%s: two in one folder report their own ids" % kind, a_id and b_id and a_id != b_id,
          (core.reported(a.name), core.reported(b.name)))
    lose(core, [a, b])
    knows("%s: first of two gets its own back" % kind, a, wa, wb)
    knows("%s: second of two gets its own back" % kind, b, wb, wa)
    core("kill", a.name)
    core("kill", b.name)


def switched(core, kind):
    old, new, newer = next(words), next(words), next(words)
    a = Agent(core, kind, kind + "-new")
    a.prompt(old)
    first = a.id_is()
    a.fresh()
    a.prompt(new)
    second = a.id_is(first)
    check("%s: %s changes the reported id" % (kind, FRESH[kind]), first and second, core.reported(a.name))
    lose(core, [a])
    knows("%s: after %s the later session comes back" % (kind, FRESH[kind]), a, new, old)
    # again, now that the id is on the command line
    a.fresh()
    a.prompt(newer)
    third = a.id_is(second)
    check("%s: %s inside a resumed session changes the id" % (kind, FRESH[kind]), third, core.reported(a.name))
    lose(core, [a])
    knows("%s: and that one comes back" % kind, a, newer, new)
    core("kill", a.name)


def quit_is_forgotten(core):
    a = Agent(core, "claude", "claude-quit")
    a.prompt(next(words))
    a.id_is()
    core("send", a.name, "/exit", "--force")
    check("claude: /exit takes the report back", until(lambda: core.reported(a.name) is None, 15),
          core.reported(a.name))


def dactyl(core, *args):
    """(exit status, what it printed)"""
    got = subprocess.run([sys.executable, "-B", "/mnt/repo/compat/rex-cli/dactyl", *args], env=core.env, cwd=PROJECT,
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    return got.returncode, got.stdout + got.stderr


def png(side=32):
    """a white square"""
    def part(name, data):
        return len(data).to_bytes(4, "big") + name + data + zlib.crc32(name + data).to_bytes(4, "big")

    head = side.to_bytes(4, "big") * 2 + bytes((8, 2, 0, 0, 0))
    rows = zlib.compress((b"\0" + b"\xff" * side * 3) * side)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", rows) + part(b"IEND", b"")


def states(core, kind):
    """what these two report without anything installed for them, and the text and pictures dactyl sends them"""
    code, said = dactyl(core, "skill", "setup", "--agent", kind)
    check("%s: the skill is written" % kind, not code, said)
    after = len(SEEN)
    a = Agent(core, kind, kind + "-state")
    seen = lambda: json.loads(core("get", a.name)).get("status") or {}
    fine = lambda state: until(lambda: seen().get("state") == state, 15) and seen().get("app") == kind
    waiting = lambda: json.loads(dactyl(core, "prompts", "ls", "--all", "--json")[1])["prompts"]
    show = lambda: "%s\n%s" % (seen(), core.screen(a.name))
    check("%s: idle" % kind, fine("idle"), show())

    core("send", a.name, "please wait", "--force")
    check("%s: working" % kind, fine("working"), show())
    code, said = dactyl(core, "prompts", "reply", a.name, "not now")
    check("%s: no reply while it works" % kind, code and "is working" in said, said)
    code, said = dactyl(core, "send-to-agent", "for later", "-b", a.name)
    check("%s: text put in its input while it works" % kind, not code and until(lambda: "for later" in core.screen(a.name), 5), said)
    check("%s: done" % kind, fine("done"), show())
    # omp has a small model shorten the description, in a request of its own
    listed = "<name>rex</name>" if kind == "pi" else "\\n- rex: "
    check("%s: its model is told of the skill" % kind, any('"tools"' in r for r in asked(listed, after)))
    code, said = dactyl(core, "prompts", "reply", a.name, "over it")
    check("%s: no reply over a draft" % kind, code and "unsent text" in said, said + show())
    core("keys", a.name, "ctrl+c")
    time.sleep(1)
    for what, draft in {"starts with empty lines": "\n\nfor later", "ends below a line of its own": "notes\n\u2500\u2500 plan \u2500\u2500\n "}.items():
        dactyl(core, "send-to-agent", draft, "-b", a.name)
        time.sleep(1)
        code, said = dactyl(core, "prompts", "reply", a.name, "over it")
        check("%s: no reply over a draft that %s" % (kind, what), code and "unsent text" in said, said + show())
        core("keys", a.name, "ctrl+c")
        time.sleep(1)

    for what, text in {"a line": "say it once", "two lines": "say one\nsay two", "two paragraphs": "say one\n\nsay two", "12 lines": "\n".join("say %d" % i for i in range(12)),
                       "1500 characters": "say " + "long " * 300 + "end"}.items():
        after = len(SEEN)
        code, said = dactyl(core, "prompts", "reply", a.name, text)
        check("%s: a reply of %s is sent" % (kind, what), not code and until(lambda: asked(json.dumps(text)[1:-1], after), 10), said + show())
        until(lambda: seen().get("state") == "done", 10)
        time.sleep(2)

    core("send", a.name, "please run", "--force")
    check("%s: asks for permission" % kind, fine("blocked") and seen().get("kind") == "permission" and seen().get("msg"), show())
    check("%s: prompts lists it" % kind, [p["kind"] for p in waiting() if p["name"] == a.name] == ["permission"], waiting())
    code, said = dactyl(core, "send-to-agent", "yes", "-b", a.name)
    check("%s: no text while it asks" % kind, code and "waits for an answer" in said, said)
    # omp takes no answer in the first moments
    time.sleep(3)
    core("keys", a.name, "enter")
    check("%s: goes on after the answer" % kind, fine("done"), show())
    if kind == "omp":
        core("send", a.name, "please ask", "--force")
        check("omp: asks a question", fine("blocked") and seen().get("kind") == "question" and "Which database?" in (seen().get("msg") or ""), show())
        core("keys", a.name, "enter")
        check("omp: goes on after the answer to it", fine("done"), show())

    picture = Path(PROJECT, "a shot.png")
    picture.write_bytes(png())
    after = len(SEEN)
    code, said = dactyl(core, "send-to-agent", "say what this is", "--image", str(picture), "-b", a.name)
    time.sleep(2)
    core("keys", a.name, "enter")
    got = until(lambda: asked("say what this is", after), 10)
    # pi gives its model the path, to open with its read tool
    sent = json.dumps(' "%s"' % picture)[1:-1] if kind == "pi" else "data:image"
    check("%s: a picture goes along" % kind, not code and got and any(sent in r for r in got), said + str(got)[-600:])

    time.sleep(2)
    core("send", a.name, "please fail", "--force")
    check("%s: failed" % kind, fine("error") and "no such model" in (seen().get("msg") or ""), show())
    core("kill", a.name)


def main(plan):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d" % server.server_port
    env = environment(url)
    configure(url, env)
    os.chdir(PROJECT)
    core = Core(env)
    core("server", "start")
    reporter = str(Path(env["XDG_DATA_HOME"], "dactyl", "dactyl-agent-resume.py"))
    subprocess.Popen([sys.executable, "-I", reporter], env=env, stdout=subprocess.DEVNULL)
    for kind in plan["agents"]:
        version = subprocess.run([kind, "--version"], env=env, capture_output=True, text=True, timeout=60).stdout
        print("== %s: %s" % (kind, version.strip()), flush=True)
        cases = [plain, two, switched] + [states] * (kind in ("pi", "omp")) + ([lambda c, _: quit_is_forgotten(c)] if kind == "claude" else [])
        for case in cases:
            try:
                case(core, kind)
            except Exception as e:
                check("%s: %s ran to the end" % (kind, case.__name__), False, repr(e))
    core("server", "stop", ok=False)
    print("%d failed" % len(failed))
    # leaving ends the pid namespace, and every program and file in it
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--mount"]:
        mount(json.loads(sys.argv[2]))
    elif sys.argv[1:2] == ["--run"]:
        main(json.loads(sys.argv[2]))
    else:
        outer([a for a in sys.argv[1:]] or list(AGENTS))
