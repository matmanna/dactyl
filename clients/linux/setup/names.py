#!/usr/bin/env python3
"""Takes the name of the window app's maker out of the texts inside its program, by the table in names.json.

usage: names.py check TARGET PROGRAM            whether every text of the table is in it as often as it should be
       names.py apply TARGET PROGRAM [NOTICE]   change the texts, and write to NOTICE what was changed

TARGET is a platform as in services/install/app.lock. a program is changed only for the ones under "targets".
a text holds for every platform, or for those in "only". "times" is how often the program has it, 1 when not given.
the compiler keeps the last bytes of some texts in the code, apart from the rest. "tail" says how many: the new
text has to end in the same ones, or in those that an entry with "code", the instruction before them, puts there.
"""
import json
import os
import sys

TABLE = os.path.join(os.path.dirname(os.path.realpath(__file__)), "names.json")
CHANGED = """The program herdr-app in this package is a changed copy, made by Dactyl.

Changed: texts in it that name Herdr or herdr-core. clients/linux/setup/names.json in Dactyl's files lists
each old and new text.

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


def renamed(program, target):
    found = texts(target)
    moved = [old.decode(errors="replace") for old, _, times in found if program.count(old) != times]
    if moved:
        sys.exit("names: these texts of the window app are not where they were:\n  " + "\n  ".join(moved))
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
    with open(path + ".new", "wb") as f:
        f.write(program)
    os.chmod(path + ".new", os.stat(path).st_mode & 0o777)
    os.replace(path + ".new", path)
    for name in notice:
        os.makedirs(os.path.dirname(os.path.abspath(name)), exist_ok=True)
        with open(name, "w") as f:
            f.write(CHANGED)


if __name__ == "__main__":
    main()
