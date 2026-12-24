#!/usr/bin/env python3
"""disk and memory meter. options: {"paths": ["/"], "demo": true}. demo shows made-up numbers"""
import json
import os
import select
import shutil
import sys
import termios
import tty

GIB = 1 << 30


def memory():
    with open("/proc/meminfo") as f:
        found = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}
    return found["MemTotal"] - found["MemAvailable"], found["MemTotal"]


def rows(options):
    if options.get("demo"):
        return [("memory", 11 * GIB, 32 * GIB), ("/", 212 * GIB, 480 * GIB), ("/data", 1710 * GIB, 1860 * GIB)]
    out = [("memory", *memory())]
    for path in options.get("paths") or ["/"]:
        try:
            use = shutil.disk_usage(os.path.expanduser(str(path)))
            out.append((str(path), use.used, use.total))
        except OSError:
            out.append((str(path), 0, 0))
    return out


def draw(options):
    width = shutil.get_terminal_size().columns
    bar = max(10, min(40, width - 36))
    lines = ["\x1b[1mDisk and memory\x1b[0m", ""]
    for name, used, total in rows(options):
        if not total:
            lines.append("  %-10s not found" % name[:10])
            continue
        share = used / total
        filled = round(share * bar)
        colour = "31" if share > 0.9 else "36"
        lines.append("  %-10s \x1b[%sm%s\x1b[0m%s %3d%%  %.0f of %.0f GiB" % (
            name[:10], colour, "#" * filled, "-" * (bar - filled), round(share * 100), used / GIB, total / GIB))
    lines += ["", "\x1b[2mq quit\x1b[0m"]
    sys.stdout.write("\x1b[H" + "".join(line + "\x1b[K\r\n" for line in lines) + "\x1b[J")
    sys.stdout.flush()


def main():
    options = json.loads(os.environ.get("DACTYL_BLOCK_OPTIONS") or "{}")
    old = termios.tcgetattr(0)
    tty.setcbreak(0)
    sys.stdout.write("\x1b[?25l\x1b[2J")
    try:
        while True:
            draw(options)
            if select.select([0], [], [], 2)[0] and os.read(0, 1) in (b"q", b""):
                return
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, old)
        sys.stdout.write("\x1b[?25h")


if __name__ == "__main__":
    main()
