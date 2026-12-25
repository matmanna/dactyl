#!/usr/bin/env python3
import contextlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest import mock

import bench
import blocks
import record
import windows

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("lua_bench", os.path.join(HERE, "lua", "bench.py"))
lua_bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lua_bench)
CALL = 0.010
CFG = {"runs": 1, "bytes": 1000, "cpu_window": 1.0, "rt_samples": 2, "cap_samples": 2}


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


class Fake:
    """a server behind the real adapter: every cli call takes 10 ms on a clock of its own, and nothing is started"""
    fail_create = None
    lose_line = False

    def __init__(self, base, cfg):
        bench.Server.__init__(self, base, cfg)
        self.binary = "/bin/true"
        self.sid = "s"
        self.calls = 0
        self.screens = {}

    def verify_throwaway(self):
        pass

    def server_pids(self):
        self.cli(["server", "status", "--json"])
        return [os.getpid()]

    def cleanup(self):
        bench.ACTIVE.remove(self)
        shutil.rmtree(self.root)

    def attach_first_paint_ms(self, t):
        return 1.0

    def wait_finished(self, t, timeout=300):
        self.cli(["wait", t])

    def cli(self, args, **_):
        self.calls += 1
        CLOCK.sleep(CALL)
        if args[0] == "ls":
            return json.dumps({"terminals": [{"state": "live"}] * len(self.screens)})
        if args[:2] == ["block", "ls"]:
            return json.dumps({"blocks": [{}] * len(self.screens)})
        if args[0] == "run":
            if len(self.screens) + 1 == self.fail_create:
                raise RuntimeError("no more terminals")
            t = str(len(self.screens))
            script = args[-1]
            seq = re.search(r"seq 1 (\d+)", script)
            count = int(seq.group(1)) if seq else 0
            if self.lose_line and count > 100:
                count -= 1
            self.screens[t] = "".join(f"{n}\n" for n in range(1, count + 1)) + ("BENCH-DONE\n" if count else "$\n")
            done = re.search(r": > '(.*?)'", script)
            if done:
                open(done.group(1), "w").close()
            return json.dumps({"address": t, "block_ids": [t]})
        if args[0] == "send":
            t, text = [a for a in args[1:] if a != "-b"]
            if "RT$" in text:
                self.screens[t] += f"RT{int(re.search(r'[0-9]+', text).group()) + 1}\n"
            elif "SHPID" in text:
                self.screens[t] += "SHPID-7\n"
            elif "AFT" in text:
                self.screens[t] += "AFT-keepme-7\n"
        if args[0] in ("read", "capture"):
            return self.screens[args[2] if args[0] == "capture" else args[1]]
        return ""


class FakeDactyl(Fake, bench.Dactyl):
    pass


class FakeRex(Fake, bench.Rex):
    pass


CLOCK = Clock()


class Rows(unittest.TestCase):
    def run_one(self, cls, **attrs):
        global CLOCK
        CLOCK = Clock()
        clock = types.SimpleNamespace(sleep=CLOCK.sleep, perf_counter=CLOCK.now)
        cls = type(cls.__name__, (cls,), attrs)
        with tempfile.TemporaryDirectory(prefix="tb-") as base, mock.patch.object(bench, "now", CLOCK.now), \
                mock.patch.object(bench, "time", clock):
            return bench.one_run(cls, base, CFG, lambda _: None)

    def test_only_the_named_work_is_timed(self):
        for cls, restart in ((FakeDactyl, 2), (FakeRex, 3)):
            r, errors = self.run_one(cls)
            self.assertAlmostEqual(r["cold_start_ms"], 20)
            self.assertAlmostEqual(r["restart_back_ms"], restart * 10)
            self.assertEqual(errors, {})
            self.assertEqual(r["cli_calls"], {"cold_start_ms": 2, "create_1_ms": 2, "create_10_ms": 12, "create_50_ms": 53,
                                              "throughput_s": 2, "restart_back_ms": restart})
            self.assertEqual(r["restart_survived"], 1.0)

    def test_failed_create_is_not_carried_on(self):
        r, errors = self.run_one(FakeDactyl, fail_create=6)
        self.assertIn("create_1_ms", r)
        for key in ("create_50_ms", "create_10_ms", "rss_10_mb", "rss_50_mb", "cpu_idle_50_pct", "rss_history_mb"):
            self.assertNotIn(key, r)
            self.assertIn(key, errors)

    def test_capture_rows_need_every_line(self):
        r, errors = self.run_one(FakeDactyl, lose_line=True)
        self.assertNotIn("capture_lines_ms", r)
        self.assertIn("did not return all", errors["capture_lines_ms"])
        self.assertIn("capture_small_ms", r)


class Window(unittest.TestCase):
    def session(self, srv):
        s = windows.Session.__new__(windows.Session)
        s.srv, s.cfg = srv, {"settle": 0, "cpu_window": 0}
        return s

    def test_window_that_never_draws_is_closed(self):
        srv = mock.Mock()
        srv.draw_ms.side_effect = TimeoutError("not drawn")
        with self.assertRaises(TimeoutError):
            self.session(srv).run()
        srv.close.assert_called_once_with()

    def test_no_timing_over_an_earlier_window(self):
        window = windows.WindowMixin()
        window.open = mock.Mock()
        with mock.patch.object(windows, "filled", return_value=0.5), self.assertRaisesRegex(RuntimeError, "earlier window"):
            window.draw_ms()
        window.open.assert_not_called()


@unittest.skipUnless(shutil.which("luajit"), "needs luajit")
class Lua(unittest.TestCase):
    def block(self, folder):
        args = types.SimpleNamespace(cols=120, lines=40, count=200, all_rows=False, block=blocks.BLOCK,
                                     runtime=os.path.join(blocks.ROOT, "compat", "rex-lua"))
        return blocks.Block(args, folder)

    def commands(self, pids):
        found = []
        for p in pids:
            with open(f"/proc/{p}/cmdline") as f:
                found.append(f.read())
        return found

    def test_block_memory_leaves_the_stand_in_out(self):
        base = os.path.expanduser("~/.cache")
        os.makedirs(base, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="tb-", dir=base) as folder:
            with contextlib.closing(blocks.stand_in(folder)):
                block = self.block(folder)
                try:
                    everything = lua_bench.descendants(block.pid)
                    self.assertFalse([c for c in self.commands(everything) if "bin/dcore" in c])
                    self.assertGreater(block.memory(), 1)
                finally:
                    block.close()
            # without the socket the host starts the program, as older runtimes do
            os.unlink(os.path.join(folder, "dactyl-core", "default.sock"))
            block = self.block(folder)
            try:
                everything = lua_bench.descendants(block.pid)
                self.assertTrue([c for c in self.commands(everything) if "bin/dcore" in c])
                self.assertFalse([c for c in self.commands(block.processes()) if "bin/dcore" in c])
            finally:
                block.close()

    def test_program_memory_is_read_while_it_runs(self):
        with tempfile.TemporaryDirectory(prefix="tb-") as base:
            rt = lua_bench.Runtime("luajit", base, "", "")
            path = os.path.join(base, "big.lua")
            with open(path, "w") as f:
                f.write("local s = string.rep('x', 4e7) local t = os.clock() while os.clock() - t < 0.3 do end print('0 7')")
            with mock.patch.object(lua_bench, "program", return_value=path), mock.patch.dict(lua_bench.EXPECTED, big=7):
                self.assertGreater(lua_bench.program_memory_mb(rt, "big"), 38)
            self.assertLess(sum(lua_bench.idle_memory_mb(rt).values()), 20)


class Record(unittest.TestCase):
    def test_file_says_what_was_run(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(record, "RESULTS", folder):
            report = record.start("server", "full", {"runs": 5})
            report["versions"]["sh"] = record.binary("/bin/sh", ())
            path = record.write(report)
            with open(path) as f:
                saved = json.load(f)
        self.assertTrue(path.endswith("-server-full.json"))
        for key in ("date", "machine", "settings", "versions", "suite_commit", "load_before", "load_after"):
            self.assertTrue(saved[key], key)
        self.assertRegex(saved["versions"]["sh"]["sha256"], r"^[0-9a-f]{64}$")
        self.assertNotIn(os.uname().nodename, json.dumps(saved["machine"]))

    @unittest.skipUnless(shutil.which("git") and os.path.exists(os.path.join(blocks.ROOT, ".git")), "needs the git checkout")
    def test_only_full_runs_are_tracked(self):
        def ignored(name):
            return subprocess.run(["git", "-C", blocks.ROOT, "check-ignore", "-q", "bench/results/" + name]).returncode == 0
        self.assertFalse(ignored("20270101-000000-server-full.json"))
        self.assertTrue(ignored("20270101-000000-server-quick.json"))
        self.assertTrue(ignored("latest.json"))


if __name__ == "__main__":
    unittest.main()
