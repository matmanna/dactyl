"""a tab of a session on this computer whose terminal is on a host that has no dactyl-core

a host with a Rex server: the terminal is made there, and `attach --follow --host` keeps this tab on it.
any other host: the tab is a plain ssh connection
"""
import base64
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import time

import rexlink  # says where rexlayout is
import rexlayout
import rexpane

L_STATE, L_SESSION, L_NAME = "rex.host.state", "rex.host.session", "rex.host.name"
# seconds in which dactyl-core says that a tab was closed
SETTLE = 5
# what a full-screen program leaves on when its connection drops
# leaving the other screen puts the cursor where it was last saved
RESET = "\x1b7\x1b[?1049l\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1004l\x1b[?1006l\x1b[?2004l\x1b[?25h\x1b[0m\r\n"
PLAIN = "Plain ssh connection to %s. Its programs end if the connection drops."
STEADY = 30
AGAIN = "Connected to %s again, in a new shell."
ENDED = "The connection to %s ended, and its programs with it."
RENEWED = "The Rex server on %s no longer has the terminal that was here. This is a new shell."


class Tab:
    """what dactyl-core is told about the terminal this runs in"""

    def __init__(self, rx, args):
        self.rx, self.args = rx, args
        self.address = os.environ.get("DC_TERMINAL_ID") or ""
        self.told = None

    def tell(self, labels):
        if not self.address or labels == self.told:
            return
        core = rexlink.Core(rexlink.core_binary(None))
        try:
            core.call("terminal.label", {"terminal": self.address, "labels": labels})
            self.told = labels
        except (OSError, rexlayout.LayoutError):
            pass
        finally:
            core.close()

    def reached(self, session=None):
        self.tell({L_STATE: "available", **({L_SESSION: session} if session else {})})

    def lost(self):
        self.tell({L_STATE: "unavailable"})

    def share(self):
        """the terminal's stream goes through the ssh connection of its requests"""
        state = rexlink.state_dir(self.args, make=False)
        os.environ["DACTYL_REX_SSH_CONTROL"] = rexlink.control_path(state, "host-" + (self.address or str(os.getpid())))
        os.environ["DACTYL_REX_SSH_MASTER"] = "auto"

    def renew(self, ctl):
        """a new shell, in the session that the host's other tabs went to when they lost theirs too"""
        core, labels = rexlink.Core(rexlink.core_binary(None)), {}
        try:
            labels = core.call("terminal.get", {"terminal": self.address}).get("labels") or {}
        except (OSError, rexlayout.LayoutError):
            pass
        finally:
            core.close()
        folder = rexlink.state_dir(self.args)
        with open(os.path.join(folder, "host.lock"), "w") as turn:
            fcntl.flock(turn, fcntl.LOCK_EX)
            return make(self.rx, ctl, {"label": labels.get(L_NAME), "session": labels.get(L_SESSION)})[1]

    def left(self, block):
        """whether the tab was closed is known only after this process ended, so another one asks"""
        if not self.address or not block:
            return
        env = {k: v for k, v in os.environ.items() if k not in ("DC_SCOPE", "DACTYL_REX_SSH_CONTROL")}
        subprocess.Popen([sys.executable, "-B", os.path.join(rexlink.HERE, "dactyl-rex"), "host-close", "-S", self.args.server,
                          "--rex", self.args.rex, "--terminal", self.address, block], env=env, start_new_session=True, cwd="/",
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make(rx, ctl, want):
    """(session, block) of a new terminal on the server, in the session it was asked for or one with that label, else in a new one"""
    layout = {"block": {"flavor": rx.SHELL_FLAVOR, "options": want.get("options") or {}}}
    ctl.call("session.attach_all", {"event_scope": "session"})
    label = str(want.get("label") or "")[:128]
    known = {sid: view.get("label") for sid, view in rx.views_of(ctl).items()}
    session = next((sid for sid in known if sid == want.get("session")), None) or next((sid for sid in known if label and known[sid] == label), None)
    if session:
        try:
            return session, ctl.call("session.new_window", {"session_id": session, "layout": layout})["block_ids"][0]
        except rx.Fail as e:
            if e.code != "session_not_found":
                raise
    session = ctl.call("session.create", {**({"label": label} if label else {}), "initial_windows": [{"layout": layout}]})["session_id"]
    view = ctl.call("session.view", {"session_id": session})
    return session, next(b["block_id"] for _, _, b in rx.blocks_of(view))


def close(rx, args):
    """ends a terminal on the server once the tab that showed it was closed. a core that stopped or restarted closed nothing"""
    for number in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(number, signal.SIG_IGN)
    core, end = rexlink.Core(rexlink.core_binary(None)), time.monotonic() + SETTLE
    while True:
        time.sleep(0.25)
        try:
            found = core.call("terminal.get", {"terminal": args.terminal})
            closed = found.get("state") == "finished" and found.get("reason") == "killed"
        except rexlayout.LayoutError as e:
            closed = "no terminal" in str(e)
        except OSError:
            closed = False
        if closed:
            break
        if time.monotonic() > end:
            return 0
    core.close()
    ctl = rx.Control(args.server, args.rex)
    hit = rx.locate(ctl, args.block)
    if not hit:
        return 0
    session = hit[0]["session_id"]
    ctl.call("block.close", {"session_id": session, "block_id": args.block})
    if not any(True for _ in rx.blocks_of(ctl.call("session.view", {"session_id": session}))):
        ctl.call("session.destroy", {"session_id": session})
    ctl.ws.close()
    return 0


def ssh_words(rx, server, *options):
    where, port, _ = rx.ssh_place(server)
    argv = ["ssh", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", *options]
    return argv + (["-p", port] if port else []) + ["--", where]


def refusal(rx, server):
    """why plain ssh does not get in, or nothing"""
    argv = ssh_words(rx, server, "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10")
    try:
        got = subprocess.run(argv + ["exit 0"], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=30)
    except subprocess.TimeoutExpired:
        return "%s did not answer within 30 s." % rx.host_of(server)
    return "" if got.returncode == 0 else rx.explain(got.returncode, got.stderr, rx.host_of(server))


def probe(rx, args):
    """how a terminal can be had on this host: from its Rex server, else from ssh"""
    try:
        ctl = rx.Control(args.server, args.rex)
        ctl.ws.close()
        print(json.dumps({"way": "rex", "revision": ctl.revision}))
        return 0
    except (rx.Fail, OSError) as e:
        why = rx.clean(e)
    refused = refusal(rx, args.server)
    if refused:
        raise rx.Fail(refused)
    print(json.dumps({"way": "ssh", "why": why}))
    return 0


def new(rx, args):
    want = json.load(sys.stdin)
    ctl = rx.Control(args.server, args.rex)
    try:
        session, block = make(rx, ctl, want)
    except rx.Fail as e:
        if ctl.ws.closed or not e.code:
            raise
        print(json.dumps({"refused": rx.clean(e)}))
        return 0
    ctl.ws.close()
    print(json.dumps({"session": session, "block": block}))
    return 0


class Shell:
    """a tab that is a plain ssh connection, for a host with nothing that would keep its programs"""

    def __init__(self, rx, args):
        self.rx, self.args, self.host = rx, args, rx.host_of(args.server)
        self.tab = Tab(rx, args)
        self.wake_r, self.wake_w = os.pipe()

    def say(self, text):
        os.write(1, ("\x1b[2m%s\x1b[0m\r\n" % rexpane.printable(text)).encode())

    def wait(self, seconds):
        """False when the tab is closing"""
        ready = select.select([0, self.wake_r], [], [], seconds)[0]
        if self.wake_r in ready:
            os.read(self.wake_r, 64)
        return 0 not in ready or bool(os.read(0, 4096))

    def run(self):
        signal.signal(signal.SIGUSR1, lambda *_: os.write(self.wake_w, b"r"))
        name = rexpane.Identity()
        name.set("ssh")
        if name.libc:
            # this process stays in the folder it started in, so dactyl-core may read it
            name.libc.prctl(4, 1, 0, 0, 0)
        again, command = self.args.again, self.args.command
        # a tab that dactyl-core starts again has lost its programs, and must not run its first command twice
        os.write(1, rexpane.resume_report([sys.executable, "-B", os.path.join(rexlink.HERE, "dactyl-rex"), "host-ssh",
                                           "-S", self.args.server, "--again"]))
        failures = 0
        while True:
            self.say((AGAIN if again else PLAIN) % self.host)
            began = time.monotonic()
            words = [] if again or not command else [base64.b64decode(command).decode()]
            code = subprocess.call(ssh_words(self.rx, self.args.server, "-t") + words)
            if code != 255:
                return code
            self.tab.lost()
            os.write(1, RESET.encode())
            self.say(ENDED % self.host)
            # a host that takes the login and hangs up at once is not asked every second
            failures = failures + 1 if time.monotonic() - began < STEADY else 0
            while True:
                delay = rexpane.BACKOFF[min(failures, len(rexpane.BACKOFF) - 1)]
                if delay == 8:
                    self.say("Trying again every few seconds, or press Enter.")
                if not self.wait(delay):
                    return 0
                if not refusal(self.rx, self.args.server):
                    break
                failures += 1
            again = True
            self.tab.reached()


def main(rx, args):
    if args.cmd == "host-ssh":
        return Shell(rx, args).run()
    return {"host-probe": probe, "host-new": new, "host-close": close}[args.cmd](rx, args)
