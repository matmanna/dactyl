#!/usr/bin/env python3
# run: python3 clients/linux/tools/test_settings_keys.py
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("merge", ROOT / "clients/linux/setup/merge.py")
merge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge)

OURS = {"command": "mod.open", "args": {"name": "dactyl-settings"}}


def merged(before, times=1):
    with tempfile.TemporaryDirectory() as home:
        path = Path(home) / "keys.json"
        if before is not None:
            path.write_text(json.dumps(before))
        for _ in range(times):
            with contextlib.redirect_stdout(io.StringIO()):
                merge.main(str(ROOT / "clients/linux"), home, False)
        return json.loads(path.read_text())["global"]


class SettingsKey(unittest.TestCase):
    def test_a_new_home_opens_dactyls_settings(self):
        self.assertEqual(merged(None)["ctrl-,"], OURS)

    def test_an_update_moves_herdrs_binding(self):
        before = {"global": {"ctrl-,": "app.settings", "tab.new": "x", "ctrl-shift-t": "tab.new"}}
        self.assertEqual(merged(before)["ctrl-,"], OURS)

    def test_a_key_the_person_changed_stays(self):
        for theirs in ("app.palette", {"command": "mod.open", "args": {"name": "mine"}}, None):
            self.assertEqual(merged({"global": {"ctrl-,": theirs}})["ctrl-,"], theirs)

    def test_other_keys_for_herdrs_settings_stay(self):
        keys = merged({"global": {"f9": "app.settings"}})
        self.assertEqual(keys["f9"], "app.settings")

    def test_running_setup_again_changes_nothing(self):
        self.assertEqual(merged(None, times=2), merged(None))


if __name__ == "__main__":
    unittest.main()
