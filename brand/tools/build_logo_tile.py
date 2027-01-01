#!/usr/bin/env python3
"""Write Dactyl's own program tile from the app icon: the picture fills the tile, sky and all.

usage: build_logo_tile.py   (then clients/linux/tools/build_icons.py, build_decks.py)

build_icons.py also writes icons/marks and programs.json, which have been edited by hand since: restore those two

reads brand/app-icon.svg, writes brand/icons/dactyl.svg and dactyl-wide.svg
"""
import pathlib
import re

BRAND = pathlib.Path(__file__).resolve().parents[1]
ROUNDED = "M15 0H49A15 15 0 0 1 64 15V49A15 15 0 0 1 49 64H15A15 15 0 0 1 0 49V15A15 15 0 0 1 15 0Z"
# how far the picture moves up in the wide tile, which shows less of its height
UP = 9


def rr(w, h, r):
    return f"M{r} 0H{w-r}A{r} {r} 0 0 1 {w} {r}V{h-r}A{r} {r} 0 0 1 {w-r} {h}H{r}A{r} {r} 0 0 1 0 {h-r}V{r}A{r} {r} 0 0 1 {r} 0Z"


def main():
    art = re.search(r"<svg[^>]*>(.*)</svg>", (BRAND / "app-icon.svg").read_text(), re.S)[1]
    art = re.sub(r"_[A-Za-z0-9]+_p2310", "d", re.sub(r">\s+<", "><", art.strip()))
    # the tile rounds the corners
    art = art.replace(ROUNDED, "M0 0H64V64H0Z").replace("L15 64A15 15 0 0 1 0 49L0 40.8", "L0 64L0 40.8")
    for name, w, r, up in (("dactyl", 64, 15, 0), ("dactyl-wide", 82, 18, UP)):
        k = w / 64
        (BRAND / "icons" / f"{name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="64" viewBox="0 0 {w} 64">'
            f'<defs><clipPath id="tile"><path d="{rr(w, 64, r)}"/></clipPath></defs>'
            f'<g clip-path="url(#tile)"><g transform="translate(0 {-up}) scale({k:g})">{art}</g></g></svg>\n')


if __name__ == "__main__":
    main()
