"""Starts a page program in a new pane, in this process: pagestart.py PROGRAM ARGS...

A program that asks about images before a window shows its pane is told there are none, and many then
end. So this asks first, and starts the program once the answer is yes or WAIT seconds have passed."""
import os
import select
import subprocess
import sys
import termios
import time
import tty

WAIT = 2
ASK = b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b[c"


def shows_images(fd):
    """the terminal's answer to one question. the reply to the second half ends it"""
    os.write(fd, ASK)
    got = b""
    while not (b"\x1b[?" in got and got.endswith(b"c")) and select.select([fd], [], [], 0.5)[0]:
        got += os.read(fd, 4096)
    return b"_Gi=31;OK" in got


def wait_for_window(fd):
    before = termios.tcgetattr(fd)
    until = time.monotonic() + WAIT
    try:
        tty.setcbreak(fd)
        while not shows_images(fd) and time.monotonic() < until:
            time.sleep(0.03)
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, before)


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
