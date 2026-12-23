#!/usr/bin/env python3
"""turns Ghostty theme files into Dactyl themes

  import-theme.py FILE... [--out FOLDER]

the terminal colors are kept as they are. the window's colors are worked out from them.
without --out the themes go to the themes folder of HERDR_APP_HOME, or ~/.herdr-app-dactyl
"""
import argparse, json, os, re, sys
from pathlib import Path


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


def parse(text):
    keys, ansi = {}, {}
    for line in text.splitlines():
        key, eq, value = (p.strip() for p in line.partition("="))
        if not eq or key.startswith("#"):
            continue
        if key == "palette":
            n, _, value = (p.strip() for p in value.partition("="))
            if n.isdigit():
                ansi[int(n)] = color(value)
        else:
            keys[key] = value
    missing = [k for k in ("background", "foreground") if k not in keys] + [f"palette {n}" for n in range(16) if n not in ansi]
    if missing:
        raise ValueError("missing " + ", ".join(missing))
    return {k: color(v) for k, v in keys.items() if re.fullmatch(r"#?[0-9a-fA-F]{6}", v)}, [ansi[n] for n in range(16)]


def color(value):
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        raise ValueError(f"not a color: {value[:40]}")
    return "#" + value.lstrip("#").upper()


def convert(text):
    keys, ansi = parse(text)
    bg, fg = keys["background"], keys["foreground"]
    light = luminance(bg) > luminance(fg)
    ink = "#000000" if light else "#FFFFFF"
    chrome = mix(bg, ink, 0.05)
    popover = bg if light else mix(bg, ink, 0.09)
    hover, selected = mix(bg, ink, 0.09 if light else 0.11), mix(bg, ink, 0.13 if light else 0.15)
    border = mix(bg, ink, 0.16)
    grounds = [bg, chrome, popover, hover, selected]
    text = lambda c: readable(c, grounds, 4.5, ink)
    cursor = keys.get("cursor-color", fg)
    r = rgb(cursor)
    accent = readable(cursor if max(r) - min(r) > 48 else ansi[4], grounds, 3, ink)
    on_accent = max(("#000000", "#FFFFFF"), key=lambda c: ratio(c, accent))
    fg_ui, muted, dim = text(fg), text(mix(fg, bg, 0.22)), text(mix(fg, bg, 0.38))
    selection = keys.get("selection-background", mix(bg, fg, 0.25))
    for step in range(101):
        if ratio(fg, mix(selection, bg, step / 100)) >= 4.5:
            selection = mix(selection, bg, step / 100)
            break
    blocked = text(ansi[3])
    colors = {
        "background": bg, "canvas": chrome, "chrome": chrome, "surface": bg, "popover": popover, "raised": popover if not light else bg,
        "hover": hover, "selected": selected, "border": border, "input": readable(border, [chrome, popover], 3, ink),
        "foreground": fg_ui, "muted": muted, "dim": dim, "accent": accent, "accent_foreground": on_accent,
        "solid": accent, "solid_foreground": on_accent, "working": muted, "blocked": blocked, "done": text(ansi[2]),
        "failed": text(ansi[1]), "idle": dim, "unknown": dim, "select": accent, "needs": blocked,
        "hairline": border, "ring": border, "split": border, "grip": border,
        "selection": selection, "cursor": cursor, "well": bg,
    }
    return {"background": bg, "foreground": fg, "selection": selection, "cursor": cursor, "ansi": ansi, "colors": colors}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = a.out or Path(os.environ.get("HERDR_APP_HOME") or Path.home() / ".herdr-app-dactyl") / "themes"
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for f in a.files:
        slug = re.sub(r"[^a-z0-9]+", "-", f.name.lower()).strip("-")
        target = out / f"dactyl-{slug}.json"
        try:
            theme = json.dumps(convert(f.read_text()), indent=2) + "\n"
            if target.exists() and target.read_text() != theme:
                raise ValueError(f"{target} exists and differs")
            target.write_text(theme)
            print(target)
        except (OSError, ValueError) as e:
            failed = 1
            print(f"{f}: {e}", file=sys.stderr)
    sys.exit(failed)


if __name__ == "__main__":
    main()
