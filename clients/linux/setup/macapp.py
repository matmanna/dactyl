#!/usr/bin/env python3
"""Makes Dactyl.app for macos out of the window app: its name, its icon, what it is started with, and a signature made on this machine.

usage: macapp.py check PROGRAM                      whether the texts and pictures of names.json are in it
       macapp.py mark SUM [KEY=VALUE]...            a name for what build would make out of the download with this sha256
       macapp.py has APP [MARK]                     whether APP was made here, and with this mark
       macapp.py build HERDR.app OUT.app MARK [KEY=VALUE]...
                                                    KEY=VALUE is the environment macos starts it with.
                                                    it ends with 3 when the program does not hold what names.json says,
                                                    and with 4 when changing it failed: OUT.app is made then too, with
                                                    the program as it came. after a 4 it does not have MARK
"""
import hashlib
import os
import plistlib
import subprocess
import sys
import tempfile

# python3 -I leaves the script's own folder out
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.dont_write_bytecode = True
import names  # noqa: E402

TARGET = "macos-aarch64"
IDENTIFIER = "dev.dactyl.app"
ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "assets", "dactyl.icns")
MOVED, FAILED = names.MOVED, 4
CHANGED = """This is a changed copy of Herdr.app, made on this machine by Dactyl's installer.

Changed: the name, identifier, icon, start environment and permission texts in Info.plist, the
name of the program file, and the code signature.
%s
Herdr is Copyright its authors and licensed under the Apache License 2.0: see LICENSE and
THIRD-PARTY-NOTICES in this folder.
"""
IN_PROGRAM = """Also changed: texts in the program that name Herdr or herdr-core, and two pictures of Herdr's logo, which
are now Dactyl's icon. clients/linux/setup/names.json in Dactyl's files lists each old and new one.
"""


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, body):
    with open(path, "wb") as f:
        f.write(body)


def mark(app_sum, environment):
    made = hashlib.sha256()
    # PATH holds where python3 is, which differs between two shells of the same person
    kept = sorted(e for e in environment if not e.startswith("PATH="))
    for part in (read(os.path.realpath(__file__)), read(names.__file__), read(names.TABLE), read(ICON), "\n".join([app_sum, *kept]).encode()):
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


def changed(program):
    try:
        return names.renamed(program, TARGET), 0
    except SystemExit as e:
        if e.code == names.MOVED:
            return program, MOVED
        print(e.code, file=sys.stderr)
    except OSError as e:
        print(e, file=sys.stderr)
    return program, FAILED


def build(source, out, name, environment):
    entitlements = codesign("-d", "--entitlements", "-", "--xml", source)
    contents = os.path.join(source, "Contents")
    resources = os.path.join(contents, "Resources")
    plist = os.path.join(contents, "Info.plist")
    info = plistlib.loads(read(plist))
    old = os.path.join(contents, "MacOS", info["CFBundleExecutable"])
    program = os.path.join(contents, "MacOS", "Dactyl")
    body, result = changed(read(old))
    # a new file: macos remembers the signature of one that was changed in place
    write(program + ".new", body)
    os.chmod(program + ".new", 0o755)
    os.unlink(old)
    os.rename(program + ".new", program)
    os.unlink(os.path.join(resources, info["CFBundleIconFile"] + ".icns"))
    write(os.path.join(resources, "Dactyl.icns"), read(ICON))
    write(os.path.join(resources, "CHANGED"), (CHANGED % ("" if result else IN_PROGRAM)).encode())
    info = {k: v.replace("Herdr", "Dactyl") if k.endswith("UsageDescription") else v for k, v in info.items()}
    info.update(CFBundleName="Dactyl", CFBundleDisplayName="Dactyl", CFBundleIdentifier=IDENTIFIER, CFBundleExecutable="Dactyl",
                CFBundleIconFile="Dactyl", LSEnvironment=dict(e.split("=", 1) for e in environment), DactylBuild="to be made again" if result == FAILED else name)
    write(plist, plistlib.dumps(info))
    with tempfile.NamedTemporaryFile(suffix=".plist") as f:
        f.write(entitlements)
        f.flush()
        codesign("--force", "--sign", "-", "--options", "runtime", *(["--entitlements", f.name] if entitlements.strip() else []), source)
    codesign("--verify", "--strict", source)
    os.rename(source, out)
    return result


def main():
    action, *rest = sys.argv[1:]
    if action == "check":
        names.renamed(read(rest[0]), TARGET)
    elif action == "mark":
        print(mark(rest[0], rest[1:]))
    elif action == "has":
        sys.exit(not has(*rest))
    elif action == "build":
        sys.exit(build(rest[0], rest[1], rest[2], rest[3:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
