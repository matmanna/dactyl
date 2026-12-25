#!/usr/bin/env python3
import unittest

from compare import MARK, render, verdict


def s(median, spread=0.05):
    return {"median": median, "min": median * (1 - spread), "max": median * (1 + spread), "n": 5}


def report(**tools):
    return {"tools": {n.replace("_", "-"): {"status": "ok", "summary": v} for n, v in tools.items()}}


class Compare(unittest.TestCase):
    def test_verdict(self):
        self.assertEqual(verdict("cold_start_ms", "ms", s(100), s(150)), "worse")
        self.assertEqual(verdict("cold_start_ms", "ms", s(100), s(60)), "better")
        self.assertEqual(verdict("throughput_mb_s", "MB/s", s(100), s(60)), "worse")
        self.assertEqual(verdict("cold_start_ms", "ms", s(100), s(115)), "same")
        self.assertEqual(verdict("cold_start_ms", "ms", s(100, 0.5), s(150, 0.5)), "same")
        self.assertEqual(verdict("cli_floor_ms", "ms", s(1.0), s(1.6)), "same")
        self.assertEqual(verdict("restart_survived", "ratio", s(1.0), s(0.5)), "worse")
        self.assertEqual(verdict("cold_start_ms", "ms", None, s(1)), "same")

    def test_render(self):
        server = report(dactyl_main={"cold_start_ms": s(100)}, dactyl={"cold_start_ms": s(150)}, herdr={"cold_start_ms": s(99)})
        window = report(dactyl={"window_draw_ms": s(900)}, rexia={"window_draw_ms": s(700)})
        text = render(server, window)
        self.assertTrue(text.startswith(MARK))
        self.assertIn("1 worse, 0 better than main", text)
        self.assertIn("- worse: server cold start, 100 -> 150 ms", text)
        self.assertIn("| server cold start, ms | 100 | 150 | **+50% worse** | 99.0 |", text)
        self.assertIn("| start until the terminal is drawn, ms | 900 | 700 |", text)

    def test_reference(self):
        server = report(dactyl_main={"cold_start_ms": s(100)}, dactyl={"cold_start_ms": s(100)})
        ref = report(dactyl={"cold_start_ms": s(500)}, herdr={"cold_start_ms": s(200)}, rex={"cold_start_ms": s(300)})
        text = render(server, {}, ref_server=ref, ref_date="2026-12-21")
        self.assertIn("| server cold start, ms | 100 | 100 | +0% | 200 | 300 |", text)
        self.assertIn("run of 2026-12-21", text)
        alone = render(server, {})
        self.assertIn("| server cold start, ms | 100 | 100 | +0% |\n", alone)
        self.assertNotIn("not measured here", alone)

    def test_lost_row(self):
        server = report(dactyl_main={"restart_back_ms": s(56), "rss_idle_mb": s(10)}, dactyl={"restart_back_ms": None, "rss_idle_mb": s(10)})
        self.assertEqual(verdict("restart_back_ms", "ms", s(56), None), "lost")
        text = render(server, {})
        self.assertIn("## benchmarks: 1 without a result, 0 worse, 0 better than main", text)
        self.assertIn("- no result in this pr: server restart", text)
        self.assertIn("| 56.0 | n/a | **not measured** |", text)

    def test_unfinished_run_is_not_no_change(self):
        server = report(dactyl_main={"rss_idle_mb": s(10)}, dactyl={"rss_idle_mb": s(10)})
        server["tools"]["dactyl"]["status"] = "aborted: x"
        text = render(server, {})
        self.assertNotIn("no change beyond noise", text)
        self.assertIn("did not finish: dactyl", text)

    def test_untrusted(self):
        bad = {"median": "@everyone", "min": 1, "max": 1}
        report_ = {"tools": {"dactyl": {"status": "[x](http://x)", "summary": {"cold_start_ms": bad, "rss_idle_mb": s(float("nan"))}},
                             "<b>x</b>": {"status": "ok"}}}
        text = render(report_, [], "zz", "https://evil.test/")
        for word in ("everyone", "evil", "http://x", "<b>", "nan"):
            self.assertNotIn(word, text)
        for junk in ({}, [], None, {"tools": []}, {"tools": {"dactyl": 1}}):
            render(junk, junk)


if __name__ == "__main__":
    unittest.main()
