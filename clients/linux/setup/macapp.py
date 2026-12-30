#!/usr/bin/env python3
"""Makes Dactyl.app for macos out of the window app: its name, its icon, what it is started with, and a signature made on this machine.

usage: macapp.py check PROGRAM                      whether the menu texts to change are in it, once
       macapp.py mark SUM [KEY=VALUE]...            a name for what build would make out of the download with this sha256
       macapp.py has APP [MARK]                     whether APP was made here, and with this mark
       macapp.py build HERDR.app OUT.app MARK [KEY=VALUE]...
                                                    KEY=VALUE is the environment macos starts it with
"""
import hashlib
import os
import plistlib
import subprocess
import sys
import tempfile

IDENTIFIER = "dev.dactyl.app"
ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "assets", "dactyl.icns")
# the program holds these texts with their length, so a new one is as long. what is around a text makes it the only one
TEXTS = (
    (b"Hide HerdrHide Others", b"Hide      Hide Others"),
    (b"OthersQuit Herdr", b"OthersQuit      "),
    (b"Welcome to HerdrSend Feedback", b"Show the WelcomeSend Feedback"),
)
CHANGED = """This is a changed copy of Herdr.app, made on this machine by Dactyl's installer.

Changed: the name, identifier, icon, start environment and permission texts in Info.plist, the
name of the program file, three menu texts in the program, and the code signature.

Herdr is Copyright its authors and licensed under the Apache License 2.0: see LICENSE and
THIRD-PARTY-NOTICES in this folder.
"""


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, body):
    with open(path, "wb") as f:
        f.write(body)


def renamed(program):
    made = program
    for old, new in TEXTS:
        if program.count(old) != 1 or len(old) != len(new):
            sys.exit("macapp: this window app does not have the text %r once" % old.decode())
        made = made.replace(old, new)
    return made


def mark(app_sum, environment):
    made = hashlib.sha256()
    # PATH holds where python3 is, which differs between two shells of the same person
    kept = sorted(e for e in environment if not e.startswith("PATH="))
    for part in (read(os.path.realpath(__file__)), read(ICON), "\n".join([app_sum, *kept]).encode()):
        made.update(hashlib.sha256(part).digest())
    return made.hexdigest()


def has(app, wanted=None):
    try:
        info = plistlib.loads(read(os.path.join(app, "Contents", "Info.plist")))
    except (OSError, ValueError, plistlib.InvalidFileException):
        return False
    # another app may use the identifier: only build writes the other two
    ours = info.get("CFBundleIdentifier") == IDENTIFIER and info.get("DactylBuild") and os.path.isfile(os.path.join(app, "Contents", "Resources", "CHANGED"))
    return bool(ours) and wanted in (None, info["DactylBuild"])


def codesign(*args):
    try:
        return subprocess.run(["codesign", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        said = getattr(e, "stderr", b"") or b""
        sys.exit("macapp: cannot sign Dactyl.app. apple's command line tools may be missing: xcode-select --install\n%s%s" % (said.decode(errors="replace"), e))


def build(source, out, name, environment):
    entitlements = codesign("-d", "--entitlements", "-", "--xml", source)
    contents = os.path.join(source, "Contents")
    resources = os.path.join(contents, "Resources")
    plist = os.path.join(contents, "Info.plist")
    info = plistlib.loads(read(plist))
    old = os.path.join(contents, "MacOS", info["CFBundleExecutable"])
    program = os.path.join(contents, "MacOS", "Dactyl")
    # a new file: macos remembers the signature of one that was changed in place
    write(program + ".new", renamed(read(old)))
    os.chmod(program + ".new", 0o755)
    os.unlink(old)
    os.rename(program + ".new", program)
    os.unlink(os.path.join(resources, info["CFBundleIconFile"] + ".icns"))
    write(os.path.join(resources, "Dactyl.icns"), read(ICON))
    write(os.path.join(resources, "CHANGED"), CHANGED.encode())
    info = {k: v.replace("Herdr", "Dactyl") if k.endswith("UsageDescription") else v for k, v in info.items()}
    info.update(CFBundleName="Dactyl", CFBundleDisplayName="Dactyl", CFBundleIdentifier=IDENTIFIER, CFBundleExecutable="Dactyl",
                CFBundleIconFile="Dactyl", LSEnvironment=dict(e.split("=", 1) for e in environment), DactylBuild=name)
    write(plist, plistlib.dumps(info))
    with tempfile.NamedTemporaryFile(suffix=".plist") as f:
        f.write(entitlements)
        f.flush()
        codesign("--force", "--sign", "-", "--options", "runtime", *(["--entitlements", f.name] if entitlements.strip() else []), source)
    codesign("--verify", "--strict", source)
    os.rename(source, out)


def main():
    action, *rest = sys.argv[1:]
    if action == "check":
        renamed(read(rest[0]))
    elif action == "mark":
        print(mark(rest[0], rest[1:]))
    elif action == "has":
        sys.exit(not has(*rest))
    elif action == "build":
        build(rest[0], rest[1], rest[2], rest[3:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
