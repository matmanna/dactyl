#!/usr/bin/env python3
"""installs, runs, updates and removes the real Dactyl on Windows, in scratch profiles
  test-windows-real.py <releases> <releases of the version before> <out> [published | core | resume | window | setup | update]...
both release folders come from build-dist.sh with RELEASES_URL=http://127.0.0.1:8737/releases. out gets pictures and logs.
for a machine that is thrown away afterwards: it changes the PATH of the account it runs as"""
import contextlib
import ctypes
import functools
import http.server
import importlib.util
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("standins", HERE / "test-windows.py")
standins = importlib.util.module_from_spec(spec)
spec.loader.exec_module(standins)
POWERSHELL, REPO, sha = standins.POWERSHELL, standins.REPO, standins.sha
PORT = 8737
URL = f"http://127.0.0.1:{PORT}/releases"
# reports the command that brings it back (OSC 7577), then goes on running
RESUME = r"""
param($say)
$words = "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "again"
$words = ($words | ForEach-Object { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_)) }) -join ","
$body = "pid=${PID}:time=$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()):argv=$words"
$sum = [Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes("${body}:$env:OSC7577_TOKEN"))
$mac = -join ($sum | ForEach-Object { $_.ToString("x2") })
[Console]::Write("$([char]27)]7577;${body}:mac=$mac$([char]7)")
"$say-" + (6 * 7)
Start-Sleep 600
"""
# fills its terminal with one color, so a drawn terminal can be told from a blank window
PAINT = '$e = [char]27; while ($true) { [Console]::Write("${e}[48;2;255;0;170m${e}[2J${e}[H"); Start-Sleep 1 }\n'
# a view in the window takes no typed text from outside and tells nobody what it shows. this goes into the scratch copy of
# one: it types what try.json has, writes the rows to tried.json, and then chooses one of them or deletes it
TRIED = r"""
import * as herdr from "herdr";
import { openOutside } from "./dactyl-desktop.js";
async function tried(view, cx) {
  const ask = JSON.parse((await herdr.readTextFile(`${herdr.appHome()}/try.json`)) ?? "{}");
  const out = { ready: Date.now() - view.began, state: view.state ?? "" };
  if (ask.query) {
    const began = Date.now();
    view.input.set_value(ask.query);
    view.query = ask.query;
    view.list?.(cx);
    while (view.typed?.() && !view.listed.has(view.typed().dir)) await cx.sleep(5);
    out.listed = Date.now() - began;
  }
  if (ask.open) {
    out.asked = Date.now();
    out.code = (await openOutside(ask.open)).code;
    out.answered = Date.now() - out.asked;
  }
  const open = { has: (path) => view.sessions(path).length > 0 };
  out.rows = view.rows().map((r) => (r.e ? r.e.title : `${r.title}: ${view.detail(r, open)}`));
  cx.notify();
  await herdr.writeTextFile(`${herdr.appHome()}/tried.json`, JSON.stringify(out), null);
  const at = out.rows.indexOf(ask.enter ?? ask.remove);
  if (at < 0) return;
  if (ask.enter) return view.runAt(at, cx);
  for (const _press of [1, 2]) {
    view.remove(at, cx);
    while (view.busy) await cx.sleep(50);
    // an answer this soon after the question counts for nothing
    await cx.sleep(700);
  }
  await herdr.writeTextFile(`${herdr.appHome()}/removed.json`, JSON.stringify([view.problem, ...view.rows().map((r) => r.title)]), null);
}
"""
# leaves a file beside itself that says it ran
PLANTED = r"""
using System.IO; using System.Reflection;
class P { static void Main() { string me = Assembly.GetExecutingAssembly().Location; File.WriteAllText(Path.Combine(Path.GetDirectoryName(me), "ran-" + Path.GetFileName(me) + ".txt"), ""); } }
"""
# the folders explorer has open, and what is selected in them
OPEN = r"""
$ErrorActionPreference = 'SilentlyContinue'
$open = @((New-Object -ComObject Shell.Application).Windows() | Where-Object { $_.Document.Folder })
ConvertTo-Json -Compress @{ open = @($open | ForEach-Object { @{ folder = $_.Document.Folder.Self.Path; selected = @($_.Document.SelectedItems() | ForEach-Object { $_.Path }) } }) } -Depth 5
if ($env:CLOSE_THEM) { $open | ForEach-Object { $_.Quit() } }
exit 0
"""
# whether windows has its animation effects on, asked of windows and not of the registry
MOTION = r"""
Add-Type 'using System; using System.Runtime.InteropServices; public static class Motion {
  [DllImport("user32.dll")] public static extern bool SystemParametersInfo(uint what, uint a, out bool on, uint b);
}'
$on = $false
[Motion]::SystemParametersInfo(0x1042, 0, [ref]$on, 0) | Out-Null
"$on $((Get-ItemProperty 'HKCU:\Control Panel\Desktop').UserPreferencesMask[4] -band 2)"
"""
# picture.ps1 <screen | window | file> <png> [process id]: takes a picture, or reads one, and measures it
PICTURE = r"""
param($what, $png, [int]$id)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type 'using System; using System.Runtime.InteropServices; public static class Native {
  [StructLayout(LayoutKind.Sequential)] public struct Rect { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr w, out Rect r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, uint flags);
}'
[Native]::SetProcessDPIAware() | Out-Null
if ($what -eq "file") {
    $bmp = New-Object Drawing.Bitmap $png
} elseif ($what -eq "screen") {
    $s = [Windows.Forms.SystemInformation]::VirtualScreen
    $bmp = New-Object Drawing.Bitmap $s.Width, $s.Height
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($s.Left, $s.Top, 0, 0, $bmp.Size)
    $g.Dispose()
} else {
    $w = (Get-Process -Id $id).MainWindowHandle
    if ($w -eq [IntPtr]::Zero) { throw "process $id shows no window" }
    $r = New-Object Native+Rect
    [Native]::GetWindowRect($w, [ref]$r) | Out-Null
    $bmp = New-Object Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $dc = $g.GetHdc()
    # 2 is PW_RENDERFULLCONTENT: without it a window drawn by direct3d comes out black
    $drawn = [Native]::PrintWindow($w, $dc, 2)
    $g.ReleaseHdc($dc)
    $g.Dispose()
    if (-not $drawn) { throw "PrintWindow failed" }
}
if ($what -ne "file") { $bmp.Save($png, [Drawing.Imaging.ImageFormat]::Png) }
$pink = 0; $light = 0; $seen = 0; $colors = @{}
foreach ($i in 0..119) {
    foreach ($j in 0..79) {
        $c = $bmp.GetPixel([int][Math]::Floor($i * $bmp.Width / 120), [int][Math]::Floor($j * $bmp.Height / 80))
        $seen++
        $colors[$c.ToArgb()] = 1
        $light += ($c.R + $c.G + $c.B) / 3
        if ($c.R -gt 180 -and $c.G -lt 90 -and $c.B -gt 100 -and $c.B -lt 220) { $pink++ }
    }
}
[Console]::Out.WriteLine((@{ width = $bmp.Width; height = $bmp.Height; pink = [int](100 * $pink / $seen); light = [int]($light / $seen); colors = $colors.Count } | ConvertTo-Json -Compress))
$bmp.Dispose()
"""
MACHINE = r"""
$ErrorActionPreference = "Continue"
$os = Get-CimInstance Win32_OperatingSystem
"$($os.Caption) $($os.Version), $([Environment]::ProcessorCount) processors"
"session $((Get-Process -Id $PID).SessionId), interactive: $([Environment]::UserInteractive), user: $env:USERNAME"
Get-CimInstance Win32_VideoController | ForEach-Object { "display adapter: $($_.Name), driver $($_.DriverVersion), $($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)" }
"d3d11.dll: $(Test-Path $env:SystemRoot\System32\d3d11.dll), warp (d3d10warp.dll): $(Test-Path $env:SystemRoot\System32\d3d10warp.dll)"
"""
passed, failed, notes = [], [], []


def check(what, ok, detail=""):
    (passed if ok else failed).append(what)
    print(f"ok    {what}" if ok else f"FAIL  {what}: {str(detail)[-3000:]}", flush=True)
    return ok


def note(text):
    notes.append(text)
    print(f"note  {text}", flush=True)


def until(ask, seconds=30, every=0.5):
    """the first answer that counts as true, or the last one"""
    end = time.monotonic() + seconds
    while True:
        answer = ask()
        if answer or time.monotonic() > end:
            return answer
        time.sleep(every)


def first_json(text):
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


class Host(standins.Release):
    """serves a release folder, signed with a key made here. the scripts in it get that key in place of the release key"""

    def __init__(self, folder):
        self.site, self.key = folder / "site/releases", folder / "key"
        self.site.mkdir(parents=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(self.key)], check=True, timeout=60)
        self.public = (folder / "key.pub").read_text().split()[1]
        handler = functools.partial(standins.Site, directory=str(folder / "site"))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, dist):
        shutil.rmtree(self.site)
        shutil.copytree(dist, self.site)
        for name in "install.ps1", "update.ps1":
            text = (self.site / name).read_bytes()
            assert text.count(standins.REAL.encode()) == 1, f"{name} has the release key once"
            (self.site / name).write_bytes(text.replace(standins.REAL.encode(), self.public.encode()))
        self.sign()
        return json.loads((self.site / "client/beta.json").read_text())["version"]


class Person(standins.Profile):
    """a scratch profile, and Dactyl in it as its person uses it"""

    def __init__(self, folder, out):
        # a space in the name, as many profiles have
        super().__init__(folder / "A Person", URL)
        self.folder, self.out, self.runs, self.programs = folder, out, 0, set()
        self.env.pop("DC_SESSION")
        self.env.update(HERDR_APP_LOG="info", DO_NOT_TRACK="1")
        (folder / "said").mkdir()
        (folder / "paint.ps1").write_text(PAINT)
        (folder / "picture.ps1").write_text(PICTURE)
        (folder / "resume.ps1").write_text(RESUME)
        self.log = self.home / "app.log"
        self.project = self.root / "dactyl"

    def run(self, *command, seconds=240, **env):
        # into a file: a program left running would keep a pipe open, and reading it would never end
        self.runs += 1
        said = self.folder / f"said/{self.runs}.txt"
        with open(said, "wb") as f:
            child = subprocess.Popen([str(c) for c in command], env={**self.env, **env}, cwd=self.elsewhere,
                                     stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
            try:
                code = child.wait(seconds)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(30)
                code = None
        text = said.read_bytes().decode(errors="replace")
        if code is None:
            raise TimeoutError(f"{' '.join(str(c) for c in command)[-300:]} did not end in {seconds} s. it said: {text[-1500:]}")
        return code, text

    def powershell(self, text, seconds=60, **env):
        code, said = self.run(POWERSHELL, "-NoProfile", "-Command", "try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }; " + text, seconds=seconds, **env)
        if code:
            raise RuntimeError(f"powershell: exit {code}: {said}")
        return said

    def install(self, script):
        """as `irm <url> | iex` does it"""
        code, said = self.run(POWERSHELL, "-NoProfile", "-Command", f"[IO.File]::ReadAllText('{script}') | iex")
        print(said, flush=True)
        if not check("the installer finishes", code == 0, f"exit {code}"):
            raise RuntimeError("nothing to go on with")

    def dcore(self, *args, seconds=60):
        code, said = self.run(self.core / "dactyl-core.exe", *args, seconds=seconds)
        if code:
            raise RuntimeError(f"dactyl-core {' '.join(map(str, args))}: exit {code}: {said}")
        return said

    def ask(self, *args):
        return first_json(self.dcore(*args))

    def holder(self):
        """the process that keeps the terminals"""
        return self.ask("server", "status")["holder"]["pid"]

    def marker(self):
        """a terminal whose program worked out the text on its screen and goes on running"""
        address = self.ask("run", "--bg", "powershell", "-NoProfile", "-Command", "'marker-' + (6 * 7); Start-Sleep 600")["address"]
        return address, until(lambda: self.has_marker(address))

    def has_marker(self, address):
        return "marker-42" in self.dcore("read", address)

    def state(self, address):
        return self.ask("get", address)["state"]

    def app(self, *args, seconds=45):
        return self.run(self.share / "app/herdr-app.exe", *args, seconds=seconds, HERDR_APP_HOME=str(self.home))

    def do(self, *args):
        code, said = self.app("do", *args)
        if code:
            raise RuntimeError(f"herdr-app do {' '.join(args)}: exit {code}: {said}")

    def tries(self, command, **ask):
        """opens a view that TRIED is in, and gives what it showed"""
        tried = self.home / "tried.json"
        tried.unlink(missing_ok=True)
        (self.home / "try.json").write_text(json.dumps(ask), encoding="utf-8")
        self.do(command)
        if not until(lambda: tried.exists() and tried.stat().st_size, 30):
            raise RuntimeError(f"{command} showed nothing: {self.status()}")
        time.sleep(1)
        got = json.loads(tried.read_text(encoding="utf-8"))
        print(f"      {command} {ask}: {json.dumps({**got, 'rows': got['rows'][:12]})}", flush=True)
        return got

    def where(self, terminal):
        """the name of the folder a terminal's shell is in"""
        self.dcore("send", terminal, "Clear-Host; 'now in <' + (Split-Path -Leaf (Get-Location)) + '>'")
        found = until(lambda: re.search(r"^now in <(.*)>", self.dcore("read", terminal), re.M), 20)
        return found and found[1]

    def status(self):
        code, said = self.app("status")
        return first_json(said) if code == 0 else None

    def focused(self):
        """the address of the terminal in the pane that has the focus"""
        pane = (self.status() or {}).get("focused_pane")
        spaces = first_json(self.app("ls")[1]).get("spaces", []) if pane else []
        return next((x["terminal"] for s in spaces for tab in s["tabs"] for x in tab["terminals"] if x["pane"] == pane), None)

    def processes(self):
        """what runs from the scratch folder or was started with a path in it"""
        text = self.powershell("ConvertTo-Json -Compress @(Get-CimInstance Win32_Process | Select-Object ProcessId, Name, ExecutablePath, CommandLine)")
        found = json.loads(text)
        # 5.1 can wrap a list as {"value": [...], "Count": n}
        found = found["value"] if isinstance(found, dict) else found
        root = str(self.folder).lower()
        return [p for p in found if root in f"{p['ExecutablePath']} {p['CommandLine']}".lower()]

    def alive(self, ids):
        """the ones that run, each with its start time, since windows gives a number out again"""
        listed = ",".join(str(i) for i in ids)
        if not listed:
            return set()
        each = "ForEach-Object { [string]$_.Id + ' ' + $_.StartTime.Ticks }"
        return set(self.powershell(f"Get-Process -Id {listed} -ErrorAction SilentlyContinue | {each}; exit 0").splitlines())

    def in_terminals(self):
        """the programs of the terminals. a shell has no path of the scratch folder, so processes() misses it"""
        try:
            now = self.alive([t["pid"] for t in (self.ask("get", x["address"]) for x in self.ask("ls")["terminals"]) if t.get("pid")])
        except (RuntimeError, OSError, ValueError):
            now = set()
        self.programs |= now
        return now

    def windows(self):
        """the window itself has no arguments. the launcher's questions to it are the same program with some"""
        return [p["ProcessId"] for p in self.processes() if (p["CommandLine"] or "").lower().rstrip(' "').endswith("herdr-app.exe")]

    def launchers(self):
        return [p["ProcessId"] for p in self.processes() if p["Name"].lower() == "cmd.exe" and "dactyl-app.cmd" in (p["CommandLine"] or "")]

    def open_from_menu(self, **env):
        self.powershell(f"Start-Process -FilePath '{self.shortcut}'", **env)

    def minimized(self, process):
        handle = int(self.powershell(f"(Get-Process -Id {process}).MainWindowHandle.ToInt64()"))
        return not handle or bool(ctypes.windll.user32.IsIconic(ctypes.c_void_p(handle)))

    def said(self):
        """the lines of the window's log, without colors"""
        text = self.log.read_text(encoding="utf-8", errors="replace") if self.log.exists() else ""
        return re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines()

    def wait_open(self, seconds=60):
        return until(self.status, seconds)

    def quit(self):
        self.app("do", "app.quit")
        return until(lambda: not self.windows(), 30)

    def closes(self):
        """as quit(), and false when there was no window to close"""
        return bool(self.windows()) and self.quit()

    def picture(self, what, name, *more):
        code, said = self.script(self.folder / "picture.ps1", what, self.out / name, *more)
        if code:
            raise RuntimeError(f"no picture of the {what}: {said}")
        seen = first_json(said)
        print(f"      {name}: {seen}", flush=True)
        return seen

    def shot(self, name):
        code, said = self.app("shot", self.out / name)
        if code:
            raise RuntimeError(f"herdr-app shot: exit {code}: {said}")
        return self.picture("file", name)

    def dark(self):
        settings = self.home / "settings.json"
        data = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
        settings.write_text(json.dumps({**data, "appearance": "dark"}), encoding="utf-8")

    def stop(self, ids, force=True):
        for i in ids:
            subprocess.run(["taskkill", *(["/F"] if force else []), "/PID", str(i)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)

    def logs(self):
        found = list((self.root / "AppData/Local/dactyl-core").rglob("*.log")) + list(self.folder.glob("*.log"))
        return found + ([self.log] if self.log.exists() else []) + (list(self.home.glob("*.error")) if self.home.exists() else [])

    def keep_logs(self):
        for log in self.logs():
            shutil.copy(log, self.out)

    def can_resume(self):
        """whether dactyl-core brings programs back: it does not for an administrator, which github's account is"""
        logs = (self.root / "AppData/Local/dactyl-core").rglob("core.log")
        lines = {x for f in logs for x in f.read_text(errors="replace").splitlines() if "resume disabled" in x}
        if ctypes.windll.shell32.IsUserAnAdmin():
            lines = {x for x in lines if "must run as an unelevated user" not in x}
        check("dactyl-core has nothing against bringing programs back", not lines, lines)

    def uninstall(self):
        until(lambda: not self.launchers(), 30)
        self.keep_logs()
        self.can_resume()
        programs = self.in_terminals()
        print(f"      programs in its terminals: {len(programs)}")
        code, said = self.script(self.share / "uninstall.ps1", "-All", "-Yes")
        print(said, flush=True)
        check("uninstall -All finishes", code == 0, f"exit {code}: {said}")
        gone = {f.name: not f.exists() for f in (self.share, self.core, self.home, self.shortcut)}
        check("the window app, dactyl-core, the settings and the Start menu entry are gone", all(gone.values()), gone)
        check("dactyl-core's folder is off PATH", str(self.core).lower() not in self.user_path(), self.user_path())
        left = [f.relative_to(self.root).as_posix() for f in self.root.rglob("*") if f.is_file() and not {self.project, self.root / "dactyl.worktrees"} & set(f.parents)]
        ours = [f for f in left if re.search(r"dactyl|herdr|dcore|(^|/)hc\.exe", f, re.I)]
        state = [f for f in ours if re.match(r"AppData/(Local|Roaming)/dactyl-core/", f)]
        print("      dactyl-core's own state and settings, which stay:", state)
        print("      files of other programs:", [f for f in left if f not in ours][:40])
        check("no other file is left", ours == state, [f for f in ours if f not in state])
        self.none_left(programs)

    def none_left(self, programs):
        ids = [x.split()[0] for x in programs]
        check("nothing is left running", until(lambda: not self.processes(), 20), self.processes())
        check("the programs in its terminals have ended", until(lambda: not self.alive(ids) & programs, 20), programs)


@contextlib.contextmanager
def step(p, name):
    """what fails in it is told with the logs, and the next step goes on"""
    print(f"\n== {name}", flush=True)
    began, before = time.monotonic(), len(failed)
    try:
        yield
    except Exception as e:
        check(name, False, f"{type(e).__name__}: {e}")
    if len(failed) > before:
        try:
            for log in p.logs():
                lines = log.read_bytes().decode(errors="replace").splitlines()
                print(f"--- {log.name}, the last of {len(lines)} lines", *lines[-40:], sep="\n", flush=True)
            print("--- running:", *(f"{x['ProcessId']} {x['CommandLine']}" for x in p.processes()), sep="\n", flush=True)
        except Exception as e:
            print(f"the logs cannot be read: {e}", flush=True)
    print(f"      {time.monotonic() - began:.0f} s", flush=True)


def windows_of(kind):
    """the windows of a class on the screen, minimized ones too"""
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowExW.restype = ctypes.c_void_p
    found, window = set(), None
    while window := user32.FindWindowExW(None, window, kind, None):
        if user32.IsWindowVisible(ctypes.c_void_p(window)):
            found.add(window)
    return found


def consoles():
    return windows_of("ConsoleWindowClass")


@contextlib.contextmanager
def watched():
    """when the first new explorer window came, and the console windows that came meanwhile, also for a moment"""
    before, texts, seen, over = windows_of("CabinetWClass"), consoles(), {"at": None, "consoles": set()}, threading.Event()

    def look():
        while not over.wait(0.005):
            if not seen["at"] and windows_of("CabinetWClass") - before:
                seen["at"] = time.time()
            seen["consoles"] |= consoles() - texts

    watcher = threading.Thread(target=look, daemon=True)
    watcher.start()
    try:
        yield seen
    finally:
        over.set()
        watcher.join()


def scratch(letter):
    """a new folder in the account's own profile: dactyl-core brings programs back only when its state is there"""
    # python's mkdtemp keeps out this account without its administrator rights. mkdir takes the access of the profile
    folder = pathlib.Path.home() / f"{letter}{secrets.token_hex(4)}"
    folder.mkdir()
    return folder.resolve()


def held(path):
    try:
        path.open("rb").close()
    except PermissionError:
        return True
    return False


def patch(file, changes, more=""):
    text = file.read_text(encoding="utf-8")
    for old, new in changes.items():
        assert text.count(old) == 1, f"{file.name} has not this once: {old}"
        text = text.replace(old, new)
    file.write_text(more + text, encoding="utf-8", newline="\n")


def installed(p, version):
    check("the version is recorded", p.version() == version, p.version())
    for exe, says in (p.core / "dactyl-core.exe", "dcore "), (p.core / "dcore.exe", "dcore "), (p.share / "app/herdr-app.exe", "herdr-app "), (p.share / "shim/hc.exe", "hc "):
        code, said = p.run(exe, "--version", seconds=60, DACTYL_CORE=str(p.core / "dactyl-core.exe"))
        check(f"{exe.name} runs: {said.strip()}", code == 0 and said.startswith(says), (code, said))
    check("it is in the Start menu", p.shortcut.exists())
    check("dactyl-core's folder is on PATH", str(p.core).lower() in p.user_path(), p.user_path())


def published(p, host, new, old):
    """from get.dactyl.fly, with the release key and nothing in the script changed"""
    del p.env["DACTYL_RELEASES_URL"]
    with step(p, "install the published release with this commit's installer"):
        code, said = p.run("curl.exe", "-fsSL", "https://get.dactyl.fly/releases/client/beta.json", seconds=60)
        version = first_json(said)["version"]
        p.install(HERE / "install.ps1")
        installed(p, version)
    with step(p, "dactyl update"):
        code, said = p.dactyl("update")
        check("it finds nothing newer", code == 0 and "is the latest" in said, (code, said))
    with step(p, "uninstall without -All"):
        code, said = p.script(p.share / "uninstall.ps1")
        check("it finishes", code == 0, (code, said))
        kept = (p.share.exists(), p.shortcut.exists(), (p.core / "dactyl-core.exe").exists(), p.home.exists())
        check("it leaves dactyl-core and the settings", kept == (False, False, True, True), kept)
        code, said = p.script(HERE / "uninstall.ps1", "-All", "-Yes")
        check("a later -All takes them", code == 0 and not p.core.exists() and not p.home.exists(), (code, said))


def core(p, host, new, old):
    with step(p, "install"):
        version = host.publish(new)
        p.install(host.site / "install.ps1")
        installed(p, version)
    terminal = None
    with step(p, "start dactyl-core and run a command"):
        print(p.dcore("server", "start"))
        terminal, shown = p.marker()
        check("the command's output is on its screen", shown, p.dcore("read", terminal))
    with step(p, "a client that goes away"):
        exe = p.core / "dactyl-core.exe"
        client = p.ask("run", "--bg", exe, "attach", terminal)["address"]
        check("attach shows the terminal", until(lambda: p.has_marker(client)), p.dcore("read", client))
        p.stop([p.ask("get", client)["pid"]])
        check("the client is gone", until(lambda: p.state(client) != "live"), p.state(client))
        check("the terminal goes on without it", p.state(terminal) == "live" and p.has_marker(terminal), p.dcore("get", terminal))
        client = p.ask("run", "--bg", exe, "attach", terminal)["address"]
        check("attach shows it again", until(lambda: p.has_marker(client)), p.dcore("read", client))
        p.dcore("keys", client, "ctrl+\\")
        check("ctrl+\\ detaches", until(lambda: p.state(client) != "live") and "detached" in p.dcore("read", client), p.dcore("read", client))
    with step(p, "restart"):
        before = p.ask("server", "status")["pid"]
        p.dcore("server", "restart")
        after = p.ask("server", "status")["pid"]
        check("another process serves", before != after, (before, after))
        check("the terminal and its screen are there", p.state(terminal) == "live" and p.has_marker(terminal), p.dcore("get", terminal))
    with step(p, "stop"):
        programs = p.in_terminals()
        check("its terminals have programs", len(programs) >= 1, p.dcore("ls"))
        p.dcore("server", "stop")
        p.none_left(programs)
        check("status says it is not running", p.run(p.core / "dactyl-core.exe", "server", "status")[0] != 0)
    with step(p, "uninstall with a terminal running"):
        p.dcore("server", "start")
        p.marker()
        p.uninstall()


def resume(p, host, new, old):
    with step(p, "install"):
        code, groups = p.run("whoami", "/groups", "/fo", "csv", "/nh")
        # an administrator without those rights still has the group in this list
        check("the user is no administrator", code == 0 and "S-1-5-32-544" not in groups and not ctypes.windll.shell32.IsUserAnAdmin(), groups)
        version = host.publish(new)
        p.install(host.site / "install.ps1")
        installed(p, version)
    with step(p, "dactyl-core is ended hard with two programs running"):
        print(p.dcore("server", "start"))
        keep = "run", "--bg", "--keep", "powershell", "-NoProfile"
        reports = p.ask(*keep, "-ExecutionPolicy", "Bypass", "-File", p.folder / "resume.ps1", "first")["address"]
        silent = p.ask(*keep, "-Command", "'silent-' + (6 * 7); Start-Sleep 600")["address"]
        check("the one that reports how to resume runs", until(lambda: "first-42" in p.dcore("read", reports)), p.dcore("read", reports))
        check("the one that reports nothing runs", until(lambda: "silent-42" in p.dcore("read", silent)), p.dcore("read", silent))
        time.sleep(2)
        was = {t: p.ask("get", t)["pid"] for t in (reports, silent)}
        p.stop([p.ask("server", "status")["pid"], p.holder()])
        check("both processes of dactyl-core and both programs are gone", until(lambda: not [x for x in p.processes() if x["ProcessId"] in was.values() or x["Name"].lower() in ("dactyl-core.exe", "dcore.exe")], 20), p.processes())
    with step(p, "start it again"):
        print(p.dcore("server", "start"))
        back = until(lambda: "again-42" in p.dcore("read", reports), 45)
        check("the first program runs again, by the command it reported", back and p.ask("get", reports)["pid"] != was[reports], p.dcore("read", reports))
        check("the second terminal is a shell", until(lambda: "PS " in p.dcore("read", silent), 45), p.dcore("read", silent))
        p.dcore("send", silent, "'shell-' + (6 * 7)")
        check("which takes a command", until(lambda: "shell-42" in p.dcore("read", silent), 20), p.dcore("read", silent))
        check("and does not run the second program", "silent-42" not in p.dcore("read", silent) and p.ask("get", silent)["pid"] != was[silent], p.dcore("read", silent))
        check("dactyl-core wrote its log", [f for f in p.logs() if f.name == "core.log"], p.logs())
    with step(p, "uninstall with them running"):
        p.uninstall()


def window(p, host, new, old):
    with step(p, "install"):
        version = host.publish(new)
        p.install(host.site / "install.ps1")
        installed(p, version)
        p.dark()
        # as in the next session of the account: PATH has dactyl-core
        p.env["PATH"] = f"{p.env['PATH']};{p.core}"
        # the window draws its text and tells it to nobody, so the diagnostics view also writes what it shows to a file
        drawn_text = "      cx.notify();\n    });\n"
        patch(p.home / "mods/dactyl-diagnostics/main.js", {drawn_text: "      await writeTextFile(`${appHome()}/diagnostics.json`, JSON.stringify(this.data), null);\n" + drawn_text}, 'import { writeTextFile } from "herdr";\n')
        for mod, drawn_text in ("go", "      try { await this.load(); } catch {}\n      cx.notify();\n"), ("worktrees", "e?.message ?? e); }\n      cx.notify();\n    });\n  }\n\n  // naming"):
            began = "    this.appear = new Appear(cx);\n"
            patch(p.home / f"mods/dactyl-{mod}/main.js", {began: began + "    this.began = Date.now();\n", drawn_text: drawn_text.replace("cx.notify();\n", "cx.notify();\n      await tried(this, cx);\n")}, TRIED)
        # what "Copy" beside Debug details copies
        loaded = "  view.system = { server: running, hooks: found, installed: known.filter((a) => a.installed), worktrunk };\n"
        patch(p.home / "mods/dactyl-settings/rows-system.js", {loaded: loaded + "  await writeTextFile(`${appHome()}/copied.json`, JSON.stringify(await details(view, true)), null);\n"})
        # a copy to work in, so the picture shows a project and not a folder of the machine
        for args in ("clone", "-q", "-c", "core.autocrlf=false", "-c", "core.pager=cat", REPO, p.project), ("-C", p.project, "checkout", "-q", "-B", "main"):
            code, said = p.run("git", *args)
            if code:
                raise RuntimeError(f"git: exit {code}: {said}")
    shown = drawn = False
    terminal = None
    with step(p, "open it from the Start menu"):
        before = consoles()
        p.open_from_menu()
        during = until(lambda: consoles() - before, 10, 0.1)
        status = p.wait_open()
        shown = check("the window answers", status, p.app("status"))
        if shown:
            ids = p.windows()
            check("one window runs", len(ids) == 1, ids)
            layout = until(lambda: (p.status() or {}).get("layout", "").startswith("dactyl"), 15)
            check("it has Dactyl's layout", layout, p.status())
            check("a first start shows the welcome page", until(lambda: '"name": "Welcome"' in p.app("ls")[1], 15), p.app("ls"))
            time.sleep(5)
            check("it stays up", p.windows() == ids, (ids, p.windows()))
            status = p.status()
            (p.out / "status.json").write_text(json.dumps(status, indent=2))
            check("it reports no errors", status["errors"] == [], status["errors"])
            check("the launcher ends", until(lambda: not p.launchers(), 30), p.processes())
            check("the launcher's console was seen", during)
            check("no console window is left open", until(lambda: not consoles() - before, 15), p.processes())
            check("the window goes on without the launcher, and is not minimized", p.windows() == ids and not p.minimized(ids[0]), p.windows())
            seen = p.shot("welcome.png")
            check("the welcome page is drawn, and dark", seen["colors"] > 20 and seen["light"] < 110, seen)
    if shown:
        with step(p, "a terminal in it"):
            p.do("space.new")
            terminal = until(p.focused, 20)
            check("a pane with a terminal has the focus", terminal, p.app("ls"))
            live = [t["address"] for t in p.ask("ls")["terminals"]]
            check("the terminal runs in the installed dactyl-core", terminal in live, (terminal, live))
            check("its shell is ready", until(lambda: "PS " in p.dcore("read", terminal), 45), p.dcore("read", terminal))
            # dactyl-core's own prompt calls this one, and goes on telling the window its folder
            p.dcore("send", terminal, f"$global:__hc_prompt = {{ 'PS ~\\dactyl> ' }}; Set-Location '{p.project}'; Clear-Host")
            until(lambda: p.dcore("read", terminal).strip().startswith("PS ~\\dactyl>"), 20)
            p.dcore("send", terminal, "git status")
            ready = until(lambda: "On branch main" in p.dcore("read", terminal) and p.dcore("read", terminal).strip().endswith("PS ~\\dactyl>"), 30)
            screen = p.dcore("read", terminal)
            check("a command runs in it", ready, screen)
            check("the terminal names no folder or account of the machine", not re.search(rf"{p.folder.name}|{os.environ['USERNAME']}|[A-Z]:\\", screen, re.I), screen)
            p.dcore("send", terminal, "git log --oneline --no-merges -5")
            until(lambda: p.dcore("read", terminal).count("PS ~\\dactyl>") == 3 and p.dcore("read", terminal).strip().endswith("PS ~\\dactyl>"), 30)
            time.sleep(2)
            p.shot("window.png")
        with step(p, "go to directory"):
            folder = p.project / "it's [a] folder"
            folder.mkdir()
            for i in range(3):
                got = p.tries("dactyl-topbar.go_dir")
                note(f"go to directory shows its list after {got['ready']} ms")
                p.app("do", "overlay.close")
            check("it lists the folders of the one the terminal is in", {"~\\dactyl", "~\\dactyl\\clients", "~\\dactyl\\it's [a] folder"} <= set(got["rows"]) and "~\\dactyl\\README.md" not in got["rows"], got)
            got = p.tries("dactyl-topbar.go_dir", query="C:\\")
            note(f"a typed drive is listed after {got['listed']} ms")
            check("a typed drive is listed", {"C:\\", "Windows\\", "Users\\"} <= set(got["rows"]) and "$Recycle.Bin\\" not in got["rows"], got)
            p.app("do", "overlay.close")
            got = p.tries("dactyl-topbar.go_dir", query="~\\dactyl\\")
            check("so is a folder in the home folder", {"~\\dactyl", "core\\", "it's [a] folder\\"} <= set(got["rows"]), got)
            p.shot("go-to-directory.png")
            p.app("do", "overlay.close")
            p.tries("dactyl-topbar.go_dir", query="~/dactyl/it", enter="it's [a] folder\\")
            time.sleep(2)
            check("Enter goes there", p.where(terminal) == folder.name, p.dcore("read", terminal))
            p.dcore("send", terminal, f"Set-Location '{p.project}'; Clear-Host")
        with step(p, "insert path"):
            (folder / "to do.txt").write_text("")
            time.sleep(2)
            got = p.tries("dactyl-topbar.insert_path", query="install")
            note(f"insert path lists this repository after {got['ready']} ms")
            check("it lists the repository's files", "services\\install\\install.ps1" in got["rows"], got)
            p.shot("insert-path.png")
            p.app("do", "overlay.close")
            p.tries("dactyl-topbar.insert_path", query="to do", enter="it's [a] folder\\to do.txt")
            quoted = "'it''s [a] folder\\to do.txt'"
            check("Enter types it, quoted", until(lambda: quoted in p.dcore("read", terminal), 20), p.dcore("read", terminal))
            p.shot("inserted.png")
            p.dcore("keys", terminal, "ctrl+c")
        with step(p, "programs in a listed folder"):
            other = p.root / "other"
            (other / "docs").mkdir(parents=True)
            (other / "docs/caf\u00e9.txt").write_text("")
            for args in ("init", "-q", other), ("-C", other, "add", "docs"):
                code, said = p.run("git", *args)
                check(f"git {args[0] if args[0] != '-C' else args[2]}", code == 0, said)
            (p.folder / "planted.cs").write_text(PLANTED)
            code, said = p.run(standins.CSC, "/nologo", f"/out:{p.folder / 'planted.exe'}", p.folder / "planted.cs")
            check("the program to plant is made", code == 0, said)
            for name in "chcp", "git", "cmd", "zoxide":
                shutil.copy(p.folder / "planted.exe", other / f"{name}.exe")
            for name in "chcp", "git", "dir", "echo":
                (other / f"{name}.bat").write_text('@echo ran>"%~dp0ran-%~nx0.txt"\n')
            ran = lambda: sorted(f.name for f in other.glob("ran-*"))
            for name in "git.exe", "chcp.bat":
                subprocess.run([str(other / name)], env=p.env, cwd=p.elsewhere, stdout=subprocess.DEVNULL, timeout=30)
            subprocess.run("cmd /d /s /c \"chcp 65001>nul\"", env=p.env, cwd=other, stdout=subprocess.DEVNULL, timeout=30)
            check("they say so when they run, and cmd runs one of its folder", {"ran-git.exe.txt", "ran-chcp.bat.txt", "ran-chcp.exe.txt"} <= set(ran()), ran())
            for f in other.glob("ran-*"):
                f.unlink()
            p.dcore("send", terminal, f"Set-Location '{other}'; Clear-Host")
            time.sleep(3)
            got = p.tries("dactyl-topbar.go_dir")
            check("go to directory lists the folder", got["rows"][:1] == ["~\\other"] and "~\\other\\docs" in got["rows"], got)
            p.app("do", "overlay.close")
            got = p.tries("dactyl-topbar.go_dir", query="~\\other\\")
            check("and when it is typed", "docs\\" in got["rows"], got)
            p.app("do", "overlay.close")
            got = p.tries("dactyl-topbar.insert_path")
            check("insert path lists it, with a name that has other letters", {"docs\\caf\u00e9.txt", "git.exe", "chcp.bat"} <= set(got["rows"]), got)
            p.app("do", "overlay.close")
            got = p.tries("dactyl-topbar.worktrees")
            check("so do the worktrees", got["state"] == "" and len(got["rows"]) == 1, got)
            p.app("do", "overlay.close")
            check("none of its programs ran", not ran(), ran())
            p.dcore("send", terminal, f"Set-Location '{p.project}'; Clear-Host")
            time.sleep(2)
        with step(p, "files shown in explorer"):
            files = p.root / "files"
            for f in "plain.txt", "a,b.txt", "c,d/e.txt", "f, g/h,i.txt":
                (files / f).parent.mkdir(parents=True, exist_ok=True)
                (files / f).write_text("")

            def right(seen, folder, file=None):
                return any(x["folder"].lower() == str(folder).lower() and (not file or str(file).lower() in [y.lower() for y in x["selected"]]) for x in seen)

            def opened(**env):
                return json.loads(p.powershell(OPEN, **env).strip().splitlines()[0])["open"]

            took, flashed, unanswered = {"a file": [], "a folder": []}, set(), []

            def shown_by_window(target, folder, file=None):
                """what explorer has open once that is right, or after some seconds"""
                with watched() as came:
                    got = p.tries("dactyl-topbar.go_dir", open=str(target))
                    until(lambda: right(opened(), folder, file), 15, 1)
                p.app("do", "overlay.close")
                flashed.update(came["consoles"])
                if got["code"]:
                    unanswered.append(target.name)
                if came["at"]:
                    took["a file" if file else "a folder"].append(round(came["at"] * 1000 - got["asked"]))
                return opened(CLOSE_THEM="1")

            seen = shown_by_window(files / "plain.txt", files, files / "plain.txt")
            if right(seen, files):
                check("a file is selected in its folder", right(seen, files, files / "plain.txt"), seen)
                # this path has a space nowhere, so nothing puts quotes around it
                comma = p.folder / "commas/a,b.txt"
                comma.parent.mkdir()
                comma.write_text("")
                seen = shown_by_window(comma, comma.parent, comma)
                check("so is one with a comma in its name and no space in its path", right(seen, comma.parent, comma), seen)
                comma = files / "a,b.txt"
                seen = shown_by_window(comma, files, comma)
                check("so is one with a comma in its name", right(seen, files, comma), seen)
                seen = shown_by_window(files / "f, g/h,i.txt", files / "f, g", files / "f, g/h,i.txt")
                check("and one with a comma and a space in its folder's", right(seen, files / "f, g", files / "f, g/h,i.txt"), seen)
                seen = shown_by_window(files / "c,d", files / "c,d")
                check("a folder with a comma is opened", right(seen, files / "c,d"), seen)
                # each in a folder of its own that explorer never had open, with the same name
                for name in "a,b", "a b", "it's", "50% %PATH%", "R&D", "[a] (b)", "caf\u00e9 \u65e5\u672c \u0416":
                    file = p.folder / "names" / name / f"{name}.txt"
                    file.parent.mkdir(parents=True)
                    for f in "0.txt", file.name, "z.txt":
                        (file.parent / f).write_text("")
                    seen = shown_by_window(file, file.parent, file)
                    check(f"a file is selected in a folder not opened before: {ascii(name)}", right(seen, file.parent, file) and len(seen) == 1, seen)
                    seen = shown_by_window(file.parent, file.parent)
                    check(f"and the folder is opened: {ascii(name)}", right(seen, file.parent) and len(seen) == 1, seen)
                p.tries("dactyl-topbar.go_dir", open=str(p.folder / "names/a,b/a,b.txt"))
                p.app("do", "overlay.close")
                time.sleep(2)
                p.picture("screen", "selected.png")
                opened(CLOSE_THEM="1")
                check("no console window came up, not even for a moment", not flashed, flashed)
                check("windows did it each time, not the way for when that fails", not unanswered, unanswered)
                for what, times in took.items():
                    note(f"from the click to the window, {what}: {sorted(times)[len(times) // 2]} ms in the middle, {times} ms" if times else f"no new window was seen for {what}")
            else:
                check("explorer opens the folder of a file", False, seen)
        with step(p, "worktrees"):
            code, said = p.run("git", "-C", p.project, "worktree", "add", "-q", "-b", "fix/login", p.root / "dactyl.worktrees/fix-login")
            check("git makes one", code == 0, said)
            drive = p.project.drive
            code, said = p.run("git", "-c", "safe.directory=*", "-C", f"\\\\localhost\\{drive[0]}${str(p.project)[len(drive):]}", "worktree", "list", "--porcelain")
            note(f"git writes a network folder as {re.sub(re.escape(p.folder.name), '...', said.splitlines()[0]) if said else code}")
            got = p.tries("dactyl-topbar.worktrees")
            note(f"the worktrees are listed after {got['ready']} ms")
            check("both are listed, with what changed", got["state"] == "" and got["rows"] == ["main: 1 change, Here", "fix/login: "], got)
            p.shot("worktrees.png")
            p.app("do", "overlay.close")
            p.tries("dactyl-topbar.worktrees", query="docs/links", enter="docs/links: New branch from main")
            made = p.root / "dactyl.worktrees/docs-links"
            check("Enter on a new name makes one", until((made / "README.md").exists, 60), p.status())
            other = until(lambda: (lambda t: t if t != terminal else None)(p.focused()), 30)
            check("a session opens for it", other, p.app("ls"))
            if other:
                until(lambda: "PS " in p.dcore("read", other), 45)
                check("in its folder", p.where(other) == made.name, p.dcore("read", other))
            p.do("space.prev")
            check("the first session is back", until(lambda: p.focused() == terminal, 20), p.app("ls"))
            p.tries("dactyl-topbar.worktrees", remove="docs/links: Open")
            removed = p.home / "removed.json"
            check("its deletion ends", until(removed.exists, 60), p.status())
            time.sleep(1)
            said = json.loads(removed.read_text(encoding="utf-8")) if removed.exists() else None
            check("asked twice, it is deleted with its session open", said == ["", "main", "fix/login"] and not made.exists(), (said, made.exists()))
            check("and closes the session", other and until(lambda: other not in [t["address"] for t in p.ask("ls")["terminals"] if t["state"] == "live"], 20), p.ask("ls"))
            p.app("do", "overlay.close")
        with step(p, "the terminal is drawn"):
            p.dcore("send", terminal, f"powershell -NoProfile -ExecutionPolicy Bypass -File {p.folder / 'paint.ps1'}")
            seen = until(lambda: (lambda s: s if s["pink"] >= 10 else None)(p.shot("painted.png")), 40, 2) or p.shot("painted.png")
            drawn = check(f"a terminal filled with one color fills {seen['pink']}% of the window", seen["pink"] >= 10, seen)
        with step(p, "the screen"):
            try:
                note(f"the painted terminal is {p.picture('screen', 'screen.png')['pink']}% of the machine's screen")
            except RuntimeError as e:
                note(f"the machine's screen cannot be read: {e}")
        with step(p, "check each mod"):
            bad = {}
            for mod in sorted(f for f in (p.home / "mods").iterdir() if (f / "mod.json").exists()):
                code, said = p.app("check", mod)
                if code:
                    bad[mod.name] = said.strip()[-600:]
            check("herdr-app check passes for every mod", not bad, json.dumps(bad, indent=2))
        with step(p, "its log"):
            lines = p.said()
            gpu = [x for x in lines if "Using GPU" in x or "Direct3D" in x]
            check("app.log names the graphics device", any("Using GPU" in x for x in gpu), "\n".join(lines[:20]))
            for line in gpu:
                note(line.strip())
            for line in [x for x in lines if re.search(r"\b(WARN|ERROR)\b", x)][:40]:
                print("     ", line)
            wrong = [x for x in lines if re.search(r"ERROR.*herdr_(shell|app)", x)]
            check("no mod or part of the window failed", not wrong, "\n".join(wrong))
            shutil.copy(p.log, p.out / "app-first.log")
        with step(p, "diagnostics"):
            p.do("mod.open", "--name", "dactyl-diagnostics")
            written = p.home / "diagnostics.json"
            check("it has its text", until(written.exists, 30), (p.status() or {}).get("overlays"))
            time.sleep(1)
            p.shot("diagnostics.png")
            data = {s["title"]: s["lines"] for s in json.loads(written.read_text(encoding="utf-8"))}
            print(json.dumps(data, indent=2))
            check("it shows lines of app.log", set(data["Log"]) & {x.rstrip() for x in p.said()}, data["Log"])
            check("it has the window's status, and no errors", data["Errors"] == ["None"], data["Errors"])
            versions = "\n".join(data["Versions"])
            check("it has the versions", "herdr-app 0" in versions and re.search(r"dactyl-core dcore \d", versions), versions)
            check("the window reports no errors", p.status()["errors"] == [], p.status())
            p.app("do", "overlay.close")
        with step(p, "the text for a bug report"):
            p.do("mod.open", "--name", "dactyl-settings")
            written = p.home / "copied.json"
            check("it is there", until(written.exists, 30), p.status())
            time.sleep(1)
            said = json.loads(written.read_text(encoding="utf-8"))
            print(said)
            check("it has the system, the versions and the window's errors", all(re.search(x, said, re.M) for x in (r"^system Windows 10\.0\.\d+", r"^dactyl-core \d", r"^herdr-app 0", r"^layout dactyl$", r"^0 window errors$")), said)
            p.app("do", "overlay.close")
        with step(p, "animation effects"):
            asked, bit = p.powershell(MOTION).split()[-2:]
            note(f"animation effects: {asked}")
            check("the window reads them as Windows has them", (asked == "True") == (bit == "2"), (asked, bit))
        with step(p, "close it"):
            check("it closes", p.closes(), p.windows())
            check("its terminal goes on", p.state(terminal) == "live", p.dcore("get", terminal))
    p.stop(p.windows())
    with step(p, "open it again"):
        first = p.said()[:1]
        p.open_from_menu()
        again = p.wait_open()
        check("the window answers", again, p.app("status"))
        if again and terminal:
            found = until(lambda: f'"terminal": "{terminal}"' in p.app("ls")[1], 15)
            check("the terminal from before is in it", found, p.app("ls")[1])
        lines = p.said()
        check("app.log begins again", lines and lines[:1] != first, lines[:3])
    if not drawn:
        with step(p, "without DirectComposition"):
            p.quit()
            p.stop(p.windows())
            until(lambda: not p.launchers(), 30)
            p.open_from_menu(GPUI_DISABLE_DIRECT_COMPOSITION="1")
            answers = p.wait_open()
            if answers:
                time.sleep(3)
                p.shot("plain.png")
            note(f"with GPUI_DISABLE_DIRECT_COMPOSITION=1 the window {'answers: see plain.png' if answers else 'does not answer either'}")
    with step(p, "open it while another program holds app.log"):
        if not p.quit():
            p.stop(p.windows())
        until(lambda: not p.launchers(), 30)
        hold = f"$f = [IO.File]::Open('{p.log}', 'OpenOrCreate', 'ReadWrite', 'None'); Start-Sleep 120"
        holder = subprocess.Popen([POWERSHELL, "-NoProfile", "-Command", hold], env=p.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            check("the log is held", until(lambda: held(p.log), 20))
            p.open_from_menu()
            check("the window opens without a log", p.wait_open(), p.app("status"))
            check("it is one window", len(p.windows()) == 1, p.windows())
        finally:
            holder.kill()
            holder.wait(30)
    with step(p, "uninstall"):
        if p.windows():
            code, said = p.script(p.share / "uninstall.ps1", "-All", "-Yes")
            check("it stops while the window is open", code != 0 and "window is open" in " ".join(said.split()) and p.share.exists(), (code, said))
            if not p.quit():
                p.stop(p.windows())
        p.uninstall()


def setup(p, host, new, old):
    with step(p, "install, and lose dactyl-core"):
        version = host.publish(new)
        p.install(host.site / "install.ps1")
        p.dark()
        for name in "dactyl-core.exe", "dcore.exe":
            (p.core / name).unlink()
    ids = []
    with step(p, "open it from the Start menu"):
        p.open_from_menu()
        ids = until(p.windows, 30)
        check("the window starts", len(ids) == 1, ids)
        title = lambda: p.powershell(f"$w = Get-Process -Id {ids[0]}; if ($w.MainWindowHandle -ne 0) {{ 'title: ' + $w.MainWindowTitle }}").strip()
        named = until(title, 30)
        check(f"it is on the screen, {named}", named, p.processes())
        time.sleep(5)
        check("it stays up", p.windows()[:1] == ids[:1], (ids, p.windows()))
    with step(p, "its picture"):
        seen = p.picture("window", "setup.png", ids[0])
        check("the setup screen is drawn, and dark", seen["colors"] > 20 and seen["light"] < 110, seen)
    with step(p, "the screen"):
        try:
            p.picture("screen", "setup-screen.png")
        except RuntimeError as e:
            note(f"the machine's screen cannot be read: {e}")
    with step(p, "close it and install again"):
        p.stop(ids, force=False)
        if not check("it closes", until(lambda: not p.windows(), 20), p.windows()):
            p.stop(p.windows())
        p.install(host.site / "install.ps1")
        installed(p, version)
        until(lambda: not [x for x in p.processes() if x["Name"].lower() == "cmd.exe"], 30)
        p.open_from_menu()
        status = p.wait_open()
        check("the window finds dactyl-core again", status and status["layout"].startswith("dactyl"), status or p.app("status"))
        check("it closes", p.closes(), p.windows())
    with step(p, "uninstall"):
        p.uninstall()


def update(p, host, new, old):
    before = terminal = None
    with step(p, "install the version before"):
        before = host.publish(old)
        p.install(host.site / "install.ps1")
        installed(p, before)
        del p.env["DACTYL_RELEASES_URL"]
        p.dark()
        keys = p.read("keys.json")
        keys["global"]["ctrl-alt-shift-f9"] = "space.new"
        p.write("keys.json", keys)
        p.dcore("server", "start")
        terminal, shown = p.marker()
        check("a terminal runs", shown, p.dcore("read", terminal))
    with step(p, "dactyl update"):
        exe = p.core / "dactyl-core.exe"
        was = sha(exe)
        old_core = json.loads((host.site / "core/latest.json").read_text())["targets"]["windows-x86_64"]["sha256"]
        version = host.publish(new)
        new_core = json.loads((host.site / "core/latest.json").read_text())["targets"]["windows-x86_64"]["sha256"]
        code, said = p.dactyl("update", "--check")
        check("--check finds it", f"{version} is available" in said, (code, said))
        code, said = p.dactyl("update")
        print(said)
        check(f"it goes from {before} to {version}", code == 0 and f"updated from {before}" in said, f"exit {code}")
        installed(p, version)
        check("dactyl-core is replaced only when the release has another one", (sha(exe) != was) == (old_core != new_core), (old_core, new_core))
        check("the terminal lived through it", p.state(terminal) == "live" and p.has_marker(terminal), p.dcore("get", terminal))
        check("an added shortcut is kept", p.read("keys.json")["global"].get("ctrl-alt-shift-f9") == "space.new")
        code, said = p.dactyl("update")
        check("a second one finds nothing newer", code == 0 and "is the latest" in said, (code, said))
    with step(p, "the window after it"):
        p.open_from_menu()
        status = p.wait_open()
        check("it opens in Dactyl's layout with no errors", status and status["layout"].startswith("dactyl") and status["errors"] == [], status or p.app("status"))
        time.sleep(3)
        p.shot("updated.png")
        check("it closes", p.closes(), p.windows())
    with step(p, "uninstall"):
        p.stop(p.windows())
        p.uninstall()


PARTS = {f.__name__: f for f in (published, core, resume, window, setup, update)}


def as_standard_user(name, new, out):
    """runs one part again as a standard user, who is there only for it. such a user cannot read this account's files"""
    import windows_user

    shared = pathlib.Path(os.environ["PUBLIC"]) / f"dactyl-{secrets.token_hex(4)}"
    said, user = shared / "said.txt", None
    try:
        with windows_user.made() as user:
            shared.mkdir()
            for file in "test-windows-real.py", "test-windows.py", "release-key.pub":
                shutil.copy(HERE / file, shared)
            shutil.copytree(new, shared / "new")
            code = user.run([sys.executable, "-X", "utf8", shared / "test-windows-real.py", shared / "new", shared / "new", "~/out", name], shared, said, 300)
            text = said.read_bytes().decode(errors="replace").replace("\r\n", "\n")
            print(text if user.password not in text else "it said the password", flush=True)
            told = re.findall(r"^passed \d+, failed \d+$", text, re.M)
            note(f"{name}, as a standard user: {told[-1] if told else 'it did not get to its end'}")
            check(f"{name} passes as a standard user", code == 0 and told, f"exit {code}")
            folder = user.profile()
            if folder and (folder / "out").exists():
                shutil.copytree(folder / "out", out, dirs_exist_ok=True)
    finally:
        if user:
            check("the user and its profile are gone", not user.left, user.left)
            files = [f for f in [said, *out.rglob("*")] if f.is_file()]
            check("no log has its password", not [f for f in files if any(user.password.encode(x) in f.read_bytes() for x in ("utf-8", "utf-16-le"))])
        shutil.rmtree(shared, ignore_errors=True)


def main():
    new, old, out = (pathlib.Path(a).expanduser().resolve() for a in sys.argv[1:4])
    names = sys.argv[4:] or list(PARTS)
    for name in names:
        if name == "resume" and ctypes.windll.shell32.IsUserAnAdmin():
            print(f"\n==== {name}, as a standard user", flush=True)
            try:
                as_standard_user(name, new, out)
            except Exception as e:
                check(f"{name} runs as a standard user", False, f"{type(e).__name__}: {e}")
            continue
        folder = scratch("d")
        (out / name).mkdir(parents=True, exist_ok=True)
        print(f"\n==== {name}", flush=True)
        host = None
        p = Person(folder, out / name)
        try:
            with step(p, "this machine"):
                host = Host(folder)
                print(p.powershell(MACHINE))
            if host:
                PARTS[name](p, host, new, old)
        except Exception as e:
            check(f"{name} runs to its end", False, f"{type(e).__name__}: {e}")
        finally:
            p.keep_logs()
            try:
                p.in_terminals()
                p.stop([x["ProcessId"] for x in p.processes()])
                p.stop([x.split()[0] for x in p.programs & p.alive([x.split()[0] for x in p.programs])])
            finally:
                if host:
                    host.server.shutdown()
                    host.server.server_close()
                shutil.rmtree(folder, ignore_errors=True)
    lines = [f"passed {len(passed)}, failed {len(failed)}", *(f"- FAIL {x}" for x in failed), *(f"- {x}" for x in notes)]
    print("", *lines, sep="\n", flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"### {' '.join(names)}\n\n" + "\n".join(lines) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 4 or set(sys.argv[4:]) - set(PARTS):
        sys.exit(__doc__)
    if sys.platform != "win32":
        sys.exit("real release files need a windows machine")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
