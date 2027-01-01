"""Where Ghostty keeps its config and themes on this computer, and what they say.

Only read here, by import-theme.py and bring-over.py.
https://ghostty.org/docs/config and https://ghostty.org/docs/features/theme say which files count and in which order.
"""
import os
import re
import shutil
import sys

COLORS = ("palette", "background", "foreground", "cursor-color", "selection-background")
LARGEST = 32 << 20


def config_home():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "ghostty")


def config_files():
    """in the order Ghostty reads them: a later one wins"""
    folders = [config_home()]
    if sys.platform == "darwin":
        folders.append(os.path.expanduser("~/Library/Application Support/com.mitchellh.ghostty"))
    return [os.path.join(folder, name) for folder in folders for name in ("config", "config.ghostty")]


def own_themes():
    return os.path.join(config_home(), "themes")


def shipped_themes():
    """the first themes folder of an installed Ghostty, or None"""
    found = [os.path.join(os.environ["GHOSTTY_RESOURCES_DIR"], "themes")] if os.environ.get("GHOSTTY_RESOURCES_DIR") else []
    program = shutil.which("ghostty")
    folder = os.path.dirname(os.path.realpath(program)) if program else "/"
    # Ghostty looks for its files the same way, up from the program
    while folder != "/":
        found += [os.path.join(folder, "share/ghostty/themes"), os.path.join(folder, "Contents/Resources/ghostty/themes")]
        folder = os.path.dirname(folder)
    found += ["/usr/share/ghostty/themes", "/usr/local/share/ghostty/themes"]
    if sys.platform == "darwin":
        found += [os.path.join(apps, "Ghostty.app/Contents/Resources/ghostty/themes") for apps in ("/Applications", os.path.expanduser("~/Applications"))]
    return next((f for f in found if os.path.isdir(f)), None)


def contents(path):
    """opening a pipe would wait for its other end"""
    if not os.path.isfile(path) or os.path.getsize(path) > LARGEST:
        raise ValueError("not a file this can read")
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def settings(files, unreadable=None):
    """{key: its values, in the order Ghostty reads them}. files that are there and cannot be read go in unreadable"""
    out, waiting, seen = {}, list(files), set()
    while waiting and len(seen) < 20:
        path = waiting.pop(0)
        if not os.path.exists(path) or (path := os.path.realpath(path)) in seen:
            continue
        seen.add(path)
        try:
            lines = contents(path).splitlines()
        except (OSError, ValueError):
            if unreadable is not None:
                unreadable.append(path)
            continue
        for line in lines:
            key, eq, value = (p.strip() for p in line.partition("="))
            if not eq or key.startswith("#"):
                continue
            value = value.strip('"')
            if key == "config-file":
                waiting.append(os.path.join(os.path.dirname(path), os.path.expanduser(value.removeprefix("?").strip('"'))))
            elif value:
                out.setdefault(key, []).append(value)
            else:
                out.pop(key, None)
    return out


def picked(config):
    """{"light": name, "dark": name}, or {None: name} for one theme, or {}"""
    value = (config.get("theme") or [""])[-1]
    halves = {half: name.strip() for half, name in re.findall(r"(light|dark)\s*:([^,]+)", value)}
    return halves or ({None: value} if value else {})


def theme_file(name):
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    if "/" in name:
        return None
    return next((p for folder in (own_themes(), shipped_themes()) if folder and os.path.isfile(p := os.path.join(folder, name))), None)


def color_lines(config):
    """the colors written in the config itself, which win over the theme's"""
    return [f"{key} = {value}" for key in COLORS for value in config.get(key, [])]
