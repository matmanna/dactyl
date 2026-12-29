"""dactyl popout: panes in desktop windows of their own, which the window manager places"""

import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

APP_ID = "dev.dactyl.pane"
WAIT = 15
# {id} is the app id. the command to run comes after the last word
TERMINALS = {
    "foot": "foot --app-id={id}",
    "kitty": "kitty --class={id} -o confirm_os_window_close=0",
    "alacritty": "alacritty --class={id} -e",
    "ghostty": "ghostty --class={id} --gtk-single-instance=false --confirm-close-surface=false -e",
}
# they name the terminal that popout was typed in, and the new window is not in it
INHERITED = ("DC_TERMINAL_ID", "DC_TERMINAL_SOCKET", "DC_SCOPE", "DC_RUNTIME", "HC_TERMINAL_ID", "HC_TERMINAL_SOCKET",
             "HC_SCOPE", "HC_RUNTIME", "HC_SOCKET", "REX_BLOCK")


def app_id(session):
    """an app id that names the session. gtk takes only letters, digits, _ and -, and no digit first"""
    name = re.sub(r"[^a-z0-9]+", "_", session.lower()).strip("_") or "session"
    return f"{APP_ID}.{'_' if name[0].isdigit() else ''}{name}"


def terminal(rex, opts):
    """the words that open a window, still with {id}"""
    chosen = opts.get("terminal") or os.environ.get("DACTYL_POPOUT_TERMINAL")
    if chosen:
        try:
            words = shlex.split(TERMINALS.get(chosen, chosen))
        except ValueError as e:
            raise rex.Fail(rex.USAGE, f"rex: --terminal: {e}")
        if not words or not shutil.which(words[0]):
            raise rex.Fail(rex.NOT_FOUND, f"Error: there is no program {words[0] if words else chosen!r}")
        return words
    preferred = os.path.basename(os.environ.get("TERMINAL") or "")
    for name in sorted(TERMINALS, key=lambda n: n != preferred):
        if shutil.which(name):
            return shlex.split(TERMINALS[name])
    raise rex.Fail(rex.NOT_FOUND, "Error: popout opens windows of " + ", ".join(TERMINALS)
                   + ", and none is installed. name another one with --terminal")


def lock_file(folder, sock, addr):
    core = hashlib.sha256(os.path.realpath(sock).encode()).hexdigest()[:12]
    return os.path.join(folder, f"{core}-{addr.replace('/', '%')}")


def is_out(path):
    """whether a window holds the lock"""
    try:
        with open(path) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True


def show(path, title, argv):
    """runs in the new window: takes the pane's lock and becomes the program that shows it, which keeps the lock"""
    lock = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    # is_out holds it for an instant
    until = time.monotonic() + 1
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() > until:
                sys.exit("this pane is already in its own window")
            time.sleep(0.02)
    os.set_inheritable(lock, True)
    os.write(1, f"\x1b]2;{title}\x07".encode())
    os.execv(argv[0], argv)


class Windows:
    def __init__(self, rex, ctx, opts):
        self.rex, self.ctx = rex, ctx
        self.words = terminal(rex, opts)
        self.core = os.path.abspath(shutil.which(ctx.dcore))
        self.sock = ctx.socket_path()
        try:
            self.folder = rex.coreconn.private_dir(os.path.join(rex.hostos.runtime_dir(), "dactyl-popout"))
        except OSError as e:
            raise rex.Fail(rex.FAILED, f"rex: cannot use the folder for popout: {e}")
        self.env = {k: v for k, v in os.environ.items() if k not in INHERITED}
        self.env["DC_SOCKET"] = self.sock

    def open(self, b):
        """False when the pane already has a window. returns once the new window shows the pane"""
        path = lock_file(self.folder, self.sock, b["addr"])
        # the pane's own lock is taken only in the new window, so popouts of one pane take turns until then
        with open(path + ".opening", "w") as turn:
            fcntl.flock(turn, fcntl.LOCK_EX)
            if is_out(path):
                return False
            self.start(b, path)
        return True

    def start(self, b, path):
        rex = self.rex
        session = b["session"]["label"]
        title = rex.shown(" - ".join(x for x in (b["label"] or b["window"]["label"], session) if x))
        ident = app_id(session)
        argv = [w.replace("{id}", ident) for w in self.words]
        argv += [sys.executable, "-B", os.path.realpath(__file__), path, title, self.core, "attach", b["addr"]]
        try:
            window = subprocess.Popen(argv, env=self.env, cwd=os.path.expanduser("~"), start_new_session=True,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise rex.Fail(rex.FAILED, f"rex: cannot start {self.words[0]}: {e.strerror}")
        until = time.monotonic() + WAIT
        while not is_out(path):
            if window.poll():
                raise rex.Fail(rex.FAILED, f"rex: {self.words[0]} ended with status {window.returncode} and showed no window")
            if time.monotonic() > until:
                raise rex.Fail(rex.FAILED, f"rex: {self.words[0]} did not show {b['id']} within {WAIT} seconds")
            time.sleep(0.03)


def live(blocks):
    return [b for b in blocks if b["live"] and b["session"]]


def follow(rex, ctx, windows, find, seen, report):
    """open a window for each pane that is started later, until the session or tab is gone"""
    stream = rex.Core(ctx)
    try:
        stream.call("events.subscribe")
        while True:
            ctx.refresh()
            blocks = find()
            if blocks is None:
                return
            for b in blocks:
                # a window that was closed stays closed
                if b["addr"] in seen:
                    continue
                seen.add(b["addr"])
                try:
                    report(b, windows.open(b))
                except rex.Fail as e:
                    sys.stderr.write(rex.shown(e.message) + "\n")
            while True:
                message = stream._line(None) or {}
                event = message.get("params") or {}
                if message.get("method") == "missed" or event.get("type") in ("created", "restarted", "finished", "lost", "removed", "labels"):
                    break
    finally:
        stream.close()


def command(rex, verb, ctx, opts, pos):
    if len(pos) > 1:
        raise rex.Fail(rex.USAGE, "rex: popout takes one BLOCK, or -w or -s for more")
    if rex.hostos.MAC:
        raise rex.unsupported("popout on macos")
    if ctx.machine:
        raise rex.unsupported("popout with -S")
    many = opts.get("window") is not None or opts.get("session") is not None or opts.get("follow")
    if pos and opts.get("follow"):
        raise rex.Fail(rex.USAGE, "rex: --follow takes a session or a window, not a BLOCK")
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        raise rex.Fail(rex.FAILED, "rex: popout needs a desktop: WAYLAND_DISPLAY and DISPLAY are not set")
    if pos or not many:
        blocks = [rex.pick_block(ctx, opts, pos[0] if pos else None)]
        if not live(blocks):
            raise rex.Fail(rex.NOT_FOUND, f"Error: block {blocks[0]['id']} has ended or is in no session")
    else:
        by_window = opts.get("window") is not None
        target = (rex.pick_window if by_window else rex.pick_session)(ctx, opts)["id"]

        def find():
            """the panes with a program, or None when the session or window is gone"""
            found = next((x for x in (ctx.world.windows() if by_window else ctx.world.sessions) if x["id"] == target), None)
            if not found:
                return None
            return live(b for w in ([found] if by_window else found["windows"]) for b in w["blocks"])

        blocks = find() or []
    windows = Windows(rex, ctx, opts)
    opened, already = [], []

    def report(b, new):
        (opened if new else already).append(b["id"])
        if opts.get("json"):
            if opts.get("follow"):
                rex.emit(json.dumps({"block_id": b["id"], "opened": new}, separators=(",", ":")))
        elif new:
            rex.emit(b["id"])
        else:
            sys.stderr.write(f"{b['id']} is already in its own window\n")
        sys.stdout.flush()

    for b in blocks:
        report(b, windows.open(b))
    if opts.get("follow"):
        follow(rex, ctx, windows, find, {b["addr"] for b in blocks}, report)
    elif opts.get("json"):
        rex.emit_json({"opened": opened, "already_open": already})


if __name__ == "__main__":
    show(sys.argv[1], sys.argv[2], sys.argv[3:])
