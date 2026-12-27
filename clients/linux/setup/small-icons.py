#!/usr/bin/env python3
"""Write the small copies of the program tiles that a zoomed-out window draws.

usage: small-icons.py ICONS_DIR

the window turns an svg file into a picture at twice the size the file states and
shrinks that to fit, dropping pixels when the picture is far larger than its place.
so each tile in tiles/, si/ and deck/ is copied to small/<height>/ with only the
stated size changed. dactyl-icons.js picks the copy (SMALL lists the same heights).
"""
import pathlib
import re
import sys

HEIGHTS = (12, 16, 24)
TILE = 64
SIZE = re.compile(r'(<svg\b[^>]*?) width="([\d.]+)" height="([\d.]+)"')


def main(folder):
    icons = pathlib.Path(folder)
    for group in ("tiles", "si", "deck/tiles", "deck/si"):
        outs = [(icons / "small" / str(h) / group, h / TILE) for h in HEIGHTS]
        for out, _ in outs:
            out.mkdir(parents=True, exist_ok=True)
        for f in (icons / group).glob("*.svg"):
            text = f.read_text()
            for out, k in outs:
                small, n = SIZE.subn(lambda m: f'{m[1]} width="{float(m[2]) * k:g}" height="{float(m[3]) * k:g}"', text, count=1)
                if not n:
                    sys.exit(f"no size in {f}")
                (out / f.name).write_text(small)


if __name__ == "__main__":
    main(sys.argv[1])
