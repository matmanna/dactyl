#!/usr/bin/env python3
"""run: python3 clients/linux/tools/test_coreconfig.py"""
import importlib.util
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "mods" / "dactyl-settings" / "coreconfig.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("coreconfig", SCRIPT)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

FILE = '''# mine
restore_screen = true  # keep this
future_key = { a = 1 }

# dev servers
[[resume.rule]]
match = ["npm", "run", "*"]
action = "relaunch"

[other]
history_mb = 1
'''


@unittest.skipIf(c.tomllib is None, "needs python 3.11")
class Edit(unittest.TestCase):
    def test_changes_one_key_and_keeps_the_rest(self):
        out = c.edit(FILE, "restore_screen", False)
        self.assertEqual(out, FILE.replace("restore_screen = true  # keep this", "restore_screen = false  # keep this"))

    def test_adds_a_key_before_the_first_table_and_takes_it_out_again(self):
        out = c.edit(FILE, "history_mb", 25)
        self.assertEqual(c.tomllib.loads(out)["history_mb"], 25)
        self.assertEqual(c.tomllib.loads(out)["other"], {"history_mb": 1})
        self.assertEqual(c.edit(out, "history_mb", None), FILE)

    def test_a_value_over_several_lines(self):
        text = 'shell = [\n  "bash",\n  "-l",\n]\n'
        self.assertEqual(c.edit(text, "shell", ["/bin/fish"]), 'shell = ["/bin/fish"]\n')
        self.assertEqual(c.edit(text, "shell", None), "")

    def test_stops_restarts_with_a_first_rule_and_undoes_it(self):
        off = c.edit(FILE, "relaunch", False)
        self.assertEqual(c.tomllib.loads(off)["resume"]["rule"][0], c.NEVER)
        self.assertEqual(c.edit(off, "relaunch", False), off)
        self.assertEqual(c.edit(off, "relaunch", True), FILE)
        empty = c.edit("", "relaunch", False)
        self.assertEqual(c.tomllib.loads(c.edit(empty, "relaunch", True)), {})

    def test_refuses_what_it_cannot_change(self):
        with self.assertRaises(ValueError):
            c.edit('resume = { rule = [{ match = ["a"], action = "relaunch" }] }\n', "relaunch", False)

    def test_the_command_keeps_links_and_modes_and_leaves_a_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp, "dotfiles.toml")
            real.write_text(FILE)
            real.chmod(0o600)
            link = Path(tmp, "dactyl-core", "config.toml")
            link.parent.mkdir()
            link.symlink_to(real)
            run = lambda *a: subprocess.run([sys.executable, "-I", str(SCRIPT), *a], env={**os.environ, "XDG_CONFIG_HOME": tmp},
                                            capture_output=True, text=True)
            self.assertEqual(run("set", "history_mb", "10").returncode, 0)
            self.assertTrue(link.is_symlink())
            self.assertEqual(stat.S_IMODE(real.stat().st_mode), 0o600)
            self.assertIn("history_mb = 10\n", real.read_text())
            real.write_text("restore_screen = \n")
            self.assertNotEqual(run("set", "history_mb", "10").returncode, 0)
            self.assertEqual(real.read_text(), "restore_screen = \n")
            self.assertIn('"error"', run("get").stdout)
            self.assertEqual(sorted(os.listdir(link.parent)), ["config.toml"])


if __name__ == "__main__":
    unittest.main()
