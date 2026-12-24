#!/usr/bin/env python3
"""turns Ghostty theme files into Dactyl themes

  import-theme.py FILE... [--name NAME] [--replace] [--glass] [--out FOLDER]
  import-theme.py --glass-of NAME [--replace] [--out FOLDER]

each FILE becomes a theme named after it with "my-" in front, so an update never writes over it.
glass and frost forms, for the glass layouts, are only written when asked for, with --glass
for a new import or --glass-of for a theme that is already there. every theme file shows
in the app's settings, so make the ones you use.
the terminal colors are kept as they are. the window's colors are worked out from them.
without --out the themes go to the themes folder of DACTYL_APP_HOME, HERDR_APP_HOME
or ~/.herdr-app-dactyl
"""
import argparse, importlib.util, json, os, re, sys, tempfile, unicodedata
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


def color(value):
    value = value.strip().strip("\"'")
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        raise ValueError(f"not a color: {printable(value)[:40] or 'nothing'} (use #rrggbb)")
    return "#" + value.lstrip("#").upper()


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
                n, _, value = (p.strip() for p in value.partition("="))
                if n.isdigit() and int(n) < 16:
                    ansi[int(n)] = color(value)
            elif key in wanted[:2]:
                keys[key] = color(value)
            elif key in wanted[2:] and re.fullmatch(r"#?[0-9a-fA-F]{6}", value.strip("\"'")):
                keys[key] = color(value)
        except ValueError as e:
            raise ValueError(f"line {number}: {e}")
    missing = [k for k in wanted[:2] if k not in keys] + [f"palette {n}" for n in range(16) if n not in ansi]
    if missing:
        raise ValueError("missing " + ", ".join(missing))
    return keys, [ansi[n] for n in range(16)]


def convert(source):
    keys, ansi = parse(source)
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
    r = rgb(cursor)
    accent = readable(cursor if max(r) - min(r) > 48 else ansi[4], grounds, 3, ink)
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
    spec = importlib.util.spec_from_file_location("build_glass", Path(__file__).resolve().with_name("build-glass.py"))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    light = is_light(solid["colors"]["background"])
    ink, paper = ("#000000", "#FFFFFF") if light else ("#FFFFFF", "#000000")
    out = build.theme(solid, look, light)
    c = out["colors"]
    for k in ("foreground", "blocked", "needs", "done", "failed", "accent"):
        c[k] = solid["colors"][k]
    c["muted"], c["dim"] = solid["colors"]["muted"], solid["colors"]["dim"]
    for more in range(0, 256, 4):
        for k in ("chrome", "well", "popover"):
            c[k] = c[k][:7] + f"{min(255, int(build.theme(solid, look, light)['colors'][k][7:9], 16) + more):02X}"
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


def save(themes, name, out, replace):
    files = {out / f"{n}.json": json.dumps(t, indent=2) + "\n" for n, t in themes.items()}
    for target, text in files.items():
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"{target} is not a plain file, so it was left alone")
        if target.exists() and not replace and target.read_bytes() != text.encode():
            raise ValueError(f"a theme named {name} is already there and differs. use --replace or --name")
    for target, text in files.items():
        write(target, text)
        print(target)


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", type=Path, metavar="FILE", help="a Ghostty theme file")
    ap.add_argument("--glass", action="store_true", help="also write the glass and frost forms")
    ap.add_argument("--glass-of", metavar="NAME", help="write the glass and frost forms of a theme already there")
    ap.add_argument("--name", help="name the theme this instead of after the file (one FILE only)")
    ap.add_argument("--replace", action="store_true", help="write over an imported theme of the same name")
    ap.add_argument("--out", type=Path, metavar="FOLDER", help="write the themes here")
    a = ap.parse_args()
    if bool(a.files) == (a.glass_of is not None):
        ap.error("give one or more theme files, or --glass-of NAME")
    if a.name is not None and len(a.files) > 1:
        ap.error("--name takes one FILE")
    home = os.environ.get("DACTYL_APP_HOME") or os.environ.get("HERDR_APP_HOME") or Path.home() / ".herdr-app-dactyl"
    out = a.out or Path(home) / "themes"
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
