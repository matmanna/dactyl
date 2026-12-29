#!/usr/bin/env python3
"""run: python3 clients/linux/tools/test_colors.py"""
import fcntl
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "mods" / "dactyl-topbar" / "colors.py"
CLEARED = b"\x1b]104\x1b\\\x1b]110\x1b\\\x1b]111\x1b\\\x1b]112\x1b\\"
SET = "\\e]11;#203040\\a"


@unittest.skipUnless(sys.platform in ("linux", "darwin") and shutil.which("bash"), "needs linux or macos, and bash")
class Colors(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.started = []

    def tearDown(self):
        for proc, master in self.started:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            os.close(master)
        self.home.cleanup()

    def start(self, *argv):
        master, slave = os.openpty()
        proc = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                env={"PATH": os.environ["PATH"], "HOME": self.home.name, "TERM": "xterm-256color"},
                                preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(slave)
        self.started.append((proc, master))
        return proc.pid, master

    def shell(self, rc):
        path = Path(self.home.name, "rc")
        path.write_text(rc)
        return self.start("bash", "--rcfile", str(path), "-i")

    def read(self, master, seconds=0.3):
        out, end = b"", time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if select.select([master], [], [], left)[0]:
                out += os.read(master, 4096)
        return out

    def run_script(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=25)

    def test_a_new_shell_is_cleared_after_its_startup_file(self):
        pid, master = self.shell(f"sleep 0.8; printf '{SET}'; PS1='ready '")
        self.assertEqual(self.run_script("ready", pid).returncode, 0)
        out = self.read(master)
        self.assertGreater(out.find(CLEARED), out.find(b"\x1b]11;#203040"))
        self.assertIn(b"ready ", out[:out.find(CLEARED)])

    def test_nothing_is_typed_into_the_shell(self):
        pid, master = self.shell("PS1='ready '")
        self.run_script("ready", pid)
        self.read(master)
        os.write(master, b"echo [$?]\n")
        self.assertIn(b"[0]", self.read(master, 0.6))

    def test_a_program_that_is_not_a_shell_is_left_alone_when_new(self):
        pid, master = self.start("sleep", "20")
        command, second = self.start("bash", "-c", "stty -icanon; sleep 20; true")
        begin = time.monotonic()
        self.run_script("ready", pid, command)
        self.assertLess(time.monotonic() - begin, 5)
        self.assertNotIn(b"\x1b]", self.read(master) + self.read(second))

    def test_a_theme_change_clears_every_terminal(self):
        pid, master = self.start("sleep", "20")
        other, second = self.shell("PS1='ready '")
        self.assertEqual(self.run_script("now", pid, other).returncode, 0)
        self.assertIn(CLEARED, self.read(master))
        self.assertIn(CLEARED, self.read(second))

    def test_a_process_with_no_terminal_or_gone_is_skipped(self):
        quiet = subprocess.Popen(["sleep", "20"], start_new_session=True, stdin=subprocess.DEVNULL)
        pid, master = self.start("sleep", "20")
        try:
            r = self.run_script("now", quiet.pid, 2**22 + 5, pid)
        finally:
            quiet.kill()
            quiet.wait()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn(CLEARED, self.read(master))


if __name__ == "__main__":
    unittest.main()
