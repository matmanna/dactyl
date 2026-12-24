#!/usr/bin/env python3
import importlib.util, json, os, subprocess, sys, tempfile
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


def window_reads(theme, grounds):
    c, r = theme["colors"], tool.ratio
    return (all(r(c[k], g) >= 4.5 for k in tool.TEXT for g in grounds)
            and all(r(c[k], g) >= 3 for k in tool.MARKS for g in grounds)
            and r(c["accent"], c["accent_foreground"]) >= 4.5 and r(c["foreground"], c["selection"]) >= 4.5)


KEYS = set(json.loads((ROOT / "theme/dactyl.json").read_text())["colors"])
SAMPLES = (("dark", "#101418", "#e0e4e8"), ("light", "#fafafa", "#202428"), ("mid", "#404448", "#d8dce0"),
           ("grey", "#777777", "#808080"), ("same", "#ffffff", "#ffffff"), ("loud", "#ff00ff", "#00ff00"))
for name, bg, fg in SAMPLES:
    theme = tool.convert(sample(bg, fg, f"selection-background = {fg}"))
    c = theme["colors"]
    check(f"{name}: window colors read", window_reads(theme, [c[k] for k in ("background", "chrome", "popover", "hover", "selected")]))
    check(f"{name}: cursor shows", tool.ratio(c["cursor"], c["well"]) >= 3)
    check(f"{name}: terminal colors are kept", theme["ansi"][1] == "#A02020" and theme["background"] == bg.upper() and theme["foreground"] == fg.upper())
    check(f"{name}: same keys as dactyl.json", set(c) == KEYS)
    for look in ("glass", "frost"):
        see = tool.glass(theme, look)
        grounds = [g for b in ("#000000", "#FFFFFF") for g in tool.glass_grounds(see["colors"], b).values()]
        check(f"{name}: {look} reads over black and white", window_reads(see, grounds) and set(see["colors"]) == KEYS)

for path in sorted((ROOT / "theme").glob("dactyl-*.json")):
    if not tool.re.fullmatch(r"dactyl(-(charcoal|black|night|catppuccin-mocha))?(-light)?|dactyl-(glass|frost)(-.*)?", path.stem):
        for look in ("glass", "frost"):
            see = tool.glass(json.loads(path.read_text()), look)
            grounds = [g for b in ("#000000", "#FFFFFF") for g in tool.glass_grounds(see["colors"], b).values()]
            check(f"{path.stem}: {look} reads over black and white", window_reads(see, grounds))

check("light and dark are told apart", tool.is_light("#FAFAFA") and not tool.is_light("#101418") and tool.is_light("#808080") and not tool.is_light("#606060"))
for given, want in (("Good One", "good-one"), ("Caf\u00e9 Night.ghostty", "cafe-night"), ("../../etc", "etc"), ("a" * 90, "a" * 60)):
    check(f"name {given[:20]!r}", tool.slug(given) == want)

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    out = d / "home/themes"
    env = {k: v for k, v in os.environ.items() if k not in ("DACTYL_APP_HOME", "HERDR_APP_HOME")} | {"HOME": str(d / "user")}

    def run(*args, **extra):
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=env | extra, timeout=60)

    def put(name, data):
        (d / name).write_bytes(data if isinstance(data, bytes) else data.encode())
        return d / name

    good = put("Good One", sample("#101418", "#e0e4e8"))
    names = [f"dactyl{x}-my-good-one.json" for x in ("", "-glass", "-frost")]
    done = run(good, "--out", out)
    check("a theme file is written", done.returncode == 0 and [p.name for p in out.iterdir()] == names[:1])
    of = run("--glass-of", "Good One", "--out", out)
    check("--glass-of adds the glass forms", of.returncode == 0 and sorted(p.name for p in out.iterdir()) == sorted(names))
    check("--glass-of an unknown name", "no theme of that name" in run("--glass-of", "../../nope", "--out", out).stderr)
    check("--glass with a new import", run(good, "--name", "both", "--glass", "--out", out).returncode == 0 and (out / "dactyl-frost-my-both.json").exists())
    check("nothing to do is an error", run("--out", out).returncode == 2)
    check("importing it again is fine", run(good, "--out", out).returncode == 0)
    put("Good One", sample("#202428", "#e0e4e8"))
    again = run(good, "--out", out)
    check("a theme of the same name is kept", again.returncode == 1 and "already there" in again.stderr and "101418" in (out / names[0]).read_text())
    check("--replace writes over it", run(good, "--replace", "--out", out).returncode == 0 and "202428" in (out / names[0]).read_text())
    check("--name renames", run(good, "--name", "../../Other", "--out", out).returncode == 0 and (out / "dactyl-my-other.json").exists())
    check("nothing lands outside the folder", sorted(p.name for p in d.iterdir()) == ["Good One", "home"] and list((d / "home").iterdir()) == [out])

    crlf = put("Crlf", "\ufeff" + sample("#101418", "#e0e4e8").replace("\n", "\r\n"))
    check("CRLF and a byte order mark", run(crlf, "--out", out).returncode == 0)

    for name, data, message in (
        ("half", "background = #000000\n", "missing foreground, palette 0"),
        ("empty", "", "missing background"),
        ("named", sample("black", "#ffffff"), "line 17: not a color: black"),
        ("short", sample("#000000", "#ffffff", "palette = 3=#fff"), "not a color: #fff"),
        ("binary", b"\x89PNG\0\0", "not a text file"),
        ("latin", b"\xff\xfe\xfa", "not a text file"),
        ("huge", "#" * 70000, "too large"),
        ("\u2603", sample("#000000", "#ffffff"), "no letters or digits"),
    ):
        bad = run(put(name, data), "--out", out)
        check(f"{ascii(name)} is refused with a reason", bad.returncode == 1 and message in bad.stderr and "Traceback" not in bad.stderr
              and not list(out.glob(f"*-my-{name}.json")))
    check("a missing file", "no such file" in run(d / "nope", "--out", out).stderr)
    check("a folder", "not a file" in run(d / "home", "--out", out).stderr)
    victim = put("victim", "keep")
    (out / "dactyl-my-linked.json").symlink_to(victim)
    linked = run(good, "--name", "linked", "--replace", "--out", out)
    check("a link in the themes folder is not followed", linked.returncode == 1 and victim.read_text() == "keep")
    check("a themes folder that is a file", "cannot use" in run(good, "--out", victim).stderr)
    check("--name with two files", run(good, crlf, "--name", "x").returncode == 2)
    check("--help", "--replace" in run("--help").stdout)
    run(good, HERDR_APP_HOME=str(d / "h"))
    run(good, HERDR_APP_HOME=str(d / "h"), DACTYL_APP_HOME=str(d / "dh"))
    run(good)
    check("the themes folder follows the app home", all((d / p / "themes" / names[0]).exists() for p in ("h", "dh", "user/.herdr-app-dactyl")))

with tempfile.TemporaryDirectory() as d:
    dst = Path(d)
    (dst / ".state").mkdir()
    update = lambda: subprocess.run([sys.executable, "-I", ROOT / "setup/merge.py", "--layouts", ROOT / "layout", dst], check=True)
    chosen = lambda: json.loads((dst / "dactyl.json").read_text())["theme"]
    update()
    check("a first install writes the shipped layouts", (dst / "dactyl.json").read_bytes() == (ROOT / "layout/dactyl.json").read_bytes())
    mine = {"light": "dactyl-light", "dark": "dactyl-my-keep"}
    (dst / ".state/dactyl.json").write_text(json.dumps({"theme": mine}))
    update()
    check("an update keeps the theme just picked", chosen() == mine)
    (dst / ".state/dactyl.json").unlink()
    update()
    check("and keeps it on the next one", chosen() == mine)
    (dst / "dactyl.json").write_text("not json")
    update()
    check("a broken layout is replaced", chosen()["dark"] == "dactyl")

sys.exit(1 if failed else 0)
