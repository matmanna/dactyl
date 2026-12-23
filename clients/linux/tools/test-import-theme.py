#!/usr/bin/env python3
import importlib.util, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "setup/import-theme.py"
spec = importlib.util.spec_from_file_location("import_theme", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
failed = []


def check(name, ok):
    print("ok  " if ok else "FAIL", name)
    if not ok:
        failed.append(name)


def sample(bg, fg, extra=""):
    ansi = ["#202020", "#a02020", "#208020", "#a08020", "#2040a0", "#802080", "#208080", "#b0b0b0"] * 2
    return "\n".join([f"palette = {i}={c}" for i, c in enumerate(ansi)] + [f"background = {bg}", f"foreground = {fg}", extra])


for name, bg, fg in (("dark", "#101418", "#e0e4e8"), ("light", "#fafafa", "#202428"), ("mid", "#404448", "#d8dce0")):
    theme = tool.convert(sample(bg, fg, f"selection-background = {fg}"))
    c = theme["colors"]
    grounds = [c[k] for k in ("background", "chrome", "popover", "hover", "selected")]
    check(f"{name}: window text reads", all(tool.ratio(c[k], g) >= 4.5 for k in ("foreground", "muted", "dim", "blocked", "done", "failed") for g in grounds))
    check(f"{name}: accent shows", all(tool.ratio(c["accent"], g) >= 3 for g in grounds) and tool.ratio(c["accent"], c["accent_foreground"]) >= 4.5)
    check(f"{name}: selected text reads", tool.ratio(theme["foreground"], theme["selection"]) >= 4.5)
    check(f"{name}: terminal colors are kept", theme["ansi"][1] == "#A02020" and theme["background"] == bg.upper())
    check(f"{name}: same keys as dactyl.json", set(c) == set(json.loads((ROOT / "theme/dactyl.json").read_text())["colors"]))

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "Good One").write_text(sample("#101418", "#e0e4e8"))
    (d / "Bad").write_text("background = #000000\n")
    run = lambda *f: subprocess.run([sys.executable, TOOL, *f, "--out", d / "out"], capture_output=True, text=True)
    check("a theme file is written", run(d / "Good One").returncode == 0 and (d / "out/dactyl-good-one.json").exists())
    bad = run(d / "Bad")
    check("an incomplete file is refused", bad.returncode == 1 and "missing foreground" in bad.stderr and not (d / "out/dactyl-bad.json").exists())
    (d / "out/dactyl-good-one.json").write_text("{}\n")
    check("a changed theme is not overwritten", run(d / "Good One").returncode == 1 and (d / "out/dactyl-good-one.json").read_text() == "{}\n")

sys.exit(1 if failed else 0)
