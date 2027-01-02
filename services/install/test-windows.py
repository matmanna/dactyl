#!/usr/bin/env python3
"""installs, updates and uninstalls Dactyl on Windows in a scratch profile from a local release folder,
with stand-ins for dactyl-core and the window app. --build <folder> only makes a release folder, on any system"""
import functools
import hashlib
import http.server
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
REAL = (HERE / "release-key.pub").read_text().split()[2]
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
# answers for dactyl-core, herdr-app and hc, by the name it is run as
STAND_IN = r"""
using System; using System.IO; using System.Reflection; using System.Threading;
class P {
  static int Main(string[] a) {
    string me = Assembly.GetExecutingAssembly().Location;
    string cmd = a.Length > 0 ? a[0] : "";
    if (cmd == "--version") { Console.WriteLine("@SAYS@"); return 0; }
    if (cmd == "wait") { Console.WriteLine("ready"); Thread.Sleep(120000); return 0; }
    if (cmd == "server") { Console.Error.WriteLine("no core running"); return 0; }
    if (cmd == "update") {
      File.AppendAllText(Path.GetDirectoryName(me) + "-updates", "x");
      string link = Path.Combine(Path.GetDirectoryName(me), "dcore.exe");
      bool linked = File.Exists(link);
      Swap(a[2], me);
      if (linked) Swap(a[2], link);
      return 0;
    }
    return 1;
  }
  // a running program can be moved but not replaced, so the real one leaves the old file under a name like this
  static void Swap(string from, string to) {
    File.Move(to, to + ".old-1-" + Guid.NewGuid().ToString("N"));
    File.Copy(from, to);
  }
}
"""
# Start-Process as it answers when ssh-keygen ends too early, or leaves no exit code
KEYGEN = """
param($mode)
$ErrorActionPreference = "Stop"
$signer = "x"
$tries = 0
function Fail($why) { throw $why }
function Start-Sleep { }
function Start-Process {
    $script:tries++
    if ($mode -eq "other") { throw (New-Object ArgumentException "another error") }
    if ($mode -eq "early" -or ($mode -eq "early twice" -and $script:tries -lt 3)) { throw (New-Object InvalidOperationException "it has exited") }
    if ($mode -eq "no code") { return @{ ExitCode = $null } }
    return @{ ExitCode = [int]($mode -eq "bad") }
}
@FUNCTION@
Assert-Signature "ssh-keygen.exe" $env:TEMP
Write-Host "verified, tries: $tries"
"""
passed = failed = 0


def eq(what, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print(f"FAIL: {what}: got {got!r}, want {want!r}", flush=True)


def has(what, text, want):
    # PowerShell wraps its error text
    eq(f"{what}: {want!r} in {text.strip()!r}", "".join(want.split()) in "".join(text.split()), True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Release:
    def __init__(self, root, url, compiled):
        self.site, self.work, self.url, self.compiled = root / "site/releases", root / "work", url, compiled
        self.work.mkdir(parents=True)
        self.key = self.work / "key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(self.key)], check=True)
        self.public = (self.work / "key.pub").read_text().split()[1]
        subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar.gz", "-o", str(self.work / "client.tar.gz"),
                        "HEAD", "clients/linux", "agents", "compat", "services/bridge/dactyl-mcp.py", "LICENSE"], check=True)

    def exe(self, says):
        path = self.work / (says.replace(" ", "-") + ".exe")
        if not path.exists():
            source = path.with_suffix(".cs")
            source.write_text(STAND_IN.replace("@SAYS@", says))
            if self.compiled:
                subprocess.run([CSC, "/nologo", f"/out:{path}", str(source)], check=True)
            else:
                shutil.copy(source, path)
        return path

    def script(self, name):
        text = (HERE / name).read_bytes()
        assert text.count(REAL.encode()) == (name != "uninstall.ps1"), f"{name} has the release key"
        (self.site / name).write_bytes(text.replace(REAL.encode(), self.public.encode()))

    def make(self, version, core, app):
        shutil.rmtree(self.site, ignore_errors=True)
        for folder in "core", "app", "client":
            (self.site / folder).mkdir(parents=True)
        # packed once: an archive holds the time it was made, and one version has one checksum
        packed = self.work / f"core-{core}.zip"
        if not packed.exists():
            with zipfile.ZipFile(packed, "w") as z:
                z.write(self.exe(f"dcore {core}"), "dactyl-core.exe")
                z.writestr("conpty/conpty.dll", "stand-in")
                z.writestr("conpty/x64/OpenConsole.exe", "stand-in")
                z.writestr("THIRD-PARTY-NOTICES/dactyl-core.txt", "stand-in")
                for notice in (REPO / "core/distribution/windows").iterdir():
                    z.write(notice, f"THIRD-PARTY-NOTICES/{notice.name}")
        shutil.copy(packed, self.site / "core/core.zip")
        packed = self.work / f"app-{app}.tar.gz"
        if not packed.exists():
            with tarfile.open(packed, "w:gz") as t:
                t.add(self.exe(f"herdr-app {app}"), "herdr-app/herdr-app.exe")
        shutil.copy(packed, self.site / "app/app.tar.gz")
        shutil.copy(self.exe("hc 1"), self.site / "app/hc.exe")
        shutil.copy(self.work / "client.tar.gz", self.site / "client/client.tar.gz")
        target = "windows-x86_64"
        entry = lambda path: {"url": f"{self.url}/{path}", "sha256": sha(self.site / path)}
        self.write("core/latest.json", {"version": core, "targets": {target: entry("core/core.zip")}})
        self.write("app/beta.json", {"version": app, "targets": {target: entry("app/app.tar.gz")}, "shims": {target: entry("app/hc.exe")}})
        self.write("client/beta.json", {"version": version, **entry("client/client.tar.gz")})
        shutil.copy(REPO / "core/distribution/install.ps1", self.site / "core/install.ps1")
        for name in "install.ps1", "update.ps1", "uninstall.ps1":
            self.script(name)
        self.sign()

    def write(self, path, data):
        (self.site / path).write_text(json.dumps(data))

    def sign(self):
        sums = self.site / "SHA256SUMS"
        for old in sums, self.site / "SHA256SUMS.sig":
            old.unlink(missing_ok=True)
        files = sorted(p for p in self.site.rglob("*") if p.is_file())
        sums.write_bytes("".join(f"{sha(p)}  {p.relative_to(self.site).as_posix()}\n" for p in files).encode())
        subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(self.key), "-n", "dactyl-release", str(sums)],
                       check=True, stderr=subprocess.DEVNULL)


class Site(http.server.SimpleHTTPRequestHandler):
    # {path: bytes}: answered once in place of the file
    lies = {}

    def do_GET(self):
        lie = self.lies.pop(self.path, None)
        if lie is None:
            return super().do_GET()
        self.send_response(200)
        self.send_header("content-length", str(len(lie)))
        self.end_headers()
        self.wfile.write(lie)

    def log_message(self, *args):
        pass


class Profile:
    def __init__(self, root, url):
        self.root, self.home = root, root / ".herdr-app-dactyl"
        self.share, self.core = root / "AppData/Local/Programs/dactyl", root / "AppData/Local/Programs/dactyl-core"
        temp, roaming = root / "AppData/Local/Temp", root / "AppData/Roaming"
        self.shortcut = roaming / "Microsoft/Windows/Start Menu/Programs/Dactyl.lnk"
        temp.mkdir(parents=True)
        self.shortcut.parent.mkdir(parents=True)
        self.elsewhere = root / "elsewhere"
        self.elsewhere.mkdir()
        drop = ("DC_", "HC_", "HERDR_", "DACTYL")
        # PSModulePath: this runs under PowerShell 7 in ci, and its modules do not load in 5.1
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop) and k.upper() != "PSMODULEPATH"}
        self.env.update(USERPROFILE=str(root), LOCALAPPDATA=str(root / "AppData/Local"), APPDATA=str(roaming), TEMP=str(temp),
                        TMP=str(temp), DACTYL_RELEASES_URL=url, DC_SESSION="windows-test")

    def run(self, *command, **env):
        done = subprocess.run([str(c) for c in command], env={**self.env, **env}, cwd=self.elsewhere, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        return done.returncode, done.stdout.decode(errors="replace")

    def script(self, path, *args, **env):
        return self.run(POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *args, **env)

    def dactyl(self, *args, **env):
        return self.run("cmd.exe", "/d", "/c", self.core / "dactyl.cmd", *args, **env)

    def read(self, name):
        return json.loads((self.home / name).read_text(encoding="utf-8"))

    def write(self, name, data):
        (self.home / name).write_text(json.dumps(data), encoding="utf-8")

    def version(self):
        return json.loads((self.share / "release.json").read_text())["version"]

    def updates(self):
        path = self.core.with_name(self.core.name + "-updates")
        return path.read_text() if path.exists() else ""

    def user_path(self):
        return self.run(POWERSHELL, "-NoProfile", "-Command", "[Environment]::GetEnvironmentVariable('Path', 'User')")[1].lower()

    def installed(self):
        """what a refused update must leave alone"""
        return self.version(), self.run(self.core / "dactyl-core.exe", "--version")[1].strip(), \
            self.run(self.share / "app/herdr-app.exe", "--version")[1].strip(), self.read("keys.json")


def merges(profile, d):
    """merge.ps1 and merge.py give the same files"""
    spec = importlib.util.spec_from_file_location("merge", REPO / "clients/linux/setup/merge.py")
    merge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(merge)
    client = REPO / "clients/linux"
    ours = json.loads((client / "keys.json").read_text())
    name, value = next((k, v) for k, v in ours["global"].items() if isinstance(v, str))
    layout = json.loads((client / "layout/dactyl.json").read_text())
    other = {"light": "mine", "dark": "mine-dark"}
    closing = lambda action: {f"layout:{n}": {"ctrl-shift-w": action} for n in ("dactyl", "dactyl-glass", "dactyl-frost")}
    homes = {
        "new": {},
        "no record": {"keys.json": {"global": {name: "mine", "alt-1": "space.select:1", "A": 1, "a": [1, [2], [], {}], "quote\"\\\n\u00eb'<": 0.25}}},
        "herdr's own": {"keys.json": {"global": {"ctrl-t": "tab.new"}}},
        "edited": {"keys.json": {"global": {name: "mine"}}, "dactyl/keys-shipped.json": {"global": {name: value, "ctrl-,": "gone"}},
                   "programs.json": {"programs": {"droid": {"name": "Mine"}, "own": {}}, "more": None},
                   "dactyl/programs-shipped.json": {"programs": {"droid": {"name": "Droid"}}},
                   "settings.json": {"telemetry": True, "list": ["x"]}, "layouts/dactyl.json": {**layout, "theme": other}},
        "old default": {"keys.json": {"global": {name: "old"}}, "dactyl/keys-shipped.json": {"global": {name: "old"}},
                        "layouts/.state/dactyl.json": {"theme": other}, "layouts/dactyl.json": {"theme": 1}},
        # ctrl-shift-w as it was, changed and removed, and each way a person can hold a press that a new default wants
        "close as it was": {"keys.json": closing("dactyl-topbar.close_tab")},
        "close as recorded": {"keys.json": closing("dactyl-topbar.close_tab"), "dactyl/keys-shipped.json": closing("dactyl-topbar.close_tab")},
        "close changed": {"keys.json": closing("tab.new"), "dactyl/keys-shipped.json": closing("dactyl-topbar.close_tab")},
        "close removed": {"keys.json": {}, "dactyl/keys-shipped.json": closing("dactyl-topbar.close_tab")},
        "own presses": {"keys.json": {"global": {"shift-ctrl-backspace": "tab.new", "ctrl-alt-t x": "tab.rename", "CTRL-ALT-end": None}},
                        "dactyl/keys-shipped.json": {"global": {"ctrl-alt-home": "tab.new"}}},
        "own layout press": {"keys.json": {"global": {"ctrl-R": "tab.rename"}, "layout:dactyl": {"ctrl-alt-home": "dactyl-topbar.close_tab"}}},
        "bad record": {"keys.json": {"global": {name: "mine"}}, "dactyl/keys-shipped.json": [1], "layouts/dactyl.json": []},
    }
    closes = {"close as it was": "dactyl-topbar.close", "close as recorded": "dactyl-topbar.close", "close changed": "tab.new", "close removed": None}
    def seed(case, files):
        for way in "py", "ps1":
            home = d / "merges" / case / way
            (home / "layouts/.state").mkdir(parents=True, exist_ok=True)
            (home / "dactyl").mkdir(exist_ok=True)
            for path, data in files.items():
                (home / path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def run(case):
        """both merges over their own copy of a home: what each left, and what merge.ps1 said"""
        found = []
        for way in "py", "ps1":
            home = d / "merges" / case / way
            if way == "py":
                merge.layouts(str(client / "layout"), str(home / "layouts"))
                merge.main(str(client), str(home), False)
            else:
                code, out = profile.script(client / "setup/merge.ps1", client, home)
                eq(f"merge.ps1 runs ({case}): {out}", code, 0)
            found.append({p.relative_to(home).as_posix(): json.loads(p.read_text(encoding="utf-8")) for p in home.rglob("*.json")
                          if p.name != "keys-preset.json" or case not in broken})
        eq(f"merge.ps1 does what merge.py does ({case})", found[1], found[0])
        return found, out

    broken = {"record not json": "{ not json", "record a list": "[1]", "record of another preset": '{"preset": "nope"}',
              "record with no name": '{"preset": null}', "record with a list for a name": '{"preset": ["tmux"]}'}
    for case, files in homes.items():
        seed(case, files)
        found, _ = run(case)
        kept = {scope: found[1]["keys.json"].get(scope, {}) for scope in ("global", "terminal", "layout:dactyl")}
        if case in closes:
            eq(f"ctrl-shift-w ({case})", kept["layout:dactyl"].get("ctrl-shift-w"), closes[case])
        if case == "own presses":
            eq("no new key over a person's own", [k for k in ("ctrl-shift-backspace", "ctrl-alt-home", "ctrl-alt-end") if k in kept["terminal"]]
               + [k for k in ("ctrl-alt-t",) if k in kept["global"]], [])
        if case == "own layout press":
            eq("nor over one in another spelling, or in a layout", ["ctrl-shift-r" in kept["global"], "ctrl-alt-home" in kept["terminal"]], [False, False])
    presets = json.loads((client / "key-presets.json").read_text(encoding="utf-8"))
    for name in "tmux", "herdr", "rex":
        case = f"preset {name}"
        adds = presets[name]["keys"].get("windows", presets[name]["keys"].get("all"))
        seed(case, {"dactyl/keys-preset.json": {"preset": name, "own": {"set": {}, "removed": []}}})
        found, _ = run(case)
        keys = found[1]["keys.json"]
        every = [(scope, key) for scope, binds in adds.items() for key in binds]
        eq(f"{case}: its keys are written", [k for s, k in every if keys.get(s, {}).get(k) != adds[s][k]], [])
        eq(f"{case}: and recorded", sorted(found[1]["dactyl/keys-preset.json"]["keys"]), sorted(k for _, k in every))
        (scope, changed), (other, removed) = every[:2]
        keys[scope][changed] = "tab.rename"
        del keys[other][removed]
        seed(case, {"keys.json": keys})
        found, _ = run(case)
        eq(f"{case}: an update changes no key", found[1]["keys.json"], keys)
        record = found[1]["dactyl/keys-preset.json"]
        eq(f"{case}: and keeps the preset", record["preset"], name)
        eq(f"{case}: reset still goes to its key", found[1]["dactyl/keys-default.json"][scope][changed], adds[scope][changed])

    for case, text in broken.items():
        seed(case, {"keys.json": {"global": {name: "mine"}}})
        before = {}
        for way in "py", "ps1":
            home = d / "merges" / case / way
            (home / "dactyl/keys-preset.json").write_text(text)
            before[way] = (home / "keys.json").read_bytes()
        _, out = run(case)
        has(f"{case} is said", out, "could not read the shortcut preset")
        for way in "py", "ps1":
            home = d / "merges" / case / way
            eq(f"{case}, {way}: keys.json is left as it was", (home / "keys.json").read_bytes(), before[way])
            eq(f"{case}, {way}: so is the record", (home / "dactyl/keys-preset.json").read_text(), text)
            eq(f"{case}, {way}: no shortcuts are recorded",
               [n for n in ("keys-shipped.json", "keys-default.json") if (home / "dactyl" / n).exists()], [])

    home = d / "merges/broken"
    home.mkdir()
    (home / "keys.json").write_text("{ not json")
    code, out = profile.script(client / "setup/merge.ps1", client, home)
    eq("a keys file that is not json stops it", code, 1)
    has("and it names the file", out, "is not valid json")
    eq("and leaves the file", (home / "keys.json").read_text(), "{ not json")


def refused(p, what, want, command=None):
    before = p.installed()
    code, out = (command or p.dactyl)(*([] if command else ["update"]))
    eq(f"{what} fails", code, 1)
    has(what, out, want)
    eq(f"{what} changes nothing", p.installed(), before)


def shared(release, d, url):
    """dactyl-core installed into a folder that holds other programs"""
    release.make("0.1.0", "0.1.2", "0.1.2")
    p = Profile(d / "shared", url)
    p.core = p.root / "bin"
    others = {"tool.exe": "a", "conpty/other.dll": "b", "THIRD-PARTY-NOTICES/other.txt": "c", "dactyl-core.exe.old": "d"}
    for name, text in others.items():
        (p.core / name).parent.mkdir(parents=True, exist_ok=True)
        (p.core / name).write_text(text)
    files = lambda: {f.relative_to(p.core).as_posix(): f.read_text() for f in p.core.rglob("*") if f.is_file()}
    code, out = p.script(release.site / "install.ps1", DC_INSTALL_DIR=str(p.core))
    eq(f"install into a shared folder: {out if code else ''}", code, 0)
    if code:
        return
    release.make("0.1.1", "0.1.3", "0.1.2")
    code, out = p.dactyl("update")
    eq(f"and update there: {out if code else ''}", (code, p.installed()[1]), (0, "dcore 0.1.3"))

    code, out = p.script(p.share / "uninstall.ps1", "-All")
    has("uninstall -All asks, and names dactyl-core's folder", out, f"dactyl-core's own files in {p.core}")
    has("and the settings", out, str(p.home))
    eq("and removes nothing without an answer", (code, p.version(), p.installed()[1]), (0, "0.1.1", "dcore 0.1.3"))
    code, out = p.script(p.share / "uninstall.ps1", "-All", "-Yes")
    eq(f"uninstall -All from a shared folder: {out if code else ''}", code, 0)
    eq("it removes only the files the installer wrote", files(), others)
    has("and says the folder stays", out, f"left {p.core}")
    eq("which stays on PATH", str(p.core).lower() in p.user_path(), True)
    eq("the rest is gone", (p.share.exists(), p.home.exists()), (False, False))
    for name in others:
        (p.core / name).unlink()
    code, out = p.script(release.site / "uninstall.ps1", "-All", "-Yes", DC_INSTALL_DIR=str(p.core))
    eq(f"with no other files the folder goes, and its PATH entry: {out if code else ''}",
       (code, p.core.exists(), str(p.core).lower() in p.user_path()), (0, False, False))


def two_steps(release, d, url):
    """uninstall, then uninstall -All or a new install, with dactyl-core in a folder of the person's choice"""
    p = Profile(d / "two steps", url)
    usual, p.core = p.core, p.root / "my core"
    custom = {"DC_INSTALL_DIR": str(p.core)}
    record = lambda: json.loads((p.share / "release.json").read_text())
    on_path = lambda folder: str(folder).lower() in p.user_path()

    def plain(what):
        code, out = p.script(release.site / "uninstall.ps1")
        eq(f"{what}: {out if code else ''}", code, 0)
        eq(f"{what} leaves only the record of the folder", ([f.name for f in p.share.iterdir()], record()),
           (["release.json"], {"core_dir": str(p.core)}))
        eq(f"{what} leaves the core and the settings", ((p.core / "dactyl-core.exe").exists(), p.home.exists()), (True, True))

    release.make("0.1.1", "0.1.2", "0.1.2")
    code, out = p.script(release.site / "install.ps1", **custom)
    eq(f"install into a chosen folder: {out if code else ''}", code, 0)
    if code:
        return
    plain("uninstall")
    plain("a second uninstall")

    # an older release: only a fresh install takes it
    release.make("0.1.0", "0.1.2", "0.1.2")
    code, out = p.script(release.site / "install.ps1", **custom)
    eq(f"an install after uninstall: {out if code else ''}", (code, p.version(), record().get("core_dir")), (0, "0.1.0", str(p.core)))
    has("counts as a first one", out, "installed. open Dactyl from the Start menu")
    eq("and its dactyl command runs", p.dactyl("update", "--installed"), (0, "0.1.0\r\n"))

    plain("uninstall after that")
    code, out = p.script(release.site / "uninstall.ps1", "-All", "-Yes")
    eq(f"a later uninstall -All: {out if code else ''}", code, 0)
    eq("it finds the folder and leaves nothing", (p.core.exists(), p.share.exists(), p.home.exists(), on_path(p.core)),
       (False, False, False, False))

    eq("install into the folder again", p.script(release.site / "install.ps1", **custom)[0], 0)
    plain("uninstall once more")
    code, out = p.script(release.site / "install.ps1")
    eq(f"an install with no folder chosen uses the usual one: {out if code else ''}",
       (code, (usual / "dactyl-core.exe").exists(), "core_dir" in record()), (0, True, False))
    for folder, env in (usual, {}), (p.core, custom):
        code, out = p.script(release.site / "uninstall.ps1", "-All", "-Yes", **env)
        eq(f"uninstall -All from {folder.name}: {out if code else ''}", (code, folder.exists(), p.share.exists(), on_path(folder)),
           (0, False, False, False))


def signature(p, d):
    """only an exit code of 0 counts as a good signature"""
    for name in "install.ps1", "update.ps1":
        function = re.search(r"^function Assert-Signature\(.*?^}$", (HERE / name).read_text(), re.S | re.M).group()
        script = d / f"signature-{name}"
        script.write_text(KEYGEN.replace("@FUNCTION@", function))
        for mode, code, want in (("good", 0, "verified, tries: 1"), ("early twice", 0, "verified, tries: 3"), ("bad", 1, "does not verify"),
                                 ("early", 1, "could not be checked. nothing was changed. it has exited"), ("no code", 1, "left no exit code"),
                                 ("other", 1, "another error")):
            got, out = p.script(script, mode)
            eq(f"{name}, ssh-keygen: {mode}", got, code)
            has(f"{name}, ssh-keygen: {mode}", out, want)
            eq(f"{name}, ssh-keygen: {mode}: verified", "verified," in out, code == 0)


def main(d):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Site, directory=str(d / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/releases"
    release = Release(d, url, True)
    p = Profile(d / "A Person", url)
    install = lambda: p.script(release.site / "install.ps1")
    signature(p, d)

    release.make("0.1.0-beta.9", "0.1.1", "0.1.1")
    with open(release.site / "SHA256SUMS", "ab") as f:
        f.write(b"x\n")
    code, out = install()
    eq("a first install with a bad signature fails", code, 1)
    has("a first install with a bad signature", out, "signature does not verify")
    eq("and installs nothing", (p.share.exists(), p.core.exists(), p.home.exists()), (False, False, False))
    release.sign()
    code, out = install()
    eq("install finishes", code, 0)
    if code:
        sys.exit(out)
    has("install says how to update", out, "dactyl update")
    eq("the version is recorded", p.version(), "0.1.0-beta.9")
    eq("the shortcut is there", p.shortcut.exists(), True)
    eq("the mod that gives the window its name is there",
       (p.home / "mods/dactyl-topbar/names.js").read_bytes(), (REPO / "clients/linux/mods/dactyl-topbar/names.js").read_bytes())
    eq("and the window app is the file its maker signed", sha(p.share / "app/herdr-app.exe"), sha(release.exe("herdr-app 0.1.1")))
    eq("--installed", p.dactyl("update", "--installed"), (0, "0.1.0-beta.9\r\n"))
    has("nothing newer", p.dactyl("update")[1], "is the latest")
    eq("update.ps1 itself fails on an unknown option", p.script(p.share / "update.ps1", "--chekc")[0], 1)
    eq("an unknown option fails", p.dactyl("update", "--chekc")[0], 1)
    eq("other commands are refused", p.dactyl("panes")[0], 2)

    keys, programs, settings, layout = (p.read(n) for n in ("keys.json", "programs.json", "settings.json", "layouts/dactyl.json"))
    changed, removed = [k for k, v in keys["global"].items() if isinstance(v, str)][:2]
    theme = {"light": "mine", "dark": "mine-dark"}
    keys["global"][changed] = "mine"
    keys["global"]["ctrl-alt-shift-f9"] = "own"
    del keys["global"][removed]
    programs["programs"]["droid"]["name"] = "Mine"
    settings["telemetry"] = True
    for name, data in ("keys.json", keys), ("programs.json", programs), ("settings.json", settings), ("layouts/dactyl.json", {**layout, "theme": theme}):
        p.write(name, data)
    own = {"mods/own/main.js": "// own\n", "themes/own.json": "{}", "layouts/own.json": "{}", "dactyl/sequences.json": "[]"}
    for name, text in own.items():
        (p.home / name).parent.mkdir(exist_ok=True)
        (p.home / name).write_text(text)

    # a number is compared as one: beta.10 follows beta.9
    release.make("0.1.0-beta.10", "0.1.2", "0.1.2")
    before = p.installed()
    has("--check finds it", p.dactyl("update", "--check")[1], "0.1.0-beta.10 is available")
    code, out = p.dactyl("update", "--check", "--json")
    eq("--check --json", json.loads(out), {"kind": "release", "installed": "0.1.0-beta.9", "latest": "0.1.0-beta.10", "available": True})
    eq("--check changes nothing", p.installed(), before)

    with open(release.site / "SHA256SUMS", "ab") as f:
        f.write(b"x\n")
    refused(p, "a bad signature", "signature does not verify")
    release.sign()
    (release.site / "SHA256SUMS.sig").unlink()
    refused(p, "a release with no signature", "cannot download")
    release.sign()
    with open(release.site / "install.ps1", "ab") as f:
        f.write(b"\n")
    refused(p, "a changed installer", "install.ps1 does not match")
    release.make("0.1.0-beta.10", "0.1.2", "0.1.2")
    with open(release.site / "client/beta.json", "ab") as f:
        f.write(b"\n")
    refused(p, "a changed release file", "client/beta.json does not match")
    refused(p, "a changed release file in the installer", "client/beta.json does not match", install)
    for path in "client/client.tar.gz", "app/app.tar.gz":
        release.make("0.1.0-beta.10", "0.1.2", "0.1.2")
        with open(release.site / path, "ab") as f:
            f.write(b"x")
        refused(p, f"a changed {path}", "does not match its checksum")
    release.make("0.1.0-beta.8", "0.1.1", "0.1.1")
    has("never to an older version", p.dactyl("update")[1], "0.1.0-beta.9 is the latest")
    refused(p, "an older release in the installer", "0.1.0-beta.8, which is older. nothing was changed", install)
    Site.lies["/releases/client/beta.json"] = b'{"version": "9.9.9", "url": "x", "sha256": "x"}'
    refused(p, "a replayed older release", "the signed release is 0.1.0-beta.8, older")

    release.make("0.1.0-beta.10", "0.1.2", "0.1.2")
    window = subprocess.Popen([str(p.share / "app/herdr-app.exe"), "wait"], stdout=subprocess.PIPE)
    try:
        window.stdout.readline()
        refused(p, "an update with the window open", "the Dactyl window is open")
    finally:
        window.kill()
        window.wait()

    code, out = p.dactyl("update")
    eq(f"update finishes: {out}", code, 0)
    has("update says so", out, "updated from 0.1.0-beta.9")
    eq("everything is new", p.installed()[:3], ("0.1.0-beta.10", "dcore 0.1.2", "herdr-app 0.1.2"))
    eq("the core went through its own updater, once", p.updates(), "x")
    eq("changed, added and removed shortcuts are kept", p.read("keys.json"), keys)
    eq("a changed program is kept", p.read("programs.json"), programs)
    eq("a changed setting is kept", p.read("settings.json"), settings)
    eq("the picked theme is kept", p.read("layouts/dactyl.json"), {**layout, "theme": theme})
    eq("the person's own files are kept", {n: (p.home / n).read_text() for n in own}, own)

    record = lambda: {k: v for k, v in json.loads((p.share / "release.json").read_text()).items() if k.endswith("sha256")}
    before = record()
    release.make("0.1.0", "0.1.2", "0.1.2")
    code, out = p.dactyl("update")
    eq("the same core and window app keep their recorded checksums", record(), before)
    has("a final release follows a beta", out, "updated from 0.1.0-beta.10")
    eq("an unchanged core is left alone", p.updates(), "x")
    eq("an unchanged window app is not downloaded", "downloading the window app" in out, False)

    release.make("0.1.0-beta.10", "0.1.1", "0.1.1")
    code, out = p.script(release.site / "install.ps1", DACTYL_ALLOW_OLDER="1")
    eq(f"an older release installs when it is allowed: {out if code else ''}", code, 0)
    eq("with its window app, and the newer core is kept", p.installed()[:3], ("0.1.0-beta.10", "dcore 0.1.2", "herdr-app 0.1.1"))
    has("and says so", out, "kept dcore 0.1.2")
    release.make("0.1.0", "0.1.2", "0.1.2")
    code, out = install()
    eq(f"a newer release installs without the variable: {out if code else ''}", (code, p.version()), (0, "0.1.0"))
    eq("the same version installs again", (install()[0], p.version()), (0, "0.1.0"))
    (p.share / "release.json").write_text('{"version": "local"}')
    eq("a record with no usable version does not stop an install", (install()[0], p.version()), (0, "0.1.0"))

    merges(p, d)

    code, out = p.script(p.share / "uninstall.ps1")
    eq(f"uninstall finishes: {out}", code, 0)
    eq("uninstall leaves the core and the settings", (p.share.exists(), p.shortcut.exists(), (p.core / "dactyl.cmd").exists(),
       (p.core / "dactyl-core.exe").exists(), p.home.exists()), (False, False, False, True, True))
    code, out = p.script(release.site / "uninstall.ps1", "-All", "-Yes")
    eq(f"uninstall -All finishes: {out}", code, 0)
    eq("uninstall -All leaves nothing", (p.core.exists(), p.home.exists()), (False, False))
    eq("and takes the core off PATH", str(p.core).lower() in p.user_path(), False)
    shared(release, d, url)
    two_steps(release, d, url)
    release.make("0.1.0", "0.1.2", "0.1.2")

    p = Profile(d / "Zo\u00eb", url)
    code, out = p.script(release.site / "install.ps1")
    eq(f"install into a profile with a letter outside ascii: {out if code else ''}", code, 0)
    if not code:
        eq("and its dactyl command runs", p.dactyl("update", "--installed"), (0, "0.1.0\r\n"))
        code, out = p.script(p.share / "uninstall.ps1", "-All", "-Yes")
        eq(f"and it uninstalls: {out if code else ''}", (code, p.share.exists(), p.home.exists()), (0, False, False))

    server.shutdown()
    print(f"passed {passed}, failed {failed}")
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["--build"]:
        Release(pathlib.Path(sys.argv[2]).resolve(), "http://127.0.0.1:1/releases", False).make("0.1.0", "0.1.1", "0.1.1")
        sys.exit()
    # not the temp folder by its short name: a running program is found by its full path
    folder = pathlib.Path(tempfile.mkdtemp()).resolve()
    try:
        code = main(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    sys.exit(1 if code else 0)
