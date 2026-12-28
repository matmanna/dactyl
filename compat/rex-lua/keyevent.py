"""a rex key event as what dactyl-core types: {"text": ...}, {"key": ...}, or None for a release"""
import re

from rexkeys import MODS

NAMED = {"numpad_enter": "enter", "escape": "esc", "arrow_up": "up", "arrow_down": "down", "arrow_left": "left",
         "arrow_right": "right", "page_up": "pageup", "page_down": "pagedown"}
SIGNS = {"minus": "-", "equal": "=", "bracket_left": "[", "bracket_right": "]", "backslash": "\\", "semicolon": ";",
         "quote": "'", "backquote": "`", "comma": ",", "period": ".", "slash": "/"}


def typed(payload):
    if payload.get("action") == "release":
        return None
    key = str(payload.get("key") or payload.get("keybinding"))
    mods = payload.get("mods") or ""
    mods = [MODS.get(str(m).lower(), str(m).lower()) for m in (mods if isinstance(mods, list) else re.split(r"[+,\s]+", str(mods))) if m]
    text = payload.get("text") or ""
    if key.startswith(("key_", "digit_")) and len(key.split("_", 1)[1]) == 1:
        name = key.split("_", 1)[1]
    else:
        name = NAMED.get(key) or SIGNS.get(key) or key
    plain = len(name) == 1 or name == "space"
    if text and plain and not set(mods) - {"shift"}:
        return {"text": text}
    return {"key": "+".join(mods + [name])}
