#!/usr/bin/env python3
"""questions to a mac about the dock and notifications. it prints what macos answers and judges nothing

  probe.py <releases folder> <out> [dock] [notices]

for a throwaway machine: it starts windows, moves the pointer and answers a permission prompt
"""
import importlib.util
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("parts", HERE.parent / "test-macos-parts.py")
parts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parts)
D, REPO, ENV = parts.D, parts.REPO, parts.ENV
OUT = Path(sys.argv[2]).resolve() / "probe"


def say(*argv, timeout=60, env=None, limit=6000, quiet=False):
    """runs it and prints what it said"""
    try:
        p = subprocess.run([str(a) for a in argv], env=env or ENV, capture_output=True, text=True, errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
        code, text = p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired as e:
        code, text = "no end in %d s" % timeout, str(e.stdout or "")
    except OSError as e:
        code, text = "error", str(e)
    if not quiet:
        shown = " ".join(str(a).replace(str(D), "$D").replace(str(REPO), "$REPO") for a in argv)
        print("  $ %s  [%s]" % (shown[:300], code))
        for line in text[:limit].splitlines():
            print("      " + line[:600])
    return code, text


def shot(name):
    say("screencapture", "-x", OUT / (name + ".png"), quiet=True)
    print("  picture: probe/%s.png" % name)


def poke(*args, **options):
    return say(D / "bin" / "poke", *args, **options)[1]


def ax(process, *word, **options):
    return say("osascript", "-l", "JavaScript", HERE / "ax.js", process, *word, timeout=90, **options)[1]


def heading(text):
    print("\n-- %s" % text, flush=True)


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def icns():
    """Dactyl's icon, made with only what macos has"""
    folder = D / "Dactyl.iconset"
    folder.mkdir()
    art = REPO / "clients/linux/assets/dactyl.png"
    for name, size in (("16x16", 16), ("16x16@2x", 32), ("32x32", 32), ("32x32@2x", 64), ("128x128", 128), ("128x128@2x", 256), ("256x256", 256)):
        say("sips", "-z", size, size, art, "--out", folder / ("icon_%s.png" % name), quiet=True)
    say("iconutil", "-c", "icns", folder, "-o", D / "Dactyl.icns")
    say("sips", "-g", "all", D / "Dactyl.icns")
    # can it draw the svg itself, for a larger picture
    say("sips", "-s", "format", "png", "-Z", "1024", REPO / "brand/app-icon.svg", "--out", OUT / "icon-from-svg.png")


def bundle(app, ident, icon=True, name="Dactyl", exe="Dactyl", **more):
    (app / "Contents/MacOS").mkdir(parents=True, exist_ok=True)
    (app / "Contents/Resources").mkdir(exist_ok=True)
    info = dict(CFBundleExecutable=exe, CFBundleIdentifier=ident, CFBundleName=name, CFBundleDisplayName=name, CFBundlePackageType="APPL",
                CFBundleShortVersionString="1.0", CFBundleVersion="1.0", CFBundleInfoDictionaryVersion="6.0", NSHighResolutionCapable=True, **more)
    if icon:
        info["CFBundleIconFile"] = "Dactyl"
        shutil.copy(D / "Dactyl.icns", app / "Contents/Resources/Dactyl.icns")
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))


# dock

def home(name):
    """a home as the installer leaves it, and the environment of its launcher"""
    h = D / name
    share = h / ".local/share/dactyl"
    (h / ".local/bin").mkdir(parents=True)
    (share / "app").mkdir(parents=True)
    say("tar", "-xf", next(Path(sys.argv[1]).resolve().glob("app/**/*macos-aarch64*.tar.xz")), "-C", share / "app", quiet=True)
    (share / "app/Herdr.app").rename(share / "app/Dactyl.app")
    script(share / "app/herdr-app", '#!/bin/sh\nexec "${0%/*}/Dactyl.app/Contents/MacOS/Herdr" "$@"\n')
    (share / "client").symlink_to(REPO)
    a = h / ".herdr-app-dactyl"
    env = dict(ENV, HOME=str(h), DC_SESSION=name, HERDR_APP_HOME=str(a), PATH="%s:%s" % (share / "app", ENV["PATH"]))
    say("python3", "-I", REPO / "clients/linux/setup/assets.py", a, "--own-home", env=env, limit=300)
    script(h / ".local/bin/dactyl-app", '#!/bin/sh\nexport HOME="%s" DC_SESSION=%s SHELL=/bin/bash\nPATH="%s:%s:$PATH" exec "%s" "$@"\n'
           % (h, name, share / "app", D / "bin", REPO / "clients/linux/setup/run-dactyl.sh"))
    return h, share, a, env


def exec_script(h, share, a, name, exe):
    """starts the window in this process, with what run-dactyl.sh sets"""
    return ('#!/bin/sh\nexport HOME="%s" DC_SESSION=%s SHELL=/bin/bash HERDR_APP_HOME="%s" HERDR_CORE_DIRS="%s" HERDR_APP_NO_UPDATE=1 DACTYL_CORE="%s"\n'
            'export PATH="%s:%s:$PATH"\nexec "%s" >"%s/app.log" 2>&1\n') % (
        h, name, a, REPO / "compat/herdr-app", D / "bin/dactyl-core", share / "app", D / "bin", exe, a)


def window(env, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        code, text = say("herdr-app", "status", env=env, quiet=True)
        if code == 0:
            return text
        time.sleep(0.5)
    print("  NO WINDOW")
    return ""


def look(name, exe=None):
    """what macos says is running, by every route there is"""
    time.sleep(3)
    print(poke("apps", quiet=True))
    say("sh", "-c", "lsappinfo list | grep -i -E -A 9 'dactyl|herdr'", limit=3000)
    pids = [int(p) for p in re.findall(r"^pid (\d+) .*(?:actyl|erdr)", poke("apps", quiet=True), re.M)]
    for pid in pids:
        asn = say("lsappinfo", "find", "pid=%d" % pid)[1]
        say("lsappinfo", "info", "-long", asn, limit=2500)
        poke("icon", pid, OUT / ("%s-icon-%d.png" % (name, pid)), quiet=True)
        say("codesign", "-dvv", pid, limit=900)
    say("osascript", "-e", 'tell application "System Events" to get {name, displayed name, bundle identifier, unix id} of every process whose background only is false')
    say("osascript", "-e", 'tell application "System Events" to tell process "Dock" to get name of every UI element of list 1')
    for pid in pids:
        say("osascript", "-e", 'tell application "System Events" to get name of every menu bar item of menu bar 1 of (first process whose unix id is %d)' % pid)
        say("osascript", "-e", 'tell application "System Events" to get name of every menu item of menu 1 of menu bar item 2 of menu bar 1 of (first process whose unix id is %d)' % pid)
    shot(name)
    return pids


def quit_window(env):
    say("herdr-app", "do", "app.quit", env=env, quiet=True)
    end = time.time() + 15
    while time.time() < end and say("herdr-app", "status", env=env, quiet=True)[0] == 0:
        time.sleep(0.3)
    time.sleep(1)


def forward(name, h, share, env, pids):
    """another app in front, then each way to bring the window back"""
    ways = [("dactyl-raise", ["herdr-app", "do", "mod.open", "--name", "dactyl-raise"]),
            ("NSRunningApplication", [D / "bin/poke", "activate", pids[-1] if pids else 0]),
            ("open of the maker's bundle", ["open", share / "app/Dactyl.app"])]
    launcher = h / "Applications/Dactyl.app"
    if launcher.exists():
        ways.append(("open of ours", ["open", launcher]))
    for label, argv in ways:
        say("open", "-a", "TextEdit", quiet=True)
        time.sleep(2)
        before = poke("front", quiet=True)
        say(*argv, env=env)
        time.sleep(2.5)
        after = poke("front", quiet=True)
        print("  %s: %s: front was pid %s, now %s, windows are of %s" % (name, label, before, after, pids))
    print(poke("apps", quiet=True))
    say("osascript", "-e", 'tell application "TextEdit" to quit', quiet=True)


def try_dock(name, build, forwards=False):
    heading("dock: " + name)
    try:
        h, share, a, env = home(name)
        opened = build(h, share, a)
        say(*opened, env=env, timeout=150, limit=600)
        text = window(env)
        print("  status:", text[:200].replace("\n", " "))
        pids = look(name)
        if forwards:
            forward(name, h, share, env, pids)
            terminals(name, env)
        if opened[0] == "open":
            heading("dock: %s, opened a second time" % name)
            say(*opened, env=env, timeout=60)
            time.sleep(3)
            print(poke("apps", quiet=True))
        quit_window(env)
        print("  after quit:\n" + poke("apps", quiet=True))
        say("sh", "-c", "tail -n 15 '%s/app.log'" % a)
        say("dcore", "server", "stop", env=env, quiet=True)
    except Exception:
        traceback.print_exc(file=sys.stdout)


def terminals(name, env):
    """agent.focus with the address of a terminal in another space"""
    say("herdr-app", "do", "overlay.close", env=env)
    for _ in range(2):
        say("herdr-app", "do", "space.new", env=env)
        time.sleep(3)
    found = json.loads(say("dcore", "ls", "--json", env=env, quiet=True)[1] or "{}").get("terminals", [])
    print("  terminals:", [t.get("address") for t in found])
    say("herdr-app", "status", env=env, limit=3000)
    for t in found:
        say("herdr-app", "do", "agent.focus", json.dumps({"terminal": t["address"]}), env=env)
        time.sleep(1.5)
        say("herdr-app", "status", env=env, limit=3000)
    say("herdr-app", "do", "agent.focus", json.dumps({"terminal": "t999"}), env=env)
    say("herdr-app", "do", "pane.focus", json.dumps({"terminal": "t999"}), env=env)


def dock():
    def base(h, share, a):
        return [h / ".local/bin/dactyl-app"]

    def ours(h, ident):
        app = h / "Applications/Dactyl.app"
        bundle(app, ident)
        return app

    def spawn(h, share, a):
        app = ours(h, "dev.dactyl.spawn")
        script(app / "Contents/MacOS/Dactyl", '#!/bin/sh\nexec "%s"\n' % (h / ".local/bin/dactyl-app"))
        return ["open", app]

    def start(h, share, a):
        app = ours(h, "dev.dactyl.exec")
        script(app / "Contents/MacOS/Dactyl", exec_script(h, share, a, h.name, share / "app/Dactyl.app/Contents/MacOS/Herdr"))
        return ["open", app]

    def signed(h, share, a):
        opened = start(h, share, a)
        say("codesign", "--force", "-s", "-", opened[1])
        return opened

    def painted(h, share, a):
        """the maker's bundle with a finder icon, and the exec launcher"""
        app = share / "app/Dactyl.app"
        say("codesign", "--verify", "--strict", app)
        say("osascript", "-l", "JavaScript", "-e", 'ObjC.import("AppKit"); function run(a) { return $.NSWorkspace.sharedWorkspace.setIconForFileOptions($.NSImage.alloc.initWithContentsOfFile(a[0]), a[1], 0); }',
            D / "Dactyl.icns", app)
        say("ls", "-la@", app)
        say("codesign", "--verify", "--strict", "-vv", app)
        say("codesign", "--verify", "-vv", app)
        return base(h, share, a)

    def linked(h, share, a):
        """our bundle whose program is a link to the maker's"""
        app = ours(h, "dev.dactyl.linked")
        (app / "Contents/MacOS/Window").symlink_to(share / "app/Dactyl.app/Contents/MacOS/Herdr")
        script(app / "Contents/MacOS/Dactyl", exec_script(h, share, a, h.name, app / "Contents/MacOS/Window"))
        return ["open", app]

    def copied(h, share, a):
        """our bundle with the maker's program in it, unchanged and with its own signature"""
        app = ours(h, "dev.dactyl.copied")
        shutil.copy(share / "app/Dactyl.app/Contents/MacOS/Herdr", app / "Contents/MacOS/Window")
        script(app / "Contents/MacOS/Dactyl", exec_script(h, share, a, h.name, app / "Contents/MacOS/Window"))
        say("codesign", "-dvv", app / "Contents/MacOS/Window")
        return ["open", app]

    def resigned(h, share, a):
        """route b: the maker's bundle with our name and icon, signed again on this machine"""
        app = share / "app/Dactyl.app"
        info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
        info.update(CFBundleName="Dactyl", CFBundleDisplayName="Dactyl", CFBundleIdentifier="dev.dactyl.resigned", CFBundleIconFile="Dactyl")
        (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
        shutil.copy(D / "Dactyl.icns", app / "Contents/Resources/Dactyl.icns")
        say("codesign", "-d", "--entitlements", "-", "--xml", app)
        say("codesign", "--force", "--deep", "-s", "-", app)
        say("codesign", "--verify", "--deep", "--strict", "-vv", app)
        return base(h, share, a)

    try_dock("base", base, True)
    try_dock("spawn", spawn, True)
    try_dock("exec", start, True)
    try_dock("signed", signed)
    try_dock("painted", painted)
    try_dock("linked", linked)
    try_dock("copied", copied)
    try_dock("resigned", resigned, True)

    heading("dock: a name set on the running app with lsappinfo")
    try:
        h, share, a, env = home("setinfo")
        say(h / ".local/bin/dactyl-app", limit=200, timeout=150)
        window(env)
        pid = (re.findall(r"^pid (\d+) .*dev\.herdr", poke("apps", quiet=True), re.M) or [0])[-1]
        asn = say("lsappinfo", "find", "pid=%s" % pid)[1]
        say("lsappinfo", "setinfo", asn, "CFBundleName=Dactyl", "LSDisplayName=Dactyl")
        say("sh", "-c", "lsappinfo help 2>&1 | head -60")
        look("setinfo")
        quit_window(env)
        say("dcore", "server", "stop", env=env, quiet=True)
    except Exception:
        traceback.print_exc(file=sys.stdout)

    heading("finder, spotlight and launch services on an app in ~/Applications")
    real = Path(os.environ["HOME"]) / "Applications"
    real.mkdir(exist_ok=True)
    app = real / "Dactyl.app"
    if not app.exists():
        bundle(app, "dev.dactyl.launcher")
        script(app / "Contents/MacOS/Dactyl", "#!/bin/sh\nexit 0\n")
        time.sleep(10)
        say("mdls", "-name", "kMDItemDisplayName", "-name", "kMDItemCFBundleIdentifier", app)
        say("mdfind", "kMDItemCFBundleIdentifier == dev.dactyl.launcher")
        say("osascript", "-e", 'id of application "Dactyl"')
        say("open", "-g", app)
        say("open", "-g", "-b", "dev.dactyl.launcher")
        say("spctl", "--assess", "--type", "execute", "-vv", app)
        shutil.rmtree(app)
    lsregister = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
    say("sh", "-c", "%s -dump | grep -i dactyl | sort | uniq -c | head -40" % lsregister)


# notices

ALLOW = ("Allow", "Options", "Allow Notifications")


def see(name):
    shot(name)
    print("  windows:\n" + "\n".join(line for line in poke("windows", quiet=True).splitlines() if "otif" in line or "ermission" in line or "UserNot" in line))
    for process in ("NotificationCenter", "UserNotificationCenter"):
        ax(process)


def allow(name):
    """says yes to the prompt, by its action, its button, or the pointer"""
    see(name + "-prompt")
    for word in ALLOW:
        for process in ("NotificationCenter", "UserNotificationCenter"):
            got = ax(process, word, limit=0)
            print("  %s on %s: %s" % (word, process, got.splitlines()[-1] if got else ""))
            if "result: did" in got or "result: pressed" in got:
                time.sleep(1.5)
                see(name + "-after-" + word.split()[0].lower())
                if word != "Options":
                    return


def press_banner(name):
    """a click on the newest banner: the accessibility action, then the pointer"""
    text = ax("NotificationCenter", quiet=True)
    groups = re.findall(r'^\s*(\S+) (AXNotificationCenter\w+) .*? at (-?\d+),(-?\d+) size (\d+),(\d+)', text, re.M)
    print("  banners:", groups)
    if groups:
        _, _, x, y, w, hgt = groups[0]
        poke("click", int(x) + int(w) // 2, int(y) + int(hgt) // 2)
    else:
        width = int(re.search(r"(\d+)$", say("sh", "-c", "osascript -e 'tell application \"Finder\" to get item 3 of (get bounds of window of desktop)'", quiet=True)[1] or "1024")[1])
        print("  screen width", width)
        poke("click", width - 180, 75)
    time.sleep(4)
    shot(name + "-clicked")


def sign_applet(app, ident, args=()):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    print("  osacompile gave:", {k: v for k, v in info.items() if isinstance(v, (str, bool))})
    print("  files:", sorted(str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()))
    info.update(CFBundleIdentifier=ident, CFBundleName="Dactyl", CFBundleDisplayName="Dactyl", CFBundleIconFile="Dactyl", LSUIElement=True)
    info.pop("CFBundleIconName", None)
    (app / "Contents/Resources/Assets.car").unlink(missing_ok=True)
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    shutil.copy(D / "Dactyl.icns", app / "Contents/Resources/Dactyl.icns")
    say("codesign", "--force", "--deep", "-s", "-", *args, app)
    say("codesign", "--verify", "--deep", "--strict", "-vv", app)
    say("codesign", "-d", "-r-", app)


APPLESCRIPT = """on run
  do shell script "echo run >> %(log)s"
  display notification "body of applet" with title "AppleScript applet"
  delay 1
end run
on reopen
  do shell script "echo reopen >> %(log)s"
end reopen
"""

# the older api: its delegate takes no blocks, and a click carries userInfo
OLD_API = """ObjC.import("AppKit");
function note(t) { const a = Application.currentApplication(); a.includeStandardAdditions = true; a.doShellScript("printf '%%s\\\\n' " + "'" + String(t).replace(/'/g, "") + "' >> %(log)s"); }
ObjC.registerSubclass({ name: "DactylClicks", protocols: ["NSUserNotificationCenterDelegate"], methods: {
  "userNotificationCenter:didActivateNotification:": { types: ["void", ["id", "id"]], implementation: (c, n) => { note("old api clicked " + ObjC.unwrap(n.userInfo.objectForKey("terminal"))); } },
  "userNotificationCenter:shouldPresentNotification:": { types: ["bool", ["id", "id"]], implementation: () => true },
} });
function run() {
  const args = ObjC.deepUnwrap($.NSProcessInfo.processInfo.arguments);
  note("old api run " + args.length + " " + args.slice(1).join(" "));
  const c = $.NSUserNotificationCenter.defaultUserNotificationCenter;
  note("center " + (c.isNil && c.isNil()));
  c.delegate = $.DactylClicks.alloc.init;
  if (args.includes("post")) {
    const n = $.NSUserNotification.alloc.init;
    n.title = $("old api applet"); n.informativeText = $("body");
    n.userInfo = $({ terminal: "t7" });
    c.deliverNotification(n);
    note("old api posted");
  }
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(4));
  note("old api end");
}
function reopen() { note("old api reopen"); }
"""

NEW_API = """ObjC.import("AppKit"); ObjC.import("UserNotifications");
function note(t) { const a = Application.currentApplication(); a.includeStandardAdditions = true; a.doShellScript("printf '%%s\\\\n' " + "'" + String(t).replace(/'/g, "") + "' >> %(log)s"); }
ObjC.registerSubclass({ name: "DactylNewClicks", methods: {
  "userNotificationCenter:didReceiveNotificationResponse:withCompletionHandler:": { types: ["void", ["id", "id", "id"]], implementation: (c, r, done) => {
    note("new api clicked " + ObjC.unwrap(r.notification.request.content.userInfo.objectForKey("terminal"))); } },
} });
function run() {
  const args = ObjC.deepUnwrap($.NSProcessInfo.processInfo.arguments);
  note("new api run " + args.slice(1).join(" "));
  try {
    const c = $.UNUserNotificationCenter.currentNotificationCenter;
    c.delegate = $.DactylNewClicks.alloc.init;
    if (args.includes("post")) {
      c.requestAuthorizationWithOptionsCompletionHandler(4, (ok, wrong) => { note("new api asked " + ok); });
      $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(45));
      const n = $.UNMutableNotificationContent.alloc.init;
      n.title = $("new api applet"); n.body = $("body"); n.userInfo = $({ terminal: "t8" });
      c.addNotificationRequestWithCompletionHandler($.UNNotificationRequest.requestWithIdentifierContentTrigger("k", n, $()), (wrong) => { note("new api posted"); });
    }
  } catch (e) { note("new api error " + e); }
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(6));
  note("new api end");
}
"""


def applet(name, source, language, *args):
    heading("notices: " + name)
    try:
        log = D / (name + ".txt")
        src = D / (name + ".src")
        src.write_text(source % {"log": log})
        app = D / name / "Dactyl.app"
        app.parent.mkdir()
        say("osacompile", "-l", language, "-o", app, src)
        sign_applet(app, "dev.dactyl." + name)
        say("open", "-g", "-n", app, *(["--args", *args] if args else []))
        time.sleep(5)
        allow(name)
        time.sleep(2)
        if args and name == "new":
            time.sleep(40)
        else:
            say("open", "-g", "-n", app, *(["--args", *args] if args else []))
            time.sleep(4)
        see(name + "-banner")
        print("  log before the click:\n" + (log.read_text() if log.exists() else "none"))
        time.sleep(3)
        press_banner(name)
        time.sleep(3)
        print("  log after the click:\n" + (log.read_text() if log.exists() else "none"))
    except Exception:
        traceback.print_exc(file=sys.stdout)


def swift_app(name, ident, log, *sign):
    app = D / name / "Dactyl.app"
    bundle(app, ident, LSUIElement=True, LSMinimumSystemVersion="12.0")
    (app / "Contents/Resources/log.txt").write_text(str(log))
    shutil.copy(D / "notifier", app / "Contents/MacOS/Dactyl")
    say("codesign", "--force", "-s", "-", *sign, app)
    say("codesign", "-d", "-r-", app)
    return app


def helper(name, *sign):
    heading("notices: swift helper, %s" % name)
    try:
        ident = "dev.dactyl." + name
        log = D / (name + ".log")
        app = swift_app(name, ident, log, *sign)
        exe = app / "Contents/MacOS/Dactyl"
        say(exe, "status")
        p = subprocess.Popen([str(exe), "post", "k1", "Swift helper", "first body", "/h", "t5"], env=ENV)
        time.sleep(4)
        allow(name)
        try:
            print("  the first post ended with", p.wait(65))
        except subprocess.TimeoutExpired:
            print("  the first post did not end")
            p.kill()
        say(exe, "status")
        say(exe, "post", "k2", "Swift helper", "second body, for t6", "/h", "t6", timeout=70)
        time.sleep(2)
        see(name + "-banner")
        print("  running before the click:\n" + poke("apps", quiet=True))
        press_banner(name)
        print("  log:\n" + (log.read_text() if log.exists() else "none"))
        heading("notices: %s built again, so its hash is another" % name)
        with open(app / "Contents/Resources/log.txt", "a") as f:
            f.write("\n")
        say("codesign", "--force", "-s", "-", *sign, app)
        say("codesign", "-d", "-r-", app)
        say(exe, "status")
        say(exe, "post", "k3", "Swift helper", "after an update", "/h", "t9", timeout=70)
        time.sleep(2)
        see(name + "-updated")
        press_banner(name + "-updated")
        print("  log:\n" + (log.read_text() if log.exists() else "none"))
    except Exception:
        traceback.print_exc(file=sys.stdout)


def notices():
    heading("notices: as it is now, with osascript")
    say("osascript", "-e", 'display notification "body" with title "osascript"')
    time.sleep(3)
    see("osascript")
    applet("applet", APPLESCRIPT, "AppleScript")
    applet("old", OLD_API, "JavaScript", "post")
    applet("new", NEW_API, "JavaScript", "post")
    code, _ = say("xcrun", "swiftc", "-O", "-target", "arm64-apple-macos12.0", HERE / "notifier.swift", "-o", D / "notifier", timeout=300)
    if code == 0:
        say("ls", "-l", D / "notifier")
        helper("swift")
        helper("swiftid", "-r=designated => identifier \"dev.dactyl.swiftid\"")
        heading("notices: provisional, which asks nothing")
        log = D / "quiet.log"
        exe = swift_app("quiet", "dev.dactyl.quiet", log) / "Contents/MacOS/Dactyl"
        say(exe, "post", "q", "Quiet", "body", "/h", "t1", env=dict(ENV, PROVISIONAL="1"), timeout=70)
        say(exe, "status")
        see("quiet")
        print("  log:\n" + (log.read_text() if log.exists() else "none"))
    heading("notices: macos's own log about them")
    say("sh", "-c", "/usr/bin/log show --last 15m --style compact --predicate 'process == \"usernoted\" OR process == \"NotificationCenter\"' 2>/dev/null | grep -i dactyl | tail -n 80",
        timeout=120, limit=16000)


def main():
    if sys.platform != "darwin":
        sys.exit("needs a mac")
    OUT.mkdir(parents=True, exist_ok=True)
    parts.prepare(Path(sys.argv[1]).resolve())
    # the session of the person at the screen, not the scratch home: preferences and prompts are per user
    say("sw_vers")
    say("sh", "-c", "csrutil status; id; launchctl managername; defaults read com.apple.dock persistent-apps | grep -c tile-data")
    say("xcrun", "swiftc", "-O", HERE / "probe.swift", "-o", D / "bin" / "poke", timeout=300)
    icns()
    poke("windows")
    for name, f in (("dock", dock), ("notices", notices)):
        if not sys.argv[3:] or name in sys.argv[3:]:
            began = time.time()
            try:
                f()
            except Exception:
                traceback.print_exc(file=sys.stdout)
            print("\n%s took %.0f s" % (name, time.time() - began), flush=True)
    for line in subprocess.run(["ps", "-ax", "-o", "pid=", "-o", "args="], capture_output=True, text=True).stdout.splitlines():
        if str(D) in line and int(line.split()[0]) != os.getpid():
            try:
                os.kill(int(line.split()[0]), 15)
            except OSError:
                pass
    shutil.rmtree(D, ignore_errors=True)


if __name__ == "__main__":
    main()
