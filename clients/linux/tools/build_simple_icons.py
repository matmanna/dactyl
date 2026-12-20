#!/usr/bin/env python3
"""Build dactyl's simple icons fallback from a pinned simple-icons package.

usage: build_simple_icons.py PACKAGE_DIR [--commands FILE]

PACKAGE_DIR is an unpacked simple-icons@16.41.0 (fetch with
`npm pack simple-icons@16.41.0 --ignore-scripts` into clients/linux/.cache/;
nothing from the package is run, its json and svg files are read as data).

command names come from --commands (one per line) or, by default, every
executable on PATH. each command matches a slug only when
  - the reviewed alias table (simple-icons-aliases.json) names it, or
  - the command equals a slug exactly, is at least 4 characters and is not on
    the deny list (simple-icons-deny.txt)
entries whose `license` is present and not on LICENSE_ALLOW are skipped.

writes
  clients/linux/icons/si/<slug>.svg, <slug>-wide.svg   finished tiles, dactyl lighting
  clients/linux/icons/simple-icons-map.json            command -> slug and hex, for review
  clients/linux/shared/dactyl-simple-icons.js          the same map plus hand tiles, for mods
and prints every automatic match.
"""
import json
import os
import pathlib
import re
import sys

VERSION = "16.41.0"
ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
LICENSE_ALLOW = {"CC0-1.0", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"}

# tiles dactyl wants and has no glyph for; these sit at the hand-mapped level
HAND = {
    "react": "react",
    "nextjs": "nextdotjs",
    "kotlin": "kotlin",
    "tmux": "tmux",
    "google-cloud": "googlecloud",
    "java": "openjdk",
}


def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return .2126 * r + .7152 * g + .0722 * b


def rr(x, y, w, h, r):
    return (f"M{x+r} {y}H{x+w-r}A{r} {r} 0 0 1 {x+w} {y+r}V{y+h-r}A{r} {r} 0 0 1 {x+w-r} {y+h}"
            f"H{x+r}A{r} {r} 0 0 1 {x} {y+h-r}V{y+r}A{r} {r} 0 0 1 {x+r} {y}Z")


def colours(hexval):
    bg = "#" + hexval.upper()
    if lum(bg) < 0.08:
        bg = "#1C1D21"
    ink = "#111111" if lum(bg) > 0.6 else "#FFFFFF"
    return bg, ink


# same template as design/tools/build_icons.py body()
def tile(path_d, bg, ink, w):
    h = 64
    r = 15 if w == 64 else 18
    dark = lum(bg) < 0.08
    light = lum(bg) > 0.8
    edge = "rgba(255,255,255,0.16)" if dark else ("rgba(0,0,0,0.10)" if light else "rgba(255,255,255,0)")
    top = 0.10 if (light or dark) else 0.26
    p = "a"
    defs = (f'<linearGradient id="{p}hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{top}"/>'
            f'<stop offset="0.5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="{0.10 if light else 0.18}"/></linearGradient>'
            f'<radialGradient id="{p}gl" cx="0.28" cy="0.1" r="0.75"><stop offset="0" stop-color="#fff" stop-opacity="{0 if light else (0.08 if dark else 0.22)}"/>'
            f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<linearGradient id="{p}rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{0.3 if dark else 0.55}"/>'
            f'<stop offset="0.35" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            f'<filter id="{p}sh" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="1.1" stdDeviation="0.9" flood-color="#000" flood-opacity="{0.12 if light else 0.28}"/></filter>')
    t = rr(0, 0, w, h, r)
    mark = 37.5
    shapes = (f'<path d="{t}" fill="{bg}"/><path d="{t}" fill="url(#{p}hi)"/><path d="{t}" fill="url(#{p}gl)"/>'
              f'<path d="{rr(.75, .75, w-1.5, h-1.5, r-.75)}" fill="none" stroke="url(#{p}rim)" stroke-width="1.5"/>'
              f'<path d="{rr(.5, .5, w-1, h-1, r-.5)}" fill="none" stroke="{edge}" stroke-width="1"/>'
              f'<g filter="url(#{p}sh)" transform="translate({(w-mark)/2} 13.25) scale({mark/24})"><path d="{path_d}" fill="{ink}"/></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<defs>{defs}</defs>{shapes}</svg>\n')


def path_commands():
    names = set()
    for d in os.environ.get("PATH", "").split(os.pathsep):
        try:
            for e in os.scandir(d):
                if e.is_file() and os.access(e.path, os.X_OK):
                    names.add(e.name)
        except OSError:
            pass
    return names


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    pkg = pathlib.Path(args[0])
    meta = json.loads((pkg / "package.json").read_text())
    if meta.get("version") != VERSION:
        sys.exit(f"expected simple-icons {VERSION}, found {meta.get('version')}")
    if "--commands" in args:
        commands = {l.strip() for l in open(args[args.index("--commands") + 1]) if l.strip()}
    else:
        commands = path_commands()
    icons = {e["slug"]: e for e in json.loads((pkg / "data" / "simple-icons.json").read_text())}
    aliases = json.loads((TOOLS / "simple-icons-aliases.json").read_text())
    deny = set()
    for line in (TOOLS / "simple-icons-deny.txt").read_text().splitlines():
        if not line.startswith("#"):
            deny.update(line.split())

    def allowed(slug):
        lic = icons[slug].get("license")
        return lic is None or lic.get("type") in LICENSE_ALLOW

    skipped = set()
    chosen = {}
    for cmd, slug in aliases.items():
        if slug not in icons:
            print(f"alias {cmd} -> {slug}: no such slug", file=sys.stderr)
        elif not allowed(slug):
            skipped.add(slug)
        else:
            chosen[cmd] = slug
    auto = {}
    for cmd in sorted(commands):
        if cmd in chosen or cmd in deny or len(cmd) < 4 or cmd not in icons:
            continue
        if not allowed(cmd):
            skipped.add(cmd)
            continue
        auto[cmd] = cmd
    chosen.update(auto)
    for name, slug in HAND.items():
        if not allowed(slug):
            sys.exit(f"hand tile {name} uses {slug}, licence {icons[slug].get('license')}")

    out = ROOT / "icons" / "si"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.svg"):
        f.unlink()
    slugs = set(chosen.values()) | set(HAND.values())
    for slug in sorted(slugs):
        d = re.search(r'<path d="([^"]+)"', (pkg / "icons" / f"{slug}.svg").read_text()).group(1)
        bg, ink = colours(icons[slug]["hex"])
        (out / f"{slug}.svg").write_text(tile(d, bg, ink, 64))
        (out / f"{slug}-wide.svg").write_text(tile(d, bg, ink, 82))

    table = {cmd: [slug, colours(icons[slug]["hex"])[0]] for cmd, slug in sorted(chosen.items())}
    hand = {name: [slug, *colours(icons[slug]["hex"])] for name, slug in HAND.items()}
    (ROOT / "icons" / "simple-icons-map.json").write_text(json.dumps(
        {"version": VERSION, "commands": {c: {"slug": s, "hex": icons[s]["hex"]} for c, s in sorted(chosen.items())},
         "hand": {n: s for n, s in HAND.items()}}, indent=1) + "\n")
    rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in table.items())
    hrows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in hand.items())
    (ROOT / "shared" / "dactyl-simple-icons.js").write_text(
        f"// generated by tools/build_simple_icons.py from simple-icons {VERSION} (CC0-1.0)\n"
        f"export const SIMPLE = {{\n{rows}\n}};\nexport const HAND_TILES = {{\n{hrows}\n}};\n")

    print(f"aliases: {len(chosen) - len(auto)}, automatic matches: {len(auto)}, tiles: {len(slugs)}")
    print("automatic matches (review before shipping):")
    for cmd in sorted(auto):
        print(f"  {cmd:24} {icons[cmd]['title']}")
    if skipped:
        print("skipped for licence: " + ", ".join(f"{s} ({icons[s]['license'].get('type')})" for s in sorted(skipped)))


if __name__ == "__main__":
    main()
