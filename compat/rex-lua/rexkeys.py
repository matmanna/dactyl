"""rex key bindings in the window: how they are spelled in keys.json, and which of them it takes"""
import json
import os
import re

KEYS, SHIPPED = "keys.json", "dactyl/keys-default.json"
RECORD, LIST = "dactyl/rex-keys.json", "dactyl/rex-actions.json"
RUN_KEY = "dactyl-topbar.rex_key-"

MODS = {"cmd": "super", "command": "super", "opt": "alt", "option": "alt", "control": "ctrl", "win": "super", "meta": "super"}
NAMES = {"esc": "escape", "return": "enter", "page_up": "pageup", "page_down": "pagedown", "arrow_left": "left",
         "arrow_right": "right", "arrow_up": "up", "arrow_down": "down", "spc": "space", "del": "delete", "plus": "+"}
# rex writes a key by its place on the keyboard as [KeyX]
PLACES = {"minus": "-", "equal": "=", "bracketleft": "[", "bracketright": "]", "backslash": "\\", "semicolon": ";",
          "quote": "'", "backquote": "`", "comma": ",", "period": ".", "slash": "/", "arrowleft": "left",
          "arrowright": "right", "arrowup": "up", "arrowdown": "down"}
UNDER = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))
OVER = {under: over for over, under in UNDER.items()}
ORDER = ["ctrl", "alt", "shift", "super", "fn"]

# window commands for rex's client actions that luahost.CLIENT_ACTIONS has none for
EXTRA_ACTIONS = {
    "client.close": ("dactyl-topbar.close_pane", {}),
    "client.window.fullscreen.toggle": ("dactyl-topbar.fullscreen", {}),
    "client.navigate.back": ("dactyl-topbar.back", {}),
    "client.navigate.forward": ("dactyl-topbar.forward", {}),
    "client.notice.dismiss": ("dactyl-toast.dismiss", {}),
    "client.diagnostics": ("dactyl-topbar.diagnostics", {}),
    "client.key_hints.show": ("mod.open", {"=name": "dactyl-shortcuts"}),
    "client.host.switch": ("mod.open", {"=name": "dactyl-device-switcher"}),
    "client.block.reveal": ("pane.focus", {"block_id": "terminal"}),
    "pane.float": ("dactyl-topbar.float", {}),
    "pane.minimize_floating": ("dactyl-topbar.float_min", {}),
    "pane.copy_mode.enter": ("mod.open", {"=name": "dactyl-copy-mode"}),
    "session.undo_close": ("dactyl-topbar.undo_close", {}),
    "session.switch": ("mod.open", {"=name": "dactyl-palette"}),
    "session.new.on_host": ("dactyl-topbar.host", {}),
}


def split(chord):
    """one press as keys.json spells it: its modifiers and its key"""
    bits = [b for b in chord[:-1].split("-") if b] + ["-"] if chord.endswith("-") else chord.split("-")
    key = bits.pop() if bits else ""
    mods = {MODS.get(m.lower(), m.lower()) for m in bits}
    if re.fullmatch("[A-Z]", key):
        mods.add("shift")
    key = key.lower()
    if key in UNDER:
        key = UNDER[key]
        mods.add("shift")
    return mods, key


def norm(chord):
    """one spelling for each press, so ctrl-? and ctrl-shift-/ are the same key"""
    out = []
    for press in chord.split():
        mods, key = split(press)
        out.append("-".join([m for m in ORDER if m in mods] + [key]))
    return " ".join(out)


def window_key(key):
    """a rex key as keys.json writes it: presses apart, a shifted symbol by the symbol"""
    out = []
    for press in re.split(r"(?<=[^+])>(?=.)", key):
        last = press[-1:] if press.endswith("+") else press.rpartition("+")[2]
        mods = {MODS.get(m.lower(), m.lower()) for m in press[:len(press) - len(last)].split("+") if m}
        place = re.fullmatch(r"\[(?:key|digit)?(\w+)\]", last.lower())
        if place:
            last = PLACES.get(place.group(1), place.group(1))
        elif len(last) > 1:
            last = NAMES.get(last.lower(), last.lower())
        elif re.fullmatch("[A-Z]", last):
            mods.add("shift")
            last = last.lower()
        if "shift" in mods and last in OVER:
            mods.discard("shift")
            last = OVER[last]
        out.append("-".join([m for m in ORDER if m in mods] + [last]))
    return " ".join(out)


def event_key(key, mods=None):
    """a key event's key ("key_h" and "ctrl", or "ctrl+h") as dactyl-core takes it"""
    name = re.sub(r"^(?:key|digit)_(?=\w$)", "", key)
    if not mods or "+" in name[:-1]:
        return name
    given = mods if isinstance(mods, list) else re.split(r"[+,\s]+", str(mods))
    return "+".join([MODS.get(m.lower(), m.lower()) for m in given if m] + [name])


def binding_id(binding):
    """must match the id rex.lua makes"""
    text = (binding.get("mode") + "/" if binding.get("mode") else "") + binding["key"]
    return "key-" + re.sub(r"[^A-Za-z0-9]", lambda m: "-" if m.group() in "+>" else "_%02x" % ord(m.group()), text)


def read(path):
    try:
        with open(path) as f:
            value = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write(path, value):
    text = json.dumps(value, indent=2) + "\n"
    try:
        with open(path) as f:
            if f.read() == text:
                return
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def held(keys, chord):
    """every action keys.json has on a press or on the start of it, as (section, key, action)"""
    want = norm(chord).split()
    out = []
    for section, binds in keys.items():
        if not isinstance(binds, dict) or not (section in ("global", "terminal") or section.startswith("layout:dactyl")):
            continue
        for key, action in binds.items():
            have = norm(key).split()
            n = min(len(have), len(want))
            if action not in (None, "terminal") and have[:n] == want[:n]:
                out.append((section, key, action))
    return out


def typing(chord):
    """whether a press is one the person types with"""
    mods, key = split(chord.split()[0])
    return not mods & {"ctrl", "alt", "super"} and not re.fullmatch(r"f\d+", key)


def ours(action):
    return isinstance(action, str) and action.startswith(RUN_KEY)


def merge(keys, shipped, record, wanted):
    """put the bindings a configuration makes into keys.json's data. wanted and the result map a key to its action.

    A press something else holds is left alone. A key that was written once and is gone was removed by the person."""
    glob = keys.setdefault("global", {})
    ids = set(wanted.values())
    for section in list(keys.values()):
        if not isinstance(section, dict):
            continue
        for key in [k for k, a in section.items() if ours(a) and a not in ids or record.get(k) == a and wanted.get(k) != a]:
            del section[key]
            # a shortcut of the window's own that the person had given up for this one
            for name, value in (shipped.get("global") or {}).items():
                if norm(name) == norm(key) and not held(keys, name):
                    glob[name] = value
    new = {}
    for key, action in wanted.items():
        found = held(keys, key)
        if record.get(key) == action or any(h[2] == action and norm(h[1]) == norm(key) for h in found):
            new[key] = action
        elif not found and not typing(key):
            glob[key] = new[key] = action
    return new


def sync(home, summary, window_command):
    """bring the window's keys.json up to date with a configuration, and write the list the palette and settings read"""
    paths = {name: os.path.join(home, name) for name in (KEYS, SHIPPED, RECORD, LIST)}
    actions = {a["name"]: a for a in summary.get("actions") or []}
    listed, wanted = [], {}
    for b in summary.get("bindings") or []:
        name = b.get("action")
        action = actions.get(name)
        run = None if action or b.get("fn") else window_command(name, b.get("args") or {})
        if not (action or b.get("fn") or run or str(name).startswith("client.")):
            continue
        entry = {"id": binding_id(b), "keys": window_key(b["key"]), "action": name, "mode": b.get("mode"), "source": b.get("source"),
                 "title": action["title"] if action else name or "Function at " + str(b.get("source")),
                 "category": action.get("category") if action else None, "repeats": bool(action and action.get("repeats"))}
        entry["command"] = RUN_KEY + entry["id"]
        if run:
            entry["run"] = list(run)
        if str(name).startswith("client.mode."):
            entry["args"] = b.get("args") or {}
        listed.append(entry)
        if not b.get("mode"):
            wanted[entry["keys"]] = entry["command"]
    modes = [{"name": m["name"], "exclusive": bool(m.get("exclusive"))} for m in summary.get("modes") or []]
    if not os.path.isdir(home):
        return listed
    keys, record = read(paths[KEYS]), read(paths[RECORD]) or {}
    if any(i.get("level") == "error" for i in summary.get("issues") or []):
        # a file saved halfway is missing bindings nobody took out
        wanted = {**record, **wanted}
    if keys is not None and (wanted or record):
        new = merge(keys, read(paths[SHIPPED]) or {}, record, wanted)
        write(paths[KEYS], keys)
        write(paths[RECORD], new)
        for entry in listed:
            # a press the person took it off is not a clash
            if not entry["mode"] and entry["keys"] not in new:
                entry["typed" if typing(entry["keys"]) else "taken"] = True
    write(paths[LIST], {"config": summary.get("config"), "actions": [{k: a.get(k) for k in ("name", "title", "description", "category", "keywords", "repeats")}
                                    for a in actions.values()], "bindings": listed, "modes": modes})
    return listed
