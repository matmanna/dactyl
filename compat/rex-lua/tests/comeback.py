#!/usr/bin/env python3
"""lua blocks on a throwaway dactyl-core that loses its programs, as in a reboot: each is there again, with its saved state.
needs dcore on PATH"""
import json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.realpath(__file__))
BLOCK = os.path.join(HERE, "..", "dactyl-block")
D = os.path.realpath(tempfile.mkdtemp(prefix="cb-"))
CORE = shutil.which("dcore") or sys.exit("needs dcore on PATH")
ENV = {
    "HOME": D + "/home", "PATH": os.path.dirname(CORE) + ":" + os.environ["PATH"], "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "comeback", "HERDR_APP_HOME": D + "/app", "DACTYL_LUA_HERDR_APP": "false",
}
VIEW = '''rex.block_type{ name = "%s", create = function(self) self.state.count = self.state.count or 0 end,
  on_key = function(self) self.state.count = self.state.count + 1 end,
  draw = function(self, frame) frame:print(1, 1, "%s counts ", self.state.count) end }
'''
failed = []


def core(*argv):
    return subprocess.run([CORE, *argv], env=ENV, cwd=D, capture_output=True, text=True, timeout=60).stdout


def shows(name, want, seconds=15):
    end = time.monotonic() + seconds
    while want not in core("read", name):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def check(name, ok, detail=""):
    if not ok:
        failed.append(name)
        print("FAIL", name, str(detail)[-900:])


def main():
    for name in ("home", "config", "state", "data", "cache", "r", "tmp", "app"):
        os.mkdir(D + "/" + name, 0o700)
    with open(D + "/one.lua", "w") as f:
        f.write(VIEW % ("test.one.view", "one"))
    with open(D + "/team.lua", "w") as f:
        f.write(VIEW % ("test.team.view", "team"))
    with open(D + "/init.lua", "w") as f:
        f.write('rex.plugin{ name = "team", module = "team" }\n')
    run = [sys.executable, "-B", BLOCK, "run"]
    blocks = {
        "one": [*run, D + "/one.lua", "--id", "one"],
        "team": [*run, "test.team.view", "--config", D + "/init.lua", "--id", "team", "--options", "{}"],
    }
    try:
        for name, argv in blocks.items():
            core("run", "--bg", "--keep", "--no-parent", "--name", name, "--", *argv)
            check(name + " is drawn", shows(name, name + " counts 0"), core("read", name))
            core("keys", name, "x")
            core("keys", name, "x")
            check(name + " takes keys", shows(name, name + " counts 2"), core("read", name))
        # run by hand in a shell, and closed again
        core("run", "--bg", "--keep", "--no-parent", "--name", "shell", "--", "/bin/sh")
        core("send", "shell", " ".join([*run, D + "/one.lua", "--id", "closed"]), "--force")
        check("a block in a shell is drawn", shows("shell", "one counts 0"), core("read", "shell"))
        core("keys", "shell", "ctrl+c")
        time.sleep(3)
        core("server", "stop")
        core("server", "start")
        for name in blocks:
            check(name + " is back with its state", shows(name, name + " counts 2"), core("read", name))
            core("keys", name, "x")
            check(name + " takes keys again", shows(name, name + " counts 3"), core("read", name))
        core("send", "shell", "echo still a she''ll", "--force")
        check("a block that was closed stays closed", shows("shell", "still a shell") and "one counts" not in core("read", "shell"), core("read", "shell"))
    finally:
        for name in (*blocks, "shell"):
            core("kill", name)
        core("server", "stop")
        shutil.rmtree(D, ignore_errors=True)
    print("%d failed" % len(failed) if failed else "blocks come back: ok")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
