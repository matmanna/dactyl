#!/usr/bin/env python3
"""Pre-rotate every wide tile for tab decks, since the mod toolkit has no rotation.

usage: build_decks.py   (run after build_icons.py and build_simple_icons.py)

geometry follows design/tools/build_icons.py: deck positions 0..3 rotate the
82x64 wide tile by -5, 3, 8, 12 degrees about its centre. each output sits
centred on a 104x92 canvas so every angle shares one size. the ring (the
3.5 unit rounded rect behind each tile) is written once per angle as a
one-colour svg that mods tint with the colour behind the deck.

writes clients/linux/icons/deck/{tiles,si}/<name>.<i>.svg and deck/ring.<i>.svg
"""
import pathlib
import re
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
ICONS = ROOT / "icons"
ROT = [-5, 3, 8, 12]
CW, CH = 104, 92


def rr(x, y, w, h, r):
    return (f"M{x+r} {y}H{x+w-r}A{r} {r} 0 0 1 {x+w} {y+r}V{y+h-r}A{r} {r} 0 0 1 {x+w-r} {y+h}"
            f"H{x+r}A{r} {r} 0 0 1 {x} {y+h-r}V{y+r}A{r} {r} 0 0 1 {x+r} {y}Z")


def canvas(body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}">{body}</svg>\n')


def main():
    out = ICONS / "deck"
    if out.exists():
        shutil.rmtree(out)
    count = 0
    for group in ("tiles", "si"):
        (out / group).mkdir(parents=True)
        for f in sorted((ICONS / group).glob("*-wide.svg")):
            inner = re.search(r"<svg[^>]*>(.*)</svg>", f.read_text(), re.S).group(1)
            name = f.name[: -len("-wide.svg")]
            for i, a in enumerate(ROT):
                body = f'<g transform="rotate({a} {CW/2} {CH/2}) translate({(CW-82)/2} {(CH-64)/2})">{inner}</g>'
                (out / group / f"{name}.{i}.svg").write_text(canvas(body))
                count += 1
    for i, a in enumerate(ROT):
        ring = rr(CW / 2 - 44.5, CH / 2 - 35.5, 89, 71, 21.5)
        (out / f"ring.{i}.svg").write_text(canvas(f'<path d="{ring}" fill="#000" transform="rotate({a} {CW/2} {CH/2})"/>'))
    print(f"{count} rotated tiles, 4 rings")


if __name__ == "__main__":
    main()
