#!/usr/bin/env python3
"""Copy dactyl's program tiles into the linux client and write their data module.

usage: build_icons.py [design_icons_dir]

reads brand/icons/<name>.svg and <name>-wide.svg (sample stack-, wide-stack- and
deck- files are skipped) and writes:
  clients/linux/icons/tiles/<name>.svg, <name>-wide.svg   finished tiles for image()
  clients/linux/icons/marks/<name>.svg                     one-colour marks for svg()
  clients/linux/shared/dactyl-icon-data.js                 tile and mark colours
  clients/linux/programs.json                              programs herdr's table lacks
"""
import json
import pathlib
import re
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parents[1] / "brand" / "icons"
SAMPLE = re.compile(r"^(stack|wide-stack|deck)-")
MARK = re.compile(r'<g filter="url\(#ash\)" transform="translate\(([\d.]+) ([\d.]+)\) scale\(([\d.]+)\)">(.*)</g></svg>\s*$', re.S)
BG = re.compile(r'</defs><path d="[^"]*" fill="(#[0-9A-Fa-f]{6})"')
# programs herdr's built-in table does not list: key (process name) -> (name, tile, other process names)
ADDED = {
    "droid": ("Droid", "droid", []),
    "devin": ("Devin", "devin", []),
    "junie": ("Junie", "junie", []),
    "bob": ("Bob", "bob", []),
    "omp": ("omp", "omp", []),
    "micro": ("micro", "micro", []),
    "kak": ("Kakoune", "kakoune", []),
    "btop": ("btop", "btop", []),
    "k9s": ("k9s", "k9s", []),
    "yazi": ("Yazi", "yazi", []),
    "ranger": ("ranger", "folder", []),
    "lf": ("lf", "folder", []),
    "nnn": ("nnn", "folder", []),
    "bat": ("bat", "bat", []),
    "more": ("more", "file", []),
    "delta": ("delta", "delta", []),
    "rclone": ("rclone", "rclone", []),
    "clang": ("Clang", "clang", ["gcc", "cc", "clang++", "g++"]),
    "jj": ("Jujutsu", "jj", []),
    "pixi": ("Pixi", "pixi", []),
    "mise": ("mise", "mise", []),
    "bazel": ("Bazel", "bazel", ["bazelisk"]),
    "task": ("Task", "task", []),
    "moon": ("moon", "moon", []),
    "stripe": ("Stripe", "stripe", []),
    "shopify": ("Shopify", "shopify", []),
    "duckdb": ("DuckDB", "duckdb", []),
    "snowsql": ("Snowflake", "snowflake", []),
    "jq": ("jq", "json", ["jless"]),
    # vercel's fx; the command name it runs under is unconfirmed and `fx` is also a json viewer
    "fx": ("fx", "fx", []),
    "glow": ("Glow", "markdown", ["mdcat"]),
    "orb": ("OrbStack", "orbstack", []),
    "tilt": ("Tilt", "tilt", []),
    "tofu": ("OpenTofu", "terraform", []),
    "packer": ("Packer", "packer", []),
    "vagrant": ("Vagrant", "vagrant", []),
    "vault": ("Vault", "vault", []),
    "consul": ("Consul", "consul", []),
    "nomad": ("Nomad", "nomad", []),
    "waypoint": ("Waypoint", "waypoint", []),
    "railway": ("Railway", "railway", []),
    "render": ("Render", "render", []),
    "heroku": ("Heroku", "heroku", []),
    "modal": ("Modal", "modal", []),
    "tailscale": ("Tailscale", "tailscale", []),
    "az": ("Azure CLI", "azure", []),
}
# the app icon, a picture without a one-colour mark: its colours are the sky's and the mascot's
LOGO = ("dactyl", ["#6C93FF", "#FFFFFF"])
INK = re.compile(r'(?:fill|stroke)="(#[0-9A-Fa-f]{3,6})"')


def main():
    tiles_out = ROOT / "icons" / "tiles"
    marks_out = ROOT / "icons" / "marks"
    for d in (tiles_out, marks_out):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    data = {}
    for f in sorted(SRC.glob("*.svg")):
        if SAMPLE.match(f.name):
            continue
        shutil.copyfile(f, tiles_out / f.name)
        if f.stem.endswith("-wide"):
            continue
        if f.stem == LOGO[0]:
            data[f.stem] = LOGO[1]
            continue
        text = f.read_text()
        bg = BG.search(text)
        mark = MARK.search(text)
        if not bg or not mark:
            sys.exit(f"unexpected tile structure: {f}")
        x, y, _scale, body = mark.groups()
        size = 64 - 2 * float(x)
        inks = [c for c in INK.findall(body)]
        ink = inks[0] if inks else "#FFFFFF"
        marks_out.joinpath(f.name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="{x} {y} {size:g} {size:g}">'
            f'<g transform="translate({x} {y}) scale({_scale})">{body}</g></svg>\n'
        )
        data[f.stem] = [bg.group(1).upper(), ink.upper()]
    rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(data.items()))
    js = "export const TILES = {\n" + rows + "\n};\n"
    (ROOT / "shared" / "dactyl-icon-data.js").write_text(js)
    programs = {}
    for key, (name, tile, match) in ADDED.items():
        if tile not in data:
            sys.exit(f"no tile {tile} for {key}")
        entry = {"name": name, "icon": f"dactyl/icons/marks/{tile}.svg", "tint": True,
                 "tile": data[tile][0], "color": data[tile][1]}
        if match:
            entry["match"] = match
        programs[key] = entry
    (ROOT / "programs.json").write_text(json.dumps({"programs": programs}, indent=2) + "\n")
    print(f"{len(data)} tiles from {SRC}, {len(programs)} programs added")


if __name__ == "__main__":
    main()
