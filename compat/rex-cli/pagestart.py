"""Starts a page program in a new pane, in this process: pagestart.py PROGRAM ARGS...

A program that asks about images before a window shows its pane is told there are none, and many then
end. So this asks first, and starts the program once the answer is yes or WAIT seconds have passed."""
import fcntl
import os
import re
import select
import subprocess
import sys
import termios
import time
import tty

WAIT = 2
ASK = b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b[c"


REPLY = re.compile(rb"\x1b_G[^\x1b]*\x1b\\\\|\x1b\[\?[0-9;]*c")
DONE = re.compile(rb"\x1b\[\?[0-9;]*c")


def shows_images(fd):
    """(the terminal's answer to one question, whether it answered at all, what else was typed).
    the reply to the second half ends it"""
    os.write(fd, ASK)
    got = b""
    while not DONE.search(got) and select.select([fd], [], [], 0.5)[0]:
        # no further than the answer: what was typed after it is the program's
        got += os.read(fd, 1)
    return b"_Gi=31;OK" in got, bool(DONE.search(got)), REPLY.sub(b"", got)


def put_back(fd, typed):
    """keys read with an answer go to the program, where the system still lets a program do that"""
    try:
        for byte in typed:
            fcntl.ioctl(fd, termios.TIOCSTI, bytes([byte]))
    except OSError:
        pass


def wait_for_window(fd):
    before = termios.tcgetattr(fd)
    until = time.monotonic() + WAIT
    answered, typed = True, b""
    try:
        tty.setcbreak(fd, termios.TCSADRAIN)
        while True:
            shows, answered, more = shows_images(fd)
            typed += more
            if shows or time.monotonic() >= until:
                break
            time.sleep(0.03)
    finally:
        # an answer that is still to come is not for the program. keys that wait are
        termios.tcsetattr(fd, termios.TCSADRAIN if answered else termios.TCSAFLUSH, before)
        put_back(fd, typed)


def main(argv):
    said = None
    if os.environ.get("DC_TERMINAL_ID"):
        # exec keeps the process id, so this still holds for the program
        said = subprocess.Popen([sys.executable, "-B", os.path.join(os.path.dirname(os.path.realpath(__file__)), "dactyl"), "page", "state", "ready"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.isatty(0) and os.isatty(1):
        wait_for_window(0)
    if said:
        try:
            said.wait(5)
        except subprocess.TimeoutExpired:
            said.kill()
            said.wait()
    try:
        os.execv(argv[0], argv)
    except OSError as e:
        sys.exit(f"{argv[0]}: {e.strerror}")


if __name__ == "__main__":
    main(sys.argv[1:])
