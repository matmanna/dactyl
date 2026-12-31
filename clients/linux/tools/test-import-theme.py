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
        ("named", sample("blackish", "#ffffff"), "line 17: not a color: blackish"),
        ("short", sample("#000000", "#ffffff", "palette = 3=#ffff"), "not a color: #ffff"),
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
    d = Path(d)
    out, config, prefix = d / "app/themes", d / "config/ghostty", d / "opt/ghostty"
    for folder in (config / "themes", prefix / "bin", prefix / "share/ghostty/themes"):
        folder.mkdir(parents=True)
    (prefix / "bin/ghostty").write_text("")
    (prefix / "bin/ghostty").chmod(0o755)
    env = {"HOME": str(d / "user"), "XDG_CONFIG_HOME": str(d / "config"), "PATH": str(prefix / "bin")}

    def ask(do, **more):
        done = subprocess.run([sys.executable, "-I", TOOL, "--out", out, "--window", json.dumps({"do": do, **more})], capture_output=True, text=True, env=env, timeout=60)
        return json.loads(done.stdout) if done.returncode == 0 else {"error": done.stderr}

    def there():
        return sorted(p.stem for p in out.glob("*.json"))

    own, shipped = config / "themes", prefix / "share/ghostty/themes"
    (shipped / "Harbor Night").write_text(sample("#101418", "#e0e4e8"))
    (shipped / "Shared").write_text(sample("#101418", "#e0e4e8"))
    (own / "Shared").write_text(sample("#202020", "#e0e4e8"))
    (own / "Few").write_text("background = navy\nforeground = #fff\npalette = 0x1=red\ncursor-color = cell-foreground\n")
    (own / "notes.txt").write_text("background = whatever\n")
    (own / "README.md").write_text("# my themes\nfont-size = 12\n")
    (own / ".hidden").write_text(sample("#101418", "#e0e4e8"))

    got = ask("found")
    by = {t["id"]: t for t in got["themes"]}
    check("the person's themes come before the shipped ones, one of each name", got["ghostty"] and list(by) == ["own/Few", "own/Shared", "shipped/Harbor Night"])
    check("color names, short colors and what a file leaves out", by["own/Few"]["colors"]["background"] == "#000080" and by["own/Few"]["colors"]["ansi1"] == "#FF0000"
          and by["own/Few"]["colors"]["ansi2"] == "#B5BD68" and by["own/Few"]["colors"]["foreground"] == "#FFFFFF")
    (config / "config").write_text("theme = dark:Harbor Night,light:Shared\nconfig-file = more\n")
    (config / "more").write_text("background = #181818\ncommand = secret-words\n")
    got = ask("found")
    now = [(t["id"], t["name"], t["colors"]["background"]) for t in got["themes"][:2]]
    check("the ones in use come first, with the config's own colors", sorted(now) == [("now/dark", "Harbor Night", "#181818"), ("now/light", "Shared", "#181818")])
    check("a theme in use is not listed again", [t["id"] for t in got["themes"][2:]] == ["own/Few"])
    check("nothing else of the config is told", "secret-words" not in json.dumps(got))
    (config / "config.ghostty").write_text("theme = Shared\n")
    check("config.ghostty wins over config", [t["id"] for t in ask("found")["themes"]][0] == "now/one")
    (config / "config.ghostty").unlink()
    (config / "config").write_text("background = #112233\npalette = 2=#00aa00\n")
    check("colors written in the config alone", ask("found")["themes"][0]["name"] == "Ghostty" and ask("found")["themes"][0]["colors"]["ansi2"] == "#00AA00")

    (config / "config").write_text("theme = Shared\nbackground = typo\n")
    check("a theme stays listed when the config has a wrong color", "own/Shared" in [t["id"] for t in ask("found")["themes"]])
    (d / "Few").write_text(sample("#400000", "#ffffff"))
    (config / "config").write_text(f"theme = {d}/Few\n")
    check("a theme elsewhere does not hide one of the same name", [t["id"] for t in ask("found")["themes"]][:2] == ["now/one", "own/Few"])
    (config / "config").write_text(f"theme = {own}/Few\n")
    check("a theme named by its path is listed once", [t["id"] for t in ask("found")["themes"]] == ["now/one", "own/Shared", "shipped/Harbor Night"])
    (config / "config").unlink()
    os.mkfifo(config / "config")
    os.mkfifo(own / "Pipe")
    check("a pipe in place of the config or a theme does not hide the rest", [t["id"] for t in ask("found")["themes"]] == ["own/Few", "own/Shared", "shipped/Harbor Night"])
    (config / "config.ghostty").write_text("config-file = config\nconfig-file = a\0b\ntheme = Shared\n")
    check("nor what another config file says", [t["id"] for t in ask("found")["themes"]][0] == "now/one")
    for path in (config / "config", config / "config.ghostty", own / "Pipe"):
        path.unlink()
    with open(config / "config", "wb") as f:
        f.truncate(33 << 20)
    own.chmod(0)
    check("nor a config that is too large, nor a folder that cannot be read", "shipped/Harbor Night" in [t["id"] for t in ask("found")["themes"]])
    own.chmod(0o755)
    (config / "config").write_text("")

    check("one is added by its name", ask("add", **{"from": "shipped/Harbor Night"})["name"] == "dactyl-my-harbor-night" and there() == ["dactyl-my-harbor-night"])
    check("adding it again keeps one", ask("add", **{"from": "shipped/Harbor Night"})["name"] == "dactyl-my-harbor-night" and len(there()) == 1)
    (shipped / "Harbor Night").write_text(sample("#304050", "#e0e4e8"))
    check("another of the same name gets a number", ask("add", **{"from": "shipped/Harbor Night"}, glass=True)["name"] == "dactyl-my-harbor-night-2")
    check("on glass it has its glass forms", "dactyl-glass-my-harbor-night-2" in there() and "dactyl-frost-my-harbor-night-2" in there())
    for bad in ("own/../../config", "own/.hidden", "shipped/", "elsewhere/x", "/etc/passwd", "now/dark"):
        check(f"{bad} is refused", "error" in ask("add", **{"from": bad}))
    check("a file can be added", ask("add", file=str(own / "Few"))["name"] == "dactyl-my-few")
    check("a file that is no theme says what is missing", "missing foreground" in ask("add", file=str(config / "more"))["error"] and "no such file" in ask("add", file=str(d / "gone"))["error"])

    ansi = [f"#{i:x}{i:x}8080" for i in range(16)]
    colors = {"background": "#101418", "foreground": "#e0e4e8", "accent": "#1E90FF", "ansi": ansi}
    seen = ask("preview", colors=colors)
    check("a preview writes nothing", seen["colors"]["accent"] == "#1E90FF" and seen["changed"] == {} and len(there()) == 5)
    wrong = ask("preview", colors={**colors, "accent": "#12", "ansi": ["", *ansi[1:]]})["wrong"]
    check("each wrong color is named", set(wrong) == {"accent", "ansi0"})
    for name, bg, fg in SAMPLES:
        seen = ask("preview", colors={"background": bg, "foreground": fg, "accent": bg, "ansi": [fg] * 16})
        c = seen["colors"]
        check(f"{name}: own colors read", tool.ratio(seen["foreground"], seen["background"]) >= 4.5 and window_reads({"colors": c}, [c[k] for k in ("well", "background", "chrome", "popover", "hover", "selected")]))
    check("what was changed is said", ask("preview", colors={**colors, "foreground": "#111111"})["changed"].get("foreground") not in (None, "#111111"))
    grey = ask("preview", colors={**colors, "background": "#777777"})
    check("a window on another background than the one typed is said", grey["changed"].get("background") == grey["colors"]["background"] != "#777777" == grey["background"])
    check("a color name is refused, and short hex is not", list(ask("preview", colors={**colors, "background": "navy", "accent": "19f"})["wrong"]) == ["background"])
    check("faint terminal colors are listed", ask("preview", colors={**colors, "ansi": ["#101418"] * 16})["faint"] == [i for i in range(16) if i not in (0, 8)])

    saved = ask("save", colors=colors, name="Ocean Floor")
    check("own colors are saved", saved["name"] == "dactyl-my-ocean-floor" and not saved["light"])
    check("a name in use is refused at the name", ask("save", colors=colors, name="ocean floor")["field"] == "name" and ask("save", colors=colors, name="  ")["field"] == "name")
    check("an edit writes over its own theme", ask("save", colors={**colors, "background": "#000000"}, name="Ocean Floor", was=saved["name"])["name"] == saved["name"]
          and json.loads((out / f"{saved['name']}.json").read_text())["background"] == "#000000")
    ask("save", colors=colors, name="Ocean Floor", was=saved["name"], glass=True)
    ask("save", colors={**colors, "background": "#300000"}, name="Ocean Floor", was=saved["name"])
    check("an edit keeps its glass forms up to date", json.loads((out / "dactyl-glass-my-ocean-floor.json").read_text())["ansi"] == json.loads((out / f"{saved['name']}.json").read_text())["ansi"]
          and json.loads((out / "dactyl-glass-my-ocean-floor.json").read_text())["colors"]["well"].startswith("#300000"))
    check("a new name is a new theme until the old one is removed", ask("save", colors=colors, name="Deep", was=saved["name"])["name"] == "dactyl-my-deep" and saved["name"] in there())
    check("removing takes the glass forms along", ask("remove", name=saved["name"]) == {} and not [n for n in there() if "ocean" in n])
    ask("save", colors=colors, name="Reef", glass=True)
    ask("save", colors=colors, name="Shoal", was="dactyl-my-reef")
    check("a new name keeps the glass forms", "dactyl-glass-my-shoal" in there() and "dactyl-frost-my-shoal" in there())
    (out / "dactyl-my-shoal.json").unlink()
    check("glass forms left behind do not stand in the way", ask("save", colors={**colors, "background": "#300000"}, name="Shoal").get("name") == "dactyl-my-shoal")
    (out / "dactyl-black.json").write_text("{}")
    for bad in ("dactyl-black", "dactyl", "dactyl-my-../dactyl-black", "../x", None):
        check(f"{bad} cannot be removed or edited", "error" in ask("remove", name=bad) and "error" in ask("save", colors=colors, name="x", was=bad or "dactyl"))
    check("a shipped theme stays", (out / "dactyl-black.json").exists())
    check("a request that makes no sense", "error" in ask("nothing") and "error" in ask("save", colors=[1]))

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
