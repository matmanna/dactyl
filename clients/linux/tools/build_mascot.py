#!/usr/bin/env python3
"""draws the welcome mascot from assets/dactyl.svg: the face with no eye or wing, and the wing at each angle of the wave"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "mods/dactyl-welcome"
ANGLES = range(-18, 13, 3)
PIVOT = "40 63"


def png(svg, name):
    subprocess.run(["rsvg-convert", "-w", "256", "-h", "256", "-o", str(OUT / name)], input=svg.encode(), check=True)


def main():
    svg = (ROOT / "assets/dactyl.svg").read_text()
    head, rest = svg.split("</defs>", 1)
    head = re.sub(r'<svg [^>]*>', '<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">', head, count=1)
    start = rest.index('<path d="M38.5 58.5C43')
    end = rest.index("<g clip-path", start)
    wing = rest[start:end]
    face = re.sub(r'<ellipse cx="33" cy="33"[^>]*/>', "", rest[:start] + rest[end:])
    png(f"{head}</defs>{face}", "face.png")
    body = re.search(r'<clipPath id="[^"]*p"><path d="([^"]+)"', head).group(1)
    tile = re.search(r'<clipPath id="[^"]*q"><path d="([^"]+)"', head).group(1)
    mask = f'<mask id="wing" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><path d="{tile}" fill="#fff"/><path d="{body}" fill="#000"/></mask>'
    for i, angle in enumerate(ANGLES):
        png(f'{head}{mask}</defs><g mask="url(#wing)"><g transform="rotate({angle} {PIVOT})">{wing}</g></g></svg>', f"wing-{i}.png")


if __name__ == "__main__":
    main()
