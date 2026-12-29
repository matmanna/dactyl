#!/usr/bin/env python3
"""runs inside the sandbox that run.py makes: opens the window on a hidden display and tries one plugin

/tmp/w is the scratch folder, /tmp/dactyl the checkout, /tmp/plugin the plugin's source, /tmp/programs its programs
"""
import json, os, re, shlex, shutil, subprocess, sys, time

W = "/tmp/w"
HOME = W + "/home"
APP = HOME + "/.herdr-app-dactyl"
CONFIG = HOME + "/.config/rex"
WORK = HOME + "/work"
REPO = WORK + "/orchard"
SHELL = "com.superlogical.terminal.shell"
HERE = os.path.dirname(os.path.realpath(__file__))


class Failed(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Failed(why)


def clean(text):
    return re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)", "", text or "").strip()


class Bench:
    def __init__(self, plugin):
        self.plugin = plugin
        self.said = {}
        self.display = ""
        self.windowed = False
        self.env = {
            "HOME": HOME, "PATH": ":".join([W + "/stub", HOME + "/.local/bin", "/tmp/bin", *self.programs(), "/usr/bin", "/bin"]),
            "XDG_RUNTIME_DIR": W + "/r", "XDG_STATE_HOME": HOME + "/.local/state", "XDG_CONFIG_HOME": HOME + "/.config",
            "XDG_DATA_HOME": HOME + "/.local/share", "XDG_CACHE_HOME": HOME + "/.cache", "TMPDIR": W + "/t", "DC_SESSION": "accept",
            "LANG": "C.UTF-8", "TERM": "xterm-256color", "SHELL": "/bin/bash", "EDITOR": "true",
            "HERDR_APP_HOME": APP, "DACTYL_APP_HOME": APP, "HERDR_APP_NO_UPDATE": "1",
        }

    def programs(self):
        found = []
        for p in self.plugin.get("programs", []):
            found.append(os.path.join("/tmp/programs", p["name"], os.path.dirname(p["run"])).rstrip("/"))
        return found

    def run(self, *argv, timeout=30, stdin=None, env=None):
        try:
            p = subprocess.run(argv, env={**self.env, **(env or {})}, cwd=HOME, capture_output=True, text=True, errors="replace", timeout=timeout,
                               **({"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}))
        except subprocess.TimeoutExpired as e:
            raise Failed("%s did not finish in %d s" % (shlex.join(argv)[:120], timeout)) from e
        print("$", shlex.join(argv)[:300], "->", p.returncode)
        for text in (p.stdout, p.stderr):
            if text.strip():
                print(clean(text)[:3000])
        sys.stdout.flush()
        return p

    def ok(self, *argv, **more):
        p = self.run(*argv, **more)
        need(p.returncode == 0, "`%s` failed: %s" % (shlex.join(argv)[:80], clean(p.stderr or p.stdout)[-600:] or "status %d" % p.returncode))
        return p.stdout

    def rex(self, *argv, **more):
        return self.ok("rex", *argv, **more)

    def json(self, *argv, **more):
        return json.loads(self.rex(*argv, "--json", **more))

    def lua(self, code, **args):
        return json.loads(self.rex("do", "--json", "-e", code, *["%s=%s" % a for a in args.items()]) or "null")

    # folders and the config file

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def fixtures(self):
        for folder in (W + "/stub", W + "/t", W + "/shots", APP + "/dactyl", HOME + "/.local/bin", CONFIG, WORK):
            os.makedirs(folder, exist_ok=True)
        os.makedirs(W + "/r", mode=0o700)
        self.write(W + "/stub/systemctl", "#!/bin/sh\nexit 0\n", 0o755)
        self.write(HOME + "/.profile", "export PATH=%s\nPS1='$ '\n" % shlex.quote(self.env["PATH"]))
        self.write(HOME + "/.bashrc", ". ~/.profile\n")
        self.write(HOME + "/.gitconfig", "[user]\n\tname = Ada Example\n\temail = ada@example.com\n[init]\n\tdefaultBranch = main\n[safe]\n\tdirectory = *\n")
        self.write(APP + "/settings.json", '{"telemetry": false, "appearance": "light"}')
        self.write(APP + "/shared.json", '{"frame.welcomed": "done", "dactyl.news.offer": false}')
        self.write(APP + "/dactyl/telemetry.json", '{"share": false, "chosen": true}')
        for name in ("rex", "dactyl"):
            os.symlink("/tmp/dactyl/compat/rex-cli/dactyl", HOME + "/.local/bin/" + name)
        os.symlink("/tmp/bin/dactyl-core", HOME + "/.local/bin/dcore")
        for p in self.plugin.get("programs", []):
            os.symlink(os.path.join("/tmp/programs", p["name"], p["run"]), HOME + "/.local/bin/" + p["name"])
        for name in ("banana", "cherry"):
            self.write("%s/%s/notes.txt" % (WORK, name), name + "\n")
        self.write(REPO + "/README.md", "# orchard\n\nA made-up list of trees.\n")
        self.write(REPO + "/trees.txt", "apple\npear\nplum\n")
        for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "plant"], ["branch", "medlar"], ["worktree", "add", "-q", "-b", "quince", WORK + "/orchard.quince"]):
            self.ok("git", "-C", REPO, *args)
        self.write(REPO + "/trees.txt", "apple\npear\nplum\nwalnut\n")

    def config(self, text):
        self.write(CONFIG + "/init.lua", text)

    def install(self, *path, to):
        """a plugin's files beside init.lua, as its readme says"""
        source = os.path.join("/tmp/plugin", *path)
        target = os.path.join(CONFIG, to)
        if os.path.isdir(source):
            shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
        else:
            shutil.copy(source, target)

    # the window

    def open_window(self):
        with open(W + "/display", "w") as shown:
            subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1400x900x24", "-nolisten", "tcp"], stdout=shown, stderr=subprocess.DEVNULL, env=self.env)
        self.until(lambda: os.path.getsize(W + "/display"), 10, "Xvfb did not start")
        time.sleep(0.2)
        with open(W + "/display") as f:
            self.display = ":" + f.read().strip()
        self.env["DISPLAY"] = self.display
        self.ok("bash", "/tmp/dactyl/clients/linux/setup/install.sh", "--home", APP, "--no-switch", timeout=60)
        self.ok("bash", "/tmp/dactyl/clients/linux/setup/run-dactyl.sh", timeout=90)
        self.until(lambda: str(self.status().get("layout", "")).startswith("dactyl"), 20, "the window did not open")
        self.run("herdr-app", "do", "space.new")
        self.until(lambda: self.status().get("focused_pane") is not None, 15, "the window has no terminal")
        time.sleep(2)
        self.windowed = True
        self.home = self.focused()
        self.enter("cd ~/work/orchard && clear")

    def status(self):
        p = self.run_quiet("herdr-app", "status")
        try:
            return json.loads(p)
        except ValueError:
            return {}

    def run_quiet(self, *argv):
        try:
            return subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout
        except subprocess.TimeoutExpired:
            return ""

    def until(self, check, seconds, why):
        end = time.time() + seconds
        while True:
            try:
                got = check()
            except (OSError, ValueError, KeyError, Failed):
                got = None
            if got:
                return got
            if time.time() > end:
                raise Failed(why() if callable(why) else why)
            time.sleep(0.25)

    def key(self, *keys):
        self.ok("xdotool", "key", "--delay", "60", *keys)

    def type(self, text):
        self.ok("xdotool", "type", "--delay", "25", text)

    def enter(self, text):
        self.type(text)
        self.key("Return")
        time.sleep(1)

    def shot(self, name="window"):
        if self.display:
            subprocess.run("xwd -root -silent | convert xwd:- %s/shots/%s.png" % (W, name), shell=True, env=self.env, timeout=30, stderr=subprocess.DEVNULL)

    def palette(self, title):
        """runs an action the way a person does: palette, its title, enter"""
        self.ok("herdr-app", "do", "mod.open", "--name", "dactyl-palette")
        time.sleep(1.5)
        self.type(re.sub(r"[^\x20-\x7e]", "", title))
        time.sleep(1.5)
        self.shot("palette")
        self.key("Return")
        time.sleep(2)

    # what is on screen, by rex's own names

    def blocks(self):
        return self.json_quiet("block", "ls", "--all")

    def sessions(self):
        return self.json_quiet("ls")

    def json_quiet(self, *argv):
        text = self.run_quiet("rex", *argv, "--json")
        need(text.strip(), "`rex %s --json` says nothing" % " ".join(argv))
        got = json.loads(text)
        return got if isinstance(got, list) else next((v for v in got.values() if isinstance(v, list)), [])

    def focused(self):
        """asked of the window: rex's own answer for it is one of the things under test"""
        pane = self.status().get("focused_pane")
        listed = json.loads(self.run_quiet("herdr-app", "ls") or "{}")
        for space in listed.get("spaces", []):
            for tab in space.get("tabs", []):
                for t in tab.get("terminals", []):
                    if t.get("pane") == pane:
                        return "block:" + t["terminal"]

    def drag(self, x, y, to):
        self.ok("xdotool", "mousemove", str(x), str(y), "mousedown", "1", "mousemove", str((x + to) // 2), str(y), "mousemove", str(to), str(y), "mouseup", "1")
        time.sleep(0.5)

    def capture(self, block):
        return clean(self.run_quiet("rex", "capture", "-b", block))

    # results

    def check(self, name, body):
        if name not in self.plugin["checks"]:
            return False
        try:
            detail = body() or ""
            ok = True
        except Failed as e:
            ok, detail = False, str(e)
        except Exception as e:
            ok, detail = False, "%s: %s" % (type(e).__name__, e)
        with open(W + "/checks.jsonl", "a") as f:
            f.write(json.dumps({"check": name, "ok": ok, "detail": detail}) + "\n")
        print("==", name, "pass" if ok else "FAIL", detail, flush=True)
        return ok


def main():
    with open(HERE + "/plugins.json") as f:
        plugin = next(p for p in json.load(f)["plugins"] if p["name"] == sys.argv[1])
    b = Bench(plugin)
    b.fixtures()
    if "--shell" in sys.argv:
        b.ok("dcore", "server", "status")
        if "--window" in sys.argv:
            b.open_window()
        return subprocess.run(["bash", "--norc"], env=b.env, cwd=HOME).returncode
    sys.path.insert(0, HERE)
    sys.modules["drive"] = sys.modules["__main__"]
    import cases
    cases.run(b)


if __name__ == "__main__":
    sys.exit(main())
