#!/usr/bin/env python3
"""Swaps Herdr's name for Dactyl's in the text of herdr-app's built-in mods inside one app home."""
import os
import sys
from pathlib import Path

SWAPS = {
    "machine-add/main.js": [
        ("box at home: Herdr reaches it over ssh", "box at home: Dactyl reaches it over ssh"),
        ("or installing herdr-core there). Run \\`hc machine add ${quoted}\\` in a terminal. \\`hc machine --help\\`",
         "or installing dactyl-core there). Run \\`dcore machine add ${quoted}\\` in a terminal. \\`dcore machine --help\\`"),
        ("Give herdr-core Full Disk Access there", "Give dactyl-core Full Disk Access there"),
        ("const command = `hc machine add ${shellArg(target)}`;", "const command = `dcore machine add ${shellArg(target)}`;"),
    ],
    "menu/main.js": [
        ('"Use Herdr right-click menu"', '"Use Dactyl right-click menu"'),
    ],
}


def main():
    home = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HERDR_APP_HOME", ""))
    if not (home / "mods").is_dir():
        sys.exit(f"no mods folder in {home}")
    for name, swaps in SWAPS.items():
        path = home / "mods" / name
        if not path.is_file():
            print(f"skipped {name}: not installed yet")
            continue
        text = path.read_text()
        done = 0
        for old, new in swaps:
            if old in text:
                text = text.replace(old, new)
                done += 1
        if done:
            path.write_text(text)
        print(f"{name}: {done} changed")


if __name__ == "__main__":
    main()
