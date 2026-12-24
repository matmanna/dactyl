#!/usr/bin/env python3
"""clears the colors a program set in its terminal, so the theme's show again

colors.py now PID...     every terminal given, at once
colors.py ready PID...   only shells, each once its prompt is up, so its startup files have run
PID is the first process of a terminal
"""
import os
import sys
import termios
import time

# the 16 colors, then text, background and cursor
CLEAR = b"\x1b]104\x1b\\\x1b]110\x1b\\\x1b]111\x1b\\\x1b]112\x1b\\"
SHELLS = {"bash", "zsh", "fish", "sh", "dash", "ksh", "mksh", "tcsh", "csh", "nu", "elvish", "xonsh"}
WAIT, STEP, STEADY = 15, 0.1, 4


def stat(pid):
    """name, process group, terminal device and that terminal's foreground group"""
    with open(f"/proc/{pid}/stat") as f:
        text = f.read()
    name = text[text.index("(") + 1:text.rindex(")")]
    rest = text[text.rindex(")") + 2:].split()
    return name, int(rest[2]), int(rest[4]), int(rest[5])


def open_tty(pid):
    device = stat(pid)[2]
    if not 136 <= os.major(device) <= 143:
        raise OSError("not a pseudo-terminal")
    path = f"/dev/pts/{(os.major(device) - 136) * 256 + os.minor(device)}"
    # nonblocking, since a terminal paused with ctrl+s would hold the write
    fd = os.open(path, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
    info = os.fstat(fd)
    if info.st_rdev != device or info.st_uid != os.getuid():
        os.close(fd)
        raise OSError("not this person's terminal")
    return fd


def clear(pid):
    fd = open_tty(pid)
    try:
        os.write(fd, CLEAR)
    finally:
        os.close(fd)


def is_shell(pid):
    with open(f"/proc/{pid}/cmdline", "rb") as f:
        argv = f.read().split(b"\0")[1:]
    return stat(pid)[0] in SHELLS and b"-c" not in argv and not any(a[:1] == b"-" and a[1:2] != b"-" and a.endswith(b"c") for a in argv)


def in_front(pid):
    _name, group, _device, front = stat(pid)
    return group == front


def at_prompt(pid):
    """a shell's line editor turns line mode off while it waits for a command"""
    if not in_front(pid):
        return False
    fd = open_tty(pid)
    try:
        return not termios.tcgetattr(fd)[3] & termios.ICANON
    finally:
        os.close(fd)


def when_ready(pids):
    steady = {}
    for pid in pids:
        try:
            if is_shell(pid):
                steady[pid] = 0
        except (OSError, ValueError):
            pass
    end = time.monotonic() + WAIT
    while steady:
        late = time.monotonic() >= end
        for pid in list(steady):
            try:
                steady[pid] = steady[pid] + 1 if at_prompt(pid) else 0
                # a shell with no line editor never leaves line mode
                if steady[pid] >= STEADY or late and in_front(pid):
                    clear(pid)
                elif not late:
                    continue
            except (OSError, ValueError, termios.error):
                pass
            del steady[pid]
        time.sleep(STEP)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("now", "ready") or not all(a.isdigit() for a in argv[1:]):
        sys.exit(__doc__.strip())
    pids = [int(a) for a in argv[1:]]
    if argv[0] == "ready":
        return when_ready(pids)
    for pid in pids:
        try:
            clear(pid)
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    main(sys.argv[1:])
