#!/usr/bin/env python3
"""Turn benchmark json into a pull request comment: this change against main, beside the other tools.

The json can come from an untrusted pull request, so only known names and finite numbers are used."""
import argparse
import json
import math
import os
import re

import bench
import windows

MARK = "<!-- dactyl-bench -->"
NOISE = 0.20
# differences smaller than this are ignored whatever their percentage
FLOOR = {"ms": 1.0, "MB": 2.0, "%": 0.5, "s": 0.05, "MB/s": 1.0, "ratio": 0.0}
HIGHER = {"throughput_mb_s", "restart_survived", "restart_count_kept"}
NEUTRAL = {"capture_small_kb", "capture_lines_kb"}
REPEATS = {"throughput_s"}


def stat(report, tool, key):
    try:
        s = report["tools"][tool]["summary"][key]
        out = {k: float(s[k]) for k in ("median", "min", "max")}
    except (KeyError, TypeError, ValueError):
        return None
    return out if all(math.isfinite(v) and 0 <= v < 1e12 for v in out.values()) else None


def ran(report, tool):
    return isinstance(report, dict) and isinstance(report.get("tools"), dict) and tool in report["tools"]


def verdict(key, unit, old, new):
    """better, worse or same: past the noise limit, and with no overlap between the two sets of runs. lost when only main has it"""
    if old and not new:
        return "lost"
    if not old or not new or key in NEUTRAL:
        return "same"
    d = new["median"] - old["median"]
    if unit == "ratio":
        far = d != 0
    else:
        far = abs(d) > FLOOR[unit] and abs(d) > NOISE * old["median"]
        far = far and (new["min"] > old["max"] or new["max"] < old["min"])
    if not far:
        return "same"
    return "better" if (d > 0) == (key in HIGHER) else "worse"


def number(s, unit):
    if not s:
        return "n/a"
    if unit == "ratio":
        return "yes" if s["median"] >= 1 else "no" if s["median"] <= 0 else f"{s['median']:.0%}"
    v = s["median"]
    return f"{v:.2f}" if unit == "s" or v < 10 else f"{v:,.0f}" if v >= 100 else f"{v:.1f}"


def change(key, unit, old, new):
    if old and not new:
        return "**not measured**"
    if not old or not new:
        return ""
    v = verdict(key, unit, old, new)
    if unit == "ratio":
        return "" if v == "same" else f"**{v}**"
    text = f"{(new['median'] / old['median'] - 1) * 100:+.0f}%" if old["median"] else ""
    return text if v == "same" else f"**{text} {v}**"


def table(report, metrics, others, source):
    base = ran(report, "dactyl-main")
    head = ["", *(["dactyl, main", "dactyl, this pr", "change"] if base else ["dactyl"]), *others]
    lines = ["| " + " | ".join(head) + " |", "| --- |" + " ---: |" * (len(head) - 1)]
    moved = []
    for key, label, unit in metrics:
        if key in REPEATS:
            continue
        new, old = stat(report, "dactyl", key), stat(report, "dactyl-main", key)
        name = label if unit == "ratio" else f"{label}, {unit}"
        cells = [number(new, unit)]
        if base:
            cells = [number(old, unit), number(new, unit), change(key, unit, old, new)]
            v = verdict(key, unit, old, new)
            if v == "lost":
                moved.append((v, f"- no result in this pr: {label}, {number(old, unit)} on main"))
            elif v != "same":
                moved.append((v, f"- {v}: {label}, {number(old, unit)} -> {number(new, unit)}" + ("" if unit == "ratio" else f" {unit}")))
        cells += [number(stat(source, t, key), unit) for t in others]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines, moved


def failures(report, names):
    out = []
    for n in names:
        if ran(report, n) and isinstance(report["tools"][n], dict) and report["tools"][n].get("status") != "ok":
            out.append(n)
    return out


def render(server, window, commit="", run_url="", ref_server=None, ref_window=None, ref_date=""):
    parts, moved = [], []
    compared = False
    borrowed = False
    broken = False
    for title, report, ref, metrics, others, note in (
        ("server", server, ref_server, bench.METRICS, ["herdr", "rex"], "the background servers."),
        ("window", window, ref_window, windows.METRICS, ["herdr", "rexia", "rex-rune"],
         "each app on a virtual display with software rendering. rexia and rex-rune are both windows for the rex server."),
    ):
        if not ran(report, "dactyl"):
            parts += [f"### {title}", "", "not measured in this run", ""]
            continue
        source = report if any(ran(report, t) for t in others) else ref
        others = [t for t in others if ran(source, t)]
        borrowed = borrowed or (source is not report and bool(others))
        lines, m = table(report, metrics, others, source)
        moved += m
        base = ran(report, "dactyl-main")
        compared = compared or base
        parts += [f"### {title}", "", note + ("" if base else " this pr changes nothing here, so there is no main column."), "", *lines, ""]
        ours = failures(report, ["dactyl-main", "dactyl"])
        broken = broken or bool(ours)
        bad = ours + failures(source, others)
        if bad:
            parts += [f"did not finish: {', '.join(bad)}", ""]
    worse = [t for v, t in moved if v == "worse"]
    better = [t for v, t in moved if v == "better"]
    lost = [t for v, t in moved if v == "lost"]
    if not compared:
        head = "no comparison with main in this run"
    elif not moved:
        head = "a run did not finish" if broken else "no change beyond noise"
    else:
        head = (f"{len(lost)} without a result, " if lost else "") + f"{len(worse)} worse, {len(better)} better than main"
    foot = f"medians. a change counts when it is over {NOISE:.0%} and the runs do not overlap. this check never blocks a merge."
    if borrowed:
        when = f" of {ref_date}" if re.fullmatch(r"\d{4}-\d\d-\d\d", ref_date) else ""
        foot += f" the other tools were not measured here: their numbers come from the last scheduled or manual run{when}, on another runner."
    if re.fullmatch(r"[0-9a-f]{40}", commit):
        foot += f" commit {commit[:7]}."
    if re.fullmatch(r"https://github\.com/[\w./-]+", run_url):
        foot += f" [run]({run_url})"
    return "\n".join([MARK, f"## benchmarks: {head}", "", *lost, *worse, *better, *([""] if moved else []), *parts, foot, ""])


def load(path):
    try:
        if os.path.getsize(path) > 4_000_000:
            return {}
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", required=True)
    ap.add_argument("--window", required=True)
    ap.add_argument("--ref-server", help="an earlier server run to take the other tools from")
    ap.add_argument("--ref-window", help="an earlier window run to take the other tools from")
    ap.add_argument("--ref-date", default="")
    ap.add_argument("--commit", default="")
    ap.add_argument("--run-url", default="")
    a = ap.parse_args()
    print(render(load(a.server), load(a.window), a.commit, a.run_url,
                 load(a.ref_server) if a.ref_server else None, load(a.ref_window) if a.ref_window else None, a.ref_date))


if __name__ == "__main__":
    main()
