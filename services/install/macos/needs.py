#!/usr/bin/env python3
"""Checks that programs run on a version of macos.

usage: needs.py VERSION PROGRAM...    prints the oldest macos each one runs on, and fails when that is newer than VERSION

it is the higher of what the linker wrote into the program and LSMinimumSystemVersion of the app around it.
"""
import os
import plistlib
import struct
import sys

LC_BUILD_VERSION = 0x32


def order(version):
    return tuple(int(part) for part in (version + ".0").split(".")[:2])


def linked(path):
    with open(path, "rb") as f:
        head = f.read(32)
        if len(head) < 32 or head[:4] != b"\xcf\xfa\xed\xfe":
            sys.exit(f"needs: {path} is not a program for macos")
        count, size = struct.unpack("<2I", head[16:24])
        commands = f.read(size)
    at = 0
    for _ in range(count):
        kind, length = struct.unpack_from("<2I", commands, at)
        if kind == LC_BUILD_VERSION:
            oldest = struct.unpack_from("<I", commands, at + 12)[0]
            return f"{oldest >> 16}.{oldest >> 8 & 255}"
        at += length
    sys.exit(f"needs: {path} does not say which macos it is for")


def oldest(path):
    needs = [linked(path)]
    plist = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), "Info.plist")
    if os.path.isfile(plist):
        with open(plist, "rb") as f:
            needs.append(plistlib.load(f).get("LSMinimumSystemVersion", "0"))
    return max(needs, key=order)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    newer = False
    for path in sys.argv[2:]:
        needs = oldest(path)
        print(f"{path}: macos {needs}")
        newer = newer or order(needs) > order(sys.argv[1])
    if newer:
        sys.exit(f"needs: not all of these run on macos {sys.argv[1]}")


if __name__ == "__main__":
    main()
