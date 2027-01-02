#!/usr/bin/env python3
# run: python3 clients/linux/tools/test_settings_keys.py
import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
CLIENT = ROOT / "clients/linux"
spec = importlib.util.spec_from_file_location("merge", CLIENT / "setup/merge.py")
merge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge)

SHIPPED = json.loads((CLIENT / "keys.json").read_text())
SETTINGS = {"command": "mod.open", "args": {"name": "dactyl-settings"}}
SPLIT = "pane.split:right"
DACTYL = ("layout:dactyl", "layout:dactyl-glass", "layout:dactyl-frost")
ADDED = (("global", "ctrl-shift-r"), ("global", "ctrl-alt-t"), ("global", "ctrl-alt-shift-h"),
         ("terminal", "ctrl-shift-backspace"), ("terminal", "ctrl-alt-home"), ("terminal", "ctrl-alt-end"))


class Home(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name)
        self.home = root / "home"
        self.src = root / "src"
        self.home.mkdir()
        self.src.mkdir()
        for name in ("keys.json", "programs.json", "key-presets.json"):
            shutil.copy(CLIENT / name, self.src / name)

    def install(self):
        with contextlib.redirect_stdout(io.StringIO()):
            merge.main(str(self.src), str(self.home), False)
        return self.keys()

    def keys(self):
        return json.loads((self.home / "keys.json").read_text())


class Keys(Home):
    def write(self, keys):
        (self.home / "keys.json").write_text(json.dumps(keys))

    def ship(self, scope, key, value):
        """a later release with another default"""
        keys = json.loads((self.src / "keys.json").read_text())
        keys.setdefault(scope, {})[key] = value
        (self.src / "keys.json").write_text(json.dumps(keys))

    def old_home(self):
        """as the releases before the record left it"""
        keys = self.install()
        keys["global"]["ctrl-,"] = "app.settings"
        self.write(keys)
        (self.home / "dactyl/keys-shipped.json").unlink()
        return keys

    def test_a_fresh_home_gets_every_key(self):
        keys = self.install()
        for scope, binds in SHIPPED.items():
            for key, value in binds.items():
                self.assertEqual(keys[scope][key], value, (scope, key))

    def test_an_untouched_old_home_gets_dactyls_settings(self):
        self.old_home()
        self.assertEqual(self.install()["global"]["ctrl-,"], SETTINGS)

    def test_keys_changed_in_an_old_home_stay(self):
        keys = self.old_home()
        keys["global"]["ctrl-,"] = "app.palette"
        keys["global"]["ctrl-shift-d"] = "tab.new"
        keys["layout:dactyl"]["ctrl-shift-x"] = "pane.zoom"
        keys["global"]["f9"] = "app.settings"
        keys["mod:mine"] = {"x": "mine.go"}
        self.write(keys)
        after = self.install()
        self.assertEqual(after["global"]["ctrl-,"], "app.palette")
        self.assertEqual(after["global"]["ctrl-shift-d"], "tab.new")
        self.assertEqual(after["layout:dactyl"]["ctrl-shift-x"], "pane.zoom")
        self.assertEqual(after["global"]["f9"], "app.settings")
        self.assertEqual(after["mod:mine"], {"x": "mine.go"})

    def test_changed_keys_stay_through_later_releases(self):
        keys = self.install()
        keys["global"]["ctrl-shift-d"] = "tab.new"
        keys["global"]["ctrl-,"] = "app.settings"
        keys["terminal"]["shift-pageup"] = None
        self.write(keys)
        self.ship("global", "ctrl-shift-d", "pane.zoom")
        after = self.install()
        self.assertEqual(after["global"]["ctrl-shift-d"], "tab.new")
        self.assertEqual(after["global"]["ctrl-,"], "app.settings")
        self.assertIsNone(after["terminal"]["shift-pageup"])

    def test_the_key_to_the_windows_own_layouts_goes(self):
        switch = "layout.switch"
        self.assertNotIn(switch, self.install()["global"].values())
        self.assertNotIn(switch, json.loads((self.home / "dactyl/keys-default.json").read_text())["global"].values())
        # as an install before this one left it
        keys = self.keys()
        keys["global"]["ctrl-shift-l"] = switch
        self.write(keys)
        shipped = self.home / "dactyl/keys-shipped.json"
        record = json.loads(shipped.read_text())
        record["global"]["ctrl-shift-l"] = switch
        shipped.write_text(json.dumps(record))
        self.assertNotIn("ctrl-shift-l", self.install()["global"])
        # a home from before the record, updated once by a release that had one
        keys = self.keys()
        keys["global"]["ctrl-shift-l"] = switch
        self.write(keys)
        record = json.loads(shipped.read_text())
        del record["global"]["ctrl-shift-l"]
        shipped.write_text(json.dumps(record))
        self.assertNotIn("ctrl-shift-l", self.install()["global"])
        # bound again by the person, or to something else
        for value in (switch, "pane.zoom"):
            keys = self.keys()
            keys["global"]["ctrl-shift-l"] = value
            self.write(keys)
            self.assertEqual(self.install()["global"]["ctrl-shift-l"], value)

    def test_a_deleted_key_stays_deleted(self):
        keys = self.install()
        del keys["global"]["ctrl-,"]
        del keys["global"]["ctrl-0"]
        del keys["global"]["ctrl-shift-t"]
        del keys["layout:dactyl-glass"]["menu"]
        self.write(keys)
        after = self.install()
        after = self.install()
        for scope, key in (("global", "ctrl-,"), ("global", "ctrl-0"), ("global", "ctrl-shift-t"), ("layout:dactyl-glass", "menu")):
            self.assertNotIn(key, after[scope])

    def test_changes_from_the_keyboard_settings_survive_an_update(self):
        keys = self.install()
        # a key moved, one removed from every dactyl layout, one added, and one given to another action
        del keys["global"]["ctrl-shift-enter"]
        keys["global"]["ctrl-alt-9"] = "pane.zoom"
        for layout in ("dactyl", "dactyl-glass", "dactyl-frost"):
            del keys[f"layout:{layout}"]["ctrl-shift-w"]
        del keys["global"]["ctrl-shift-w"]
        keys["global"]["ctrl-shift-t"] = "pane.rename"
        keys["mod:editor"] = {"ctrl-s": "editor.save"}
        self.write(keys)
        self.ship("global", "f8", SPLIT)
        after = self.install()
        self.assertNotIn("ctrl-shift-enter", after["global"])
        self.assertNotIn("ctrl-shift-w", after["global"])
        self.assertNotIn("ctrl-shift-w", after["layout:dactyl"])
        self.assertEqual(after["global"]["ctrl-alt-9"], "pane.zoom")
        self.assertEqual(after["global"]["ctrl-shift-t"], "pane.rename")
        self.assertEqual(after["mod:editor"], {"ctrl-s": "editor.save"})
        self.assertEqual(after["global"]["f8"], SPLIT)

    def test_the_shipped_keys_are_written_to_compare_with(self):
        keys = self.install()
        del keys["global"]["ctrl-shift-enter"]
        self.write(keys)
        self.install()
        defaults = json.loads((self.home / "dactyl/keys-default.json").read_text())
        self.assertEqual(defaults["global"]["ctrl-shift-enter"], "pane.zoom")
        self.assertEqual(defaults["global"]["ctrl-shift-t"], "tab.new")

    def test_a_new_default_reaches_untouched_keys(self):
        self.install()
        self.ship("global", "ctrl-shift-d", "pane.zoom")
        self.ship("global", "f8", SPLIT)
        self.ship("layout:dactyl", "shift-f10", "app.help")
        after = self.install()
        self.assertEqual(after["global"]["ctrl-shift-d"], "pane.zoom")
        self.assertEqual(after["global"]["f8"], SPLIT)
        self.assertEqual(after["layout:dactyl"]["shift-f10"], "app.help")

    def test_a_new_default_reaches_an_old_home(self):
        self.old_home()
        self.ship("global", "ctrl-shift-d", "pane.zoom")
        with mock.patch.dict(merge.EARLIER, {("global", "ctrl-shift-d"): [SPLIT]}):
            self.assertEqual(self.install()["global"]["ctrl-shift-d"], "pane.zoom")

    def before_rex_close(self):
        """a home from the release where ctrl-shift-w closed the tab and these keys did nothing"""
        now = json.loads((self.src / "keys.json").read_text())
        then = json.loads(json.dumps(now))
        for layout in DACTYL:
            then[layout]["ctrl-shift-w"] = "dactyl-topbar.close_tab"
        for scope, key in ADDED:
            del then[scope][key]
        (self.src / "keys.json").write_text(json.dumps(then))
        keys = self.install()
        (self.src / "keys.json").write_text(json.dumps(now))
        return keys

    def test_an_update_brings_the_new_keys(self):
        for recorded in (True, False):
            keys = self.before_rex_close()
            self.assertNotIn("ctrl-alt-t", keys["global"])
            if not recorded:
                (self.home / "dactyl/keys-shipped.json").unlink()
            after = self.install()
            for layout in DACTYL:
                self.assertEqual(after[layout]["ctrl-shift-w"], "dactyl-topbar.close")
                self.assertEqual(after[layout]["ctrl-alt-w"], "dactyl-topbar.close_tab")
            for scope, key in ADDED:
                self.assertEqual(after[scope][key], SHIPPED[scope][key])
            shutil.rmtree(self.home)
            self.home.mkdir()

    def test_an_update_leaves_the_persons_own_keys(self):
        keys = self.before_rex_close()
        for layout in DACTYL:
            keys[layout]["ctrl-shift-w"] = "dactyl-topbar.close_pane"
        keys["global"]["ctrl-shift-r"] = "tab.rename"
        keys["global"]["shift-ctrl-backspace"] = "tab.new"
        keys["global"]["ctrl-alt-home"] = "dactyl-topbar.rex_key-key-ctrl-alt-home"
        keys["global"]["ctrl-alt-t x"] = "dactyl-topbar.rex_key-key-ctrl-alt-t-x"
        self.write(keys)
        for _ in range(2):
            after = self.install()
            for layout in DACTYL:
                self.assertEqual(after[layout]["ctrl-shift-w"], "dactyl-topbar.close_pane")
            self.assertEqual(after["global"]["ctrl-shift-r"], "tab.rename")
            self.assertEqual(after["global"]["ctrl-alt-home"], "dactyl-topbar.rex_key-key-ctrl-alt-home")
            for scope, key in (("terminal", "ctrl-shift-backspace"), ("terminal", "ctrl-alt-home"), ("global", "ctrl-alt-t")):
                self.assertNotIn(key, after[scope])
            self.assertEqual(after["terminal"]["ctrl-alt-end"], SHIPPED["terminal"]["ctrl-alt-end"])

    def test_an_update_hides_no_key_given_to_a_layouts_action(self):
        keys = self.before_rex_close()
        for layout in DACTYL:
            keys[layout]["ctrl-alt-home"] = "dactyl-topbar.close_tab"
        self.write(keys)
        for _ in range(2):
            after = self.install()
            self.assertNotIn("ctrl-alt-home", after["terminal"])
            self.assertEqual(after["layout:dactyl"]["ctrl-alt-home"], "dactyl-topbar.close_tab")
            self.assertEqual(after["terminal"]["ctrl-alt-end"], SHIPPED["terminal"]["ctrl-alt-end"])

    def test_an_update_knows_a_press_in_any_spelling(self):
        for spelling in ("ctrl-R", "control-shift-r", "shift-ctrl-r", "ctrl-shift-R"):
            keys = self.before_rex_close()
            keys["global"][spelling] = "tab.rename"
            self.write(keys)
            self.assertNotIn("ctrl-shift-r", self.install()["global"], spelling)
            shutil.rmtree(self.home)
            self.home.mkdir()
        self.assertNotEqual(merge.presses("ctrl-r"), merge.presses("ctrl-R"))
        self.assertEqual(merge.presses("super-w"), merge.presses("cmd-w"))

    def test_a_press_the_person_emptied_or_took_away_stays_free(self):
        now = json.loads((self.src / "keys.json").read_text())
        self.ship("global", "ctrl-alt-home", "tab.new")
        keys = self.install()
        (self.src / "keys.json").write_text(json.dumps(now))
        del keys["terminal"]["ctrl-alt-home"], keys["terminal"]["ctrl-alt-end"], keys["global"]["ctrl-alt-home"]
        keys["global"]["ctrl-alt-end"] = None
        self.write(keys)
        record = json.loads((self.home / "dactyl/keys-shipped.json").read_text())
        del record["terminal"]["ctrl-alt-home"], record["terminal"]["ctrl-alt-end"]
        (self.home / "dactyl/keys-shipped.json").write_text(json.dumps(record))
        after = self.install()
        self.assertNotIn("ctrl-alt-home", after["terminal"])
        self.assertNotIn("ctrl-alt-end", after["terminal"])

    def test_a_key_the_person_took_away_does_not_come_back(self):
        keys = self.before_rex_close()
        for layout in DACTYL:
            del keys[layout]["ctrl-shift-w"]
        self.write(keys)
        after = self.install()
        for layout in DACTYL:
            self.assertNotIn("ctrl-shift-w", after[layout])

    def test_on_a_mac_cmd_w_follows_too(self):
        now = merge.herdr_defaults
        with mock.patch.object(sys, "platform", "darwin"):
            mac = now()
            then = {scope: binds for scope, binds in mac.items() if not scope.startswith("layout:")}
            for change, want in ((None, "dactyl-topbar.close"), ("tab.new", None), ("gone", None)):
                with mock.patch.object(merge, "herdr_defaults", lambda: then):
                    keys = self.install()
                self.assertEqual(keys["global"]["cmd-w"], "tab.close")
                self.assertNotIn("cmd-w", keys["layout:dactyl"])
                if change == "gone":
                    del keys["global"]["cmd-w"]
                elif change:
                    keys["global"]["cmd-w"] = change
                self.write(keys)
                after = self.install()
                for layout in DACTYL:
                    self.assertEqual(after[layout].get("cmd-w"), want)
                    self.assertEqual(after[layout]["cmd-alt-w"], "dactyl-topbar.close_tab")
                shutil.rmtree(self.home)
                self.home.mkdir()

    def test_a_broken_record_overwrites_nothing(self):
        for broken in ("{", "[1]", '{"global": 3}'):
            keys = self.install()
            keys["global"]["ctrl-,"] = "app.settings"
            del keys["global"]["ctrl-shift-enter"]
            self.write(keys)
            (self.home / "dactyl/keys-shipped.json").write_text(broken)
            after = self.install()
            self.assertEqual(after["global"]["ctrl-,"], "app.settings")
            self.assertEqual(after["global"]["ctrl-shift-enter"], "pane.zoom")
            record = json.loads((self.home / "dactyl/keys-shipped.json").read_text())
            self.assertEqual(record["global"]["ctrl-,"], SETTINGS)

    def test_installing_twice_gives_the_same_file(self):
        self.install()
        first = (self.home / "keys.json").read_bytes()
        record = (self.home / "dactyl/keys-shipped.json").read_bytes()
        self.install()
        self.assertEqual((self.home / "keys.json").read_bytes(), first)
        self.assertEqual((self.home / "dactyl/keys-shipped.json").read_bytes(), record)


class Presets(Home):
    write, ship = Keys.write, Keys.ship

    def choose(self, name="tmux"):
        """as the settings leave a home: the preset's keys written, and recorded as shipped"""
        self.install()
        state = self.home / "dactyl/keys-preset.json"
        state.write_text(json.dumps({"preset": name, "own": {"set": {}, "removed": {}}, "keys": []}))
        (self.home / "keys.json").unlink()
        (self.home / "dactyl/keys-shipped.json").unlink()
        return self.install()

    def test_an_update_keeps_the_preset_and_their_changes(self):
        keys = self.choose()
        self.assertEqual(keys["global"]["ctrl-b c"], "tab.new")
        self.assertEqual(keys["terminal"]["ctrl-b ctrl-b"], "send:\u0002")
        keys["global"]["ctrl-b %"] = "pane.zoom"
        del keys["global"]["ctrl-b n"]
        keys["global"]["f9"] = "tab.new"
        self.write(keys)
        self.ship("global", "ctrl-alt-shift-z", "pane.zoom")
        after = self.install()
        self.assertEqual(after["global"]["ctrl-b %"], "pane.zoom")
        self.assertNotIn("ctrl-b n", after["global"])
        self.assertEqual(after["global"]["f9"], "tab.new")
        self.assertEqual(after["global"]["ctrl-alt-shift-z"], "pane.zoom")
        defaults = json.loads((self.home / "dactyl/keys-default.json").read_text())
        self.assertEqual(defaults["global"]["ctrl-b %"], "pane.split:right")
        state = json.loads((self.home / "dactyl/keys-preset.json").read_text())
        self.assertIn("ctrl-b c", state["keys"])
        self.assertNotIn("ctrl-b %", state["keys"])

    def test_an_update_does_not_put_dactyls_keys_back_over_a_preset(self):
        rex = json.loads((self.src / "key-presets.json").read_text())
        rex["tmux"]["keys"]["all"]["global"]["ctrl-shift-d"] = "pane.zoom"
        (self.src / "key-presets.json").write_text(json.dumps(rex))
        self.assertEqual(self.choose()["global"]["ctrl-shift-d"], "pane.zoom")
        self.assertEqual(self.install()["global"]["ctrl-shift-d"], "pane.zoom")

    def test_their_prefix_is_not_hidden_by_a_new_preset_key(self):
        keys = self.choose()
        for key in [k for k in keys["global"] if k.startswith("ctrl-b ")]:
            del keys["global"][key]
        keys["global"]["ctrl-b"] = "dactyl-topbar.leader_ctrl-b"
        self.write(keys)
        presets = json.loads((self.src / "key-presets.json").read_text())
        presets["tmux"]["keys"]["all"]["global"]["ctrl-b y"] = "tab.new"
        (self.src / "key-presets.json").write_text(json.dumps(presets))
        self.assertNotIn("ctrl-b y", self.install()["global"])

    def test_a_record_that_cannot_be_used_leaves_the_keys_alone(self):
        self.choose()
        before = (self.home / "keys.json").read_bytes()
        for broken in ("{", '{"preset": "screen"}', "[]"):
            (self.home / "dactyl/keys-preset.json").write_text(broken)
            self.install()
            self.assertEqual((self.home / "keys.json").read_bytes(), before)
            self.assertEqual((self.home / "dactyl/keys-preset.json").read_text(), broken)

    def test_a_keys_file_that_cannot_be_read_is_left_alone_and_said(self):
        self.install()
        (self.home / "keys.json").write_text('{"global": {} // mine\n}')
        with self.assertRaises(SystemExit) as stopped:
            self.install()
        self.assertIn("it was left as it is", str(stopped.exception))
        self.assertEqual((self.home / "keys.json").read_text(), '{"global": {} // mine\n}')


class Programs(Home):
    """the program entries follow the same rules as the keys"""
    def programs(self):
        return json.loads((self.home / "programs.json").read_text())

    def change(self, name, entry):
        data = self.programs()
        data["programs"][name] = entry
        (self.home / "programs.json").write_text(json.dumps(data))

    def ship_program(self, name, entry):
        data = json.loads((self.src / "programs.json").read_text())
        data["programs"][name] = entry
        (self.src / "programs.json").write_text(json.dumps(data))

    def test_a_changed_entry_stays(self):
        self.install()
        self.change("btop", {"name": "Mine"})
        self.change("mytool", {"name": "Tool"})
        self.install()
        self.ship_program("btop", {"name": "newer"})
        self.install()
        after = self.programs()["programs"]
        self.assertEqual(after["btop"], {"name": "Mine"})
        self.assertEqual(after["mytool"], {"name": "Tool"})

    def test_an_untouched_entry_follows_the_shipped_one(self):
        self.install()
        self.change("btop", {"name": "Mine"})
        self.ship_program("k9s", {"name": "newer"})
        self.ship_program("added", {"name": "added"})
        self.install()
        after = self.programs()["programs"]
        self.assertEqual(after["k9s"], {"name": "newer"})
        self.assertEqual(after["added"], {"name": "added"})

    def test_a_home_from_before_the_record(self):
        self.install()
        self.change("btop", {"name": "Mine"})
        (self.home / "dactyl/programs-shipped.json").unlink()
        self.install()
        self.ship_program("k9s", {"name": "newer"})
        self.install()
        after = self.programs()["programs"]
        self.assertEqual(after["btop"], {"name": "Mine"})
        self.assertEqual(after["k9s"], {"name": "newer"})

    def test_a_removed_entry_stays_removed(self):
        self.install()
        data = self.programs()
        del data["programs"]["btop"]
        (self.home / "programs.json").write_text(json.dumps(data))
        self.install()
        self.assertNotIn("btop", self.programs()["programs"])


if __name__ == "__main__":
    unittest.main()
