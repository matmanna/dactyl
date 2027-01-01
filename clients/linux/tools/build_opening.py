#!/usr/bin/env python3
"""draws the pictures of the first start from assets/dactyl.svg: the sky, the mascot without its eye, and the whole icon at a few sizes

usage: build_opening.py [OUT_DIR]
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "mods/dactyl-opening"
TILE = "M15 0H49A15 15 0 0 1 64 15V49A15 15 0 0 1 49 64H15A15 15 0 0 1 0 49V15A15 15 0 0 1 15 0Z"
CORNER = "L41.6 64L15 64A15 15 0 0 1 0 49L0 40.8"
SHOULDER = '<path d="M38.5 58.5C43'
SIZES = (1200, 600, 300, 224)
# the mascot goes on below the picture, for when its spring lifts it too far
DEEP = 70
# there is nothing of it above this
TOP = 4


def save(svg, name, width, quality=94):
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "a.png"
        subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(png)], input=svg.encode(), check=True)
        from PIL import Image
        Image.open(png).save(OUT / f"{name}.webp", quality=quality, alpha_quality=100, method=6)


def swapped(text, old, new):
    if old not in text:
        sys.exit(f"dactyl.svg has changed: no {old[:40]}")
    return text.replace(old, new)


def box(svg, height, top=0):
    return re.sub(r"<svg [^>]*>", f'<svg viewBox="0 {top} 64 {height - top}" width="64" height="{height - top}" xmlns="http://www.w3.org/2000/svg">', svg, count=1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    svg = swapped((ROOT / "assets/dactyl.svg").read_text(), TILE, "M0 0H64V64H0Z")
    whole = swapped(svg, CORNER, "L41.6 64L0 64L0 40.8")
    for size in SIZES:
        save(box(whole, 64), f"icon-{size}", size)
    head, art = svg.split("</defs>", 1)
    sky, mascot = art.split(SHOULDER, 1)
    save(box(f"{head}</defs>{sky}</svg>", 64), "sky", 320, 98)
    deep = swapped(f"{head}</defs>{SHOULDER}{mascot}", "M0 0H64V64H0Z", f"M0 0H64V{DEEP}H0Z")
    deep = swapped(deep, CORNER, f"L42 {DEEP}L0 {DEEP}L0 40.8")
    deep = swapped(deep, "42.6 64L38.5 64Z", f"42.6 64L38.5 {DEEP}Z")
    deep = re.sub(r'<ellipse cx="33" cy="33"[^>]*/>', "", deep)
    save(box(deep, DEEP, TOP), "mascot", 1024)


if __name__ == "__main__":
    main()
