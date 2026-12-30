#!/usr/bin/env python3
"""Takes the name and the logo of the window app's maker out of its program, by the table in names.json.

usage: names.py check TARGET PROGRAM            whether all of the table is in it as often as it should be
       names.py apply TARGET PROGRAM [NOTICE]   change the program, and write to NOTICE what was changed

it ends with 3 when the program does not hold what the table says, and then changes nothing.

TARGET is a platform as in services/install/app.lock. a program is changed only for the ones under "targets".
a text holds for every platform, or for those in "only". "times" is how often the program has it, 1 when not given.
the compiler keeps the last bytes of some texts in the code, apart from the rest. "tail" says how many: the new
text has to end in the same ones, or in those that an entry with "code", the instruction before them, puts there.
"pictures" are png files in the program, known by the sha256 and size of the old one. the new ones are in assets/.
"""
import hashlib
import json
import os
import struct
import sys
import zlib

TABLE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "names.json")
ASSETS = os.path.join(os.path.dirname(os.path.dirname(TABLE)), "assets")
MOVED = 3
PNG = b"\x89PNG\r\n\x1a\n"
PNG_END = b"\0\0\0\0IEND\xaeB`\x82"
CHANGED = """The program herdr-app in this package is a changed copy, made by Dactyl.

Changed: texts in it that name Herdr or herdr-core, and two pictures of Herdr's logo, which are now Dactyl's
icon. clients/linux/setup/names.json in Dactyl's files lists each old and new text and picture.

Herdr is Copyright its authors and licensed under the Apache License 2.0: see its LICENSE and
THIRD-PARTY-NOTICES.
"""


def table():
    with open(TABLE, encoding="utf-8") as f:
        return json.load(f)


def texts(target):
    """(old, new, how often) for one target, as bytes of the same length"""
    out = []
    for entry in table()["texts"]:
        if target not in entry.get("only", [target]):
            continue
        old, new = entry["old"].encode(), entry["new"].encode()
        if len(new) > len(old):
            sys.exit(f"names: the new text is longer: {entry['new']}")
        # the program holds each text with its length
        code = bytes.fromhex(entry.get("code", ""))
        out.append((code + old, code + new.ljust(len(old)), entry.get("times", 1)))
    return out


def filled(png, size):
    """the same picture in size bytes: a chunk that decoders skip takes the room that is left"""
    room = size - len(png) - 12
    if room < 0 or not png.startswith(PNG) or not png.endswith(PNG_END):
        sys.exit("names: a new picture is not a png file that fits in the old one's place")
    chunk = b"fiLl" + bytes(room)
    return png[:-12] + struct.pack(">I", room) + chunk + struct.pack(">I", zlib.crc32(chunk)) + PNG_END


def pictures(program):
    """(where it is shown, place in the program, new bytes) for each time it holds an old picture"""
    starts, at = [], program.find(PNG)
    while at >= 0:
        starts.append(at)
        at = program.find(PNG, at + 1)
    out = []
    for entry in table()["pictures"]:
        with open(os.path.join(ASSETS, entry["new"]), "rb") as f:
            new = f.read()
        if hashlib.sha256(new).hexdigest() != entry["sha256"]:
            sys.exit(f"names: assets/{entry['new']} is not the picture in the table")
        new = filled(new, entry["size"])
        out += [(entry["where"], at, new) for at in starts if hashlib.sha256(program[at:at + entry["size"]]).hexdigest() == entry["old"]]
    return out


def renamed(program, target):
    found, shown = texts(target), pictures(program)
    moved = [old.decode(errors="replace") for old, _, times in found if program.count(old) != times]
    at = [where for where, _, _ in shown]
    moved += [f"the picture of {entry['where']}" for entry in table()["pictures"] if at.count(entry["where"]) != 1]
    if moved:
        print("names: these texts and pictures of the window app are not where they were:\n  " + "\n  ".join(moved), file=sys.stderr)
        sys.exit(MOVED)
    for _, place, new in shown:
        program = program[:place] + new + program[place + len(new):]
    for old, new, _ in found:
        program = program.replace(old, new)
    return program


def main():
    action, target, path, *notice = sys.argv[1:] if len(sys.argv) > 3 else ("", "", "")
    if action not in ("check", "apply"):
        sys.exit(__doc__)
    if target not in table()["targets"]:
        return
    with open(path, "rb") as f:
        program = renamed(f.read(), target)
    if action == "check":
        return
    try:
        with open(path + ".new", "wb") as f:
            f.write(program)
        os.chmod(path + ".new", os.stat(path).st_mode & 0o777)
        for name in notice:
            os.makedirs(os.path.dirname(os.path.abspath(name)), exist_ok=True)
            with open(name, "w") as f:
                f.write(CHANGED)
        # last, so a changed program always has its notice
        os.replace(path + ".new", path)
    except OSError:
        for name in (path + ".new", *notice):
            if os.path.isfile(name):
                os.remove(name)
        raise


if __name__ == "__main__":
    main()
