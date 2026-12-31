#!/usr/bin/env python3
"""turns Ghostty theme files into Dactyl themes

  import-theme.py FILE... [--name NAME] [--replace] [--glass] [--out FOLDER]
  import-theme.py --glass-of NAME [--replace] [--out FOLDER]
  import-theme.py --window REQUEST [--out FOLDER]

each FILE becomes a theme named after it with "my-" in front, so an update never writes over it.
glass and frost forms, for the glass layouts, are only written when asked for, with --glass
for a new import or --glass-of for a theme that is already there. every theme file shows
in the app's settings, so make the ones you use.
the terminal colors are kept as they are. the window's colors are worked out from them.
--window is how the window's "Add a theme" asks: a JSON request, answered with JSON. see answer().
without --out the themes go to the themes folder of DACTYL_APP_HOME, HERDR_APP_HOME
or ~/.herdr-app-dactyl
"""
import argparse, contextlib, functools, importlib.util, json, os, re, sys, tempfile, unicodedata
from pathlib import Path

LARGEST = 64 * 1024


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, part):
    return "#" + "".join(f"{round(x + (y - x) * part):02X}" for x, y in zip(rgb(a), rgb(b)))


def luminance(h):
    v = [x / 255 for x in rgb(h)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return sum(x * w for x, w in zip(v, (0.2126, 0.7152, 0.0722)))


def ratio(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def readable(color, grounds, least, ink):
    for step in range(101):
        got = mix(color, ink, step / 100)
        if all(ratio(got, g) >= least for g in grounds):
            return got
    return ink


def is_light(color):
    return ratio(color, "#000000") > ratio(color, "#FFFFFF")


def script(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).resolve().with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def named_colors():
    lines = Path(__file__).resolve().with_name("x11-colors.txt").read_text().splitlines()
    return {name: value for value, name in map(str.split, lines)}


def color(value):
    value = value.strip().strip("\"'")
    named = None if value.startswith("#") else named_colors().get(re.sub(r"\s", "", value).lower().replace("grey", "gray"))
    plain = named or value.removeprefix("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", plain):
        plain = "".join(c * 2 for c in plain)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", plain):
        raise ValueError(f"not a color: {printable(value)[:40] or 'nothing'} (use #rrggbb)")
    return "#" + plain.upper()


def printable(text):
    return "".join(c if c.isprintable() else "?" for c in str(text))


def parse(text):
    keys, ansi = {}, {}
    wanted = ("background", "foreground", "cursor-color", "selection-background")
    for number, line in enumerate(text.splitlines(), 1):
        key, eq, value = (p.strip() for p in line.partition("="))
        if not eq or key.startswith("#"):
            continue
        try:
            if key == "palette":
                n, _, value = (p.strip() for p in value.strip("\"'").partition("="))
                if re.fullmatch(r"\d+|0[xX][0-9a-fA-F]+|0[oO][0-7]+|0[bB][01]+", n) and (n := int(n, 10 if n.isdigit() else 0)) < 16:
                    ansi[n] = color(value)
            elif key in wanted[:2]:
                keys[key] = color(value)
            elif key in wanted[2:]:
                # these can also say cell-foreground and the like
                with contextlib.suppress(ValueError):
                    keys[key] = color(value)
        except ValueError as e:
            raise ValueError(f"line {number}: {e}")
    gone = [n for n in range(16) if n not in ansi]
    missing = [k for k in wanted[:2] if k not in keys] + (["palette 0 to 15"] if len(gone) == 16 else [f"palette {n}" for n in gone])
    if missing:
        raise ValueError("missing " + ", ".join(missing))
    return keys, [ansi[n] for n in range(16)]


def convert(source):
    return build(*parse(source))


def accent_of(keys, ansi):
    cursor = keys.get("cursor-color", keys["foreground"])
    return keys.get("accent") or (cursor if max(rgb(cursor)) - min(rgb(cursor)) > 48 else ansi[4])


def build(keys, ansi):
    bg, fg = keys["background"], keys["foreground"]
    light = is_light(bg)
    ink, paper = ("#000000", "#FFFFFF") if light else ("#FFFFFF", "#000000")
    # a grey background leaves no room for readable window text, so the window moves away from it
    for step in range(101):
        base = mix(bg, paper, step / 100)
        if ratio(ink, mix(base, ink, 0.16)) >= 5:
            break
    chrome = mix(base, ink, 0.05)
    popover = base if light else mix(base, ink, 0.09)
    hover, selected = mix(base, ink, 0.09 if light else 0.11), mix(base, ink, 0.13 if light else 0.15)
    border = mix(base, ink, 0.16)
    grounds = [bg, base, chrome, popover, hover, selected]
    text = lambda c: readable(c, grounds, 4.5, ink)
    cursor = keys.get("cursor-color", fg)
    accent = readable(accent_of(keys, ansi), grounds, 3, ink)
    on_accent = max(("#000000", "#FFFFFF"), key=lambda c: ratio(c, accent))
    fg_ui, muted, dim = text(fg), text(mix(fg, bg, 0.22)), text(mix(fg, bg, 0.38))
    wanted = keys.get("selection-background", mix(bg, fg, 0.25))
    for step in range(101):
        selection = mix(wanted, bg, step / 100)
        if ratio(fg, selection) >= 4.5 and ratio(fg_ui, selection) >= 4.5:
            break
    else:
        selection = readable(wanted, [fg_ui], 4.5, paper)
    blocked = text(ansi[3])
    colors = {
        "background": base, "canvas": chrome, "chrome": chrome, "surface": base, "popover": popover, "raised": popover if not light else base,
        "hover": hover, "selected": selected, "border": border, "input": readable(border, [base, chrome, popover], 3, ink),
        "foreground": fg_ui, "muted": muted, "dim": dim, "accent": accent, "accent_foreground": on_accent,
        "solid": accent, "solid_foreground": on_accent, "working": muted, "blocked": blocked, "done": text(ansi[2]),
        "failed": text(ansi[1]), "idle": dim, "unknown": dim, "select": accent, "needs": blocked,
        "hairline": border, "ring": border, "split": border, "grip": border,
        "selection": selection, "cursor": readable(cursor, [bg], 3, ink), "well": bg,
    }
    return {"background": bg, "foreground": fg, "selection": selection, "cursor": cursor, "ansi": ansi, "colors": colors}


def over(top, under):
    a = int(top[7:9], 16) / 255 if len(top) > 7 else 1
    return "#" + "".join(f"{round(x * a + y * (1 - a)):02X}" for x, y in zip(rgb(top), rgb(under)))


def glass_grounds(c, backdrop):
    """what a translucent theme's text can sit on, over one backdrop"""
    chrome = over(c["chrome"], over(c["chrome"], backdrop))
    well = over(c["well"], over(c["well"], over(c["chrome"], backdrop)))
    popover = over(c["popover"], chrome)
    return {"chrome": chrome, "well": well, "popover": popover, "selected": over(c["selected"], popover),
            "hover": over(c["hover"], chrome), "raised": over(c["raised"], chrome)}


TEXT = ("foreground", "muted", "dim", "blocked", "needs", "done", "failed")
MARKS = ("accent", "working", "idle", "unknown")


def glass(solid, look):
    """the glass or frost form of a solid theme, denser and with stronger colors where it needs them to read"""
    shipped = script("build-glass")
    light = is_light(solid["colors"]["background"])
    ink, paper = ("#000000", "#FFFFFF") if light else ("#FFFFFF", "#000000")
    out = shipped.theme(solid, look, light)
    c = out["colors"]
    for k in ("foreground", "blocked", "needs", "done", "failed", "accent"):
        c[k] = solid["colors"][k]
    c["muted"], c["dim"] = solid["colors"]["muted"], solid["colors"]["dim"]
    for more in range(0, 256, 4):
        for k in ("chrome", "well", "popover"):
            c[k] = c[k][:7] + f"{min(255, int(shipped.theme(solid, look, light)['colors'][k][7:9], 16) + more):02X}"
        grounds = [g for b in ("#000000", "#FFFFFF") for g in glass_grounds(c, b).values()]
        if all(ratio(ink, g) >= 4.6 for g in grounds):
            break
    for k in TEXT:
        c[k] = readable(c[k], grounds, 4.5, ink)
    for k in ("working", "idle", "unknown"):
        c[k] = c["dim"]
    c["accent"] = readable(c["accent"], grounds, 3, ink)
    on_accent = max(("#000000", "#FFFFFF"), key=lambda x: ratio(x, c["accent"]))
    c["accent_foreground"] = c["solid_foreground"] = on_accent
    c["solid"] = c["select"] = c["accent"]
    over_both = [glass_grounds(c, b) for b in ("#000000", "#FFFFFF")]
    c["input"] = readable(solid["colors"]["input"], [g[k] for g in over_both for k in ("popover", "chrome")], 3, ink)
    c["cursor"] = readable(c["cursor"], [g["well"] for g in over_both], 3, ink)
    c["selection"] = readable(c["selection"], [c["foreground"]], 4.5, paper)
    out["selection"] = c["selection"]
    return out


def slug(name):
    name = re.sub(r"\.(ghostty|conf|theme|txt)$", "", name, flags=re.I)
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    out = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-")
    if not out:
        raise ValueError("the name has no letters or digits, give one with --name")
    return out


def read(path):
    if not path.exists():
        raise ValueError("no such file")
    if not path.is_file():
        raise ValueError("not a file")
    with path.open("rb") as f:
        raw = f.read(LARGEST + 1)
    if len(raw) > LARGEST:
        raise ValueError("too large to be a theme file")
    if b"\0" in raw:
        raise ValueError("not a text file")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("not a text file")


def write(path, text):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        f.write(text)
    os.chmod(f.name, 0o644)
    os.replace(f.name, path)


def weak(theme):
    bg = theme["background"]
    out = [f"text {ratio(theme['foreground'], bg):.1f}:1"] if ratio(theme["foreground"], bg) < 4.5 else []
    return out + [f"ansi {i} {ratio(c, bg):.1f}:1" for i, c in enumerate(theme["ansi"]) if i != 0 and ratio(c, bg) < (3 if i == 8 else 4.5)]


def save(themes, name, out, replace, told=print):
    files = {out / f"{n}.json": json.dumps(t, indent=2) + "\n" for n, t in themes.items()}
    for target, text in files.items():
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"{target} is not a plain file, so it was left alone")
        if target.exists() and not replace and target.read_bytes() != text.encode():
            raise ValueError(f"a theme named {name} is already there and differs. use --replace or --name")
    for target, text in files.items():
        write(target, text)
        told(target)


def glass_forms(solid, name):
    return {f"dactyl-{look}-{name}": glass(solid, look) for look in ("glass", "frost")}


def add(source, name, out, replace, with_glass):
    solid = convert(read(source))
    themes = {f"dactyl-my-{name}": solid} | (glass_forms(solid, f"my-{name}") if with_glass else {})
    save(themes, name, out, replace)
    if weak(solid):
        print(f"{name}: hard to read in the terminal, kept as the file has them: {', '.join(weak(solid))}")


def add_glass(given, out, replace):
    name = slug(given).removeprefix("dactyl-")
    for found in (f"my-{name.removeprefix('my-')}", name):
        path = out / f"dactyl-{found}.json"
        if path.is_file() and not found.startswith(("glass-", "frost-")):
            break
    else:
        raise ValueError(f"no theme of that name in {out}")
    try:
        solid = json.loads(read(path))
        themes = glass_forms(solid, found)
    except (KeyError, TypeError):
        raise ValueError(f"{path} is not a theme this tool can use")
    save(themes, found, out, replace)


# ---- what the window asks

MINE = re.compile(r"dactyl-my-[a-z0-9][a-z0-9-]*")
DEFAULTS = """palette = 0=#1d1f21
palette = 1=#cc6666
palette = 2=#b5bd68
palette = 3=#f0c674
palette = 4=#81a2be
palette = 5=#b294bb
palette = 6=#8abeb7
palette = 7=#c5c8c6
palette = 8=#666666
palette = 9=#d54e53
palette = 10=#b9ca4a
palette = 11=#e7c547
palette = 12=#7aa6da
palette = 13=#c397d8
palette = 14=#70c0b1
palette = 15=#eaeaea
background = #282c34
foreground = #ffffff"""


class Refused(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field = field


def ghostty_source(*texts):
    """a config or theme file need not set every color: Ghostty has one for each"""
    return "\n".join([DEFAULTS, *texts])


def in_ghostty(ident):
    """(name, text) of a theme by what found() calls it. only names of files Ghostty itself would read"""
    ghostty = script("ghostty")
    where, _, name = ident.partition("/")
    if where == "now":
        config = ghostty.settings(ghostty.config_files())
        half = {"one": None}.get(name, name)
        halves = ghostty.picked(config)
        lines = ghostty.color_lines(config)
        path = ghostty.theme_file(halves[half]) if half in halves else None
        if not path and (half in halves or half or not lines):
            raise ValueError("Ghostty does not use this theme any more")
        return (os.path.basename(path) if path else "Ghostty"), ghostty_source(*([read(Path(path))] if path else []), *lines)
    folder = {"own": ghostty.own_themes, "shipped": ghostty.shipped_themes}.get(where, lambda: None)()
    if not folder or not name or "/" in name or name.startswith("."):
        raise ValueError("no such theme")
    text = read(Path(folder) / name)
    if not re.search(rf"^\s*({'|'.join(ghostty.COLORS)})\s*=", text, re.M):
        raise ValueError("the file has no colors")
    return name, ghostty_source(text)


def found():
    """the themes of the Ghostty on this computer, each once: in use, the person's own, then the ones it came with"""
    ghostty = script("ghostty")
    config = ghostty.settings(ghostty.config_files())
    halves = ghostty.picked(config)
    out, used, names = [], set(), set()

    def show(ident):
        with contextlib.suppress(ValueError, OSError):
            name, text = in_ghostty(ident)
            keys, ansi = parse(text)
            bg = keys["background"]
            out.append({"id": ident, "name": printable(name), "light": is_light(bg), "colors": {
                "background": bg, "foreground": keys["foreground"], "chrome": mix(bg, "#000000" if is_light(bg) else "#FFFFFF", 0.05),
                "accent": accent_of(keys, ansi), **{f"ansi{i}": ansi[i] for i in range(1, 6)}}})
            return True

    for half, name in halves.items():
        path = ghostty.theme_file(name)
        if path and path not in used and show(f"now/{half or 'one'}"):
            used.add(path)
    if not halves and ghostty.color_lines(config):
        show("now/one")
    for where, folder in (("own", ghostty.own_themes()), ("shipped", ghostty.shipped_themes())):
        listed = []
        with contextlib.suppress(OSError):
            listed = sorted(os.listdir(folder), key=str.lower) if folder and os.path.isdir(folder) else []
        fresh = [n for n in listed if n not in names and not n.startswith(".") and os.path.isfile(os.path.join(folder, n))]
        names.update(fresh)
        for n in [n for n in fresh if os.path.join(folder, n) not in used][:2000]:
            show(f"{where}/{n}")
    installed = any(map(os.path.isfile, ghostty.config_files())) or ghostty.shipped_themes() or os.path.isdir(ghostty.own_themes())
    return {"ghostty": bool(installed), "themes": out}


def own(colors):
    """(theme, what was changed so it reads) from the colors the person set"""
    if not isinstance(colors, dict) or not isinstance(colors.get("ansi"), list) or len(colors["ansi"]) != 16:
        raise ValueError("not a set of colors")
    given = {**{k: colors.get(k) for k in ("background", "foreground", "accent")}, **{f"ansi{i}": c for i, c in enumerate(colors["ansi"])}}
    wrong = {}
    for field, value in given.items():
        typed = str(value or "").strip()
        if re.fullmatch(r"#?([0-9a-fA-F]{3}){1,2}", typed):
            given[field] = color(typed)
        else:
            wrong[field] = "Not a color. Use six digits, such as #1E90FF" if typed else "Type a color, such as #1E90FF"
    if wrong:
        raise Refused(json.dumps(wrong), "colors")
    bg, ink = given["background"], "#000000" if is_light(given["background"]) else "#FFFFFF"
    keys = {"background": bg, "accent": given["accent"], "foreground": readable(given["foreground"], [bg], 4.5, ink)}
    for key, name in (("cursor", "cursor-color"), ("selection", "selection-background")):
        with contextlib.suppress(ValueError):
            keys[name] = color(str(colors.get(key) or ""))
    if "cursor-color" in keys:
        keys["cursor-color"] = readable(keys["cursor-color"], [bg], 3, ink)
    theme = build(keys, [given[f"ansi{i}"] for i in range(16)])
    changed = {k: c for k, c in (("background", theme["colors"]["background"]), ("foreground", theme["foreground"]), ("accent", theme["colors"]["accent"])) if c != given[k]}
    # black on a dark background and white on a light one are meant to be faint
    faint = (7, 15) if is_light(bg) else (0, 8)
    return theme, {"changed": changed, "faint": [i for i, c in enumerate(theme["ansi"]) if i not in faint and ratio(c, bg) < 3]}


def files_of(name, out):
    if not isinstance(name, str) or not MINE.fullmatch(name):
        raise ValueError("only your own themes can be changed")
    rest = name.removeprefix("dactyl-")
    return [out / f"{form}.json" for form in (name, f"dactyl-glass-{rest}", f"dactyl-frost-{rest}")]


def keep(solid, name, out, with_glass, was=None):
    """writes a theme, with glass forms when it or the theme it was has them, and says what it is called"""
    if with_glass or any(p.exists() for n in (f"dactyl-my-{name}", was) if n for p in files_of(n, out)[1:]):
        themes = {f"dactyl-my-{name}": solid} | glass_forms(solid, f"my-{name}")
    else:
        themes = {f"dactyl-my-{name}": solid}
    save(themes, name, out, True, told=lambda _path: None)
    return {"name": f"dactyl-my-{name}", "light": is_light(solid["background"]), "colors": solid["colors"]}


def free(solid, name, out):
    """the name itself, or with a number when another theme has it"""
    for n in range(1, 1000):
        tried = name if n == 1 else f"{name[:55]}-{n}"
        path = out / f"dactyl-my-{tried}.json"
        if not os.path.lexists(path):
            return tried
        with contextlib.suppress(ValueError, OSError):
            if json.loads(read(path)) == solid:
                return tried
    raise ValueError("there are too many themes of that name")


def answer(asked, out):
    """do: found | preview {colors} | add {from or file, glass} | save {colors, name, was, glass} | remove {name}"""
    do = asked.get("do")
    if do == "found":
        return found()
    if do == "preview":
        theme, notes = own(asked.get("colors"))
        return {"colors": theme["colors"], "light": is_light(theme["background"]), "background": theme["background"],
                "foreground": theme["foreground"], "ansi": theme["ansi"], **notes}
    if do == "remove":
        for path in files_of(asked.get("name"), out):
            path.unlink(missing_ok=True)
        return {}
    if do == "add":
        if asked.get("from"):
            name, text = in_ghostty(str(asked["from"]))
        else:
            name, text = Path(asked["file"]).name, read(Path(asked["file"]))
            if all(re.search(rf"^\s*{k}\s*=", text, re.M) for k in ("background", "foreground")):
                text = ghostty_source(text)
        solid = convert(text)
        out.mkdir(parents=True, exist_ok=True)
        try:
            plain = slug(name)
        except ValueError:
            plain = "theme"
        return keep(solid, free(solid, plain, out), out, asked.get("glass"))
    if do == "save":
        solid, _notes = own(asked.get("colors"))
        try:
            name = slug(str(asked.get("name") or ""))
        except ValueError:
            raise Refused("Give it a name with letters or digits", "name")
        was = asked.get("was")
        if was is not None:
            files_of(was, out)
        same = was == f"dactyl-my-{name}"
        if not same and os.path.lexists(out / f"dactyl-my-{name}.json"):
            raise Refused("You already have a theme with this name", "name")
        out.mkdir(parents=True, exist_ok=True)
        return keep(solid, name, out, asked.get("glass"), was)
    raise ValueError("not something the window asks")


def reply(request, out):
    try:
        said = answer(json.loads(request), out)
    except Refused as e:
        return {"error": str(e), "field": e.field} if e.field != "colors" else {"error": "Some colors are not right", "wrong": json.loads(str(e))}
    except OSError as e:
        return {"error": e.strerror or "the file could not be used"}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        return {"error": str(e)}
    return said


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", type=Path, metavar="FILE", help="a Ghostty theme file")
    ap.add_argument("--glass", action="store_true", help="also write the glass and frost forms")
    ap.add_argument("--glass-of", metavar="NAME", help="write the glass and frost forms of a theme already there")
    ap.add_argument("--window", metavar="REQUEST", help=argparse.SUPPRESS)
    ap.add_argument("--name", help="name the theme this instead of after the file (one FILE only)")
    ap.add_argument("--replace", action="store_true", help="write over an imported theme of the same name")
    ap.add_argument("--out", type=Path, metavar="FOLDER", help="write the themes here")
    a = ap.parse_args()
    if bool(a.files) + (a.glass_of is not None) + (a.window is not None) != 1:
        ap.error("give one or more theme files, or --glass-of NAME")
    if a.name is not None and len(a.files) > 1:
        ap.error("--name takes one FILE")
    home = os.environ.get("DACTYL_APP_HOME") or os.environ.get("HERDR_APP_HOME") or Path.home() / ".herdr-app-dactyl"
    out = a.out or Path(home) / "themes"
    if a.window is not None:
        print(json.dumps(reply(a.window, out)))
        return
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        sys.exit(f"cannot use {out} as the themes folder: {e.strerror}")
    if a.glass_of is not None:
        try:
            add_glass(a.glass_of, out, a.replace)
        except (OSError, ValueError) as e:
            sys.exit(f"{printable(a.glass_of)}: {e}")
        return
    failed = 0
    for f in a.files:
        try:
            add(f, slug(f.name if a.name is None else a.name), out, a.replace, a.glass)
        except (OSError, ValueError) as e:
            failed = 1
            print(f"{printable(f)}: {e}", file=sys.stderr)
    sys.exit(failed)


if __name__ == "__main__":
    main()
