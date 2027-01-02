#!/usr/bin/env python3
"""Find a Herdr, Rex or Ghostty setup on this computer and copy it into Dactyl.

  bring-over.py find [--json] [--home HOME]
  bring-over.py apply ITEM... [--run ID] [--dry-run] [--home HOME]
  bring-over.py state [--home HOME]
  bring-over.py remove [--dry-run] [--home HOME]
  bring-over.py restore [--home HOME]

find only reads. It lists sources (herdr, herdr-terminal, rex, ghostty) and their items with counts and names.
An item is ready (apply copies it), done (Dactyl has it), automatic (Dactyl reads it by itself) or no.
apply prints one line of JSON for each item. It never writes to Herdr's or Rex's files, keeps what was already
chosen in Dactyl, and puts a copy of each file it changes in HOME/dactyl/backups.
rex.sessions shows the running sessions of Rex in Dactyl; rex.sessions:copy makes new shells like them instead.
A copy stops before its next session once HOME/dactyl/bring-over.stop holds its --run ID. state says whether one
runs. remove closes the copied sessions that are still as they were left, with nothing typed into them; restore puts
back what copies changed in files, except what was changed again since.
"""
import argparse
import contextlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

SETUP = os.path.dirname(os.path.realpath(__file__))
COMPAT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(SETUP))), "compat")
LOOKS = ("dactyl", "dactyl-glass", "dactyl-frost")
PLAIN = {"dark": "dactyl", "light": "dactyl-light"}
# themes inside the window app, which have no file
BUILT_IN = {"graphite": "dark", "ink": "dark", "moss": "dark", "paper": "light"}
STANDARD = {"graphite", "paper"}
TERMINAL_THEMES = {
    "catppuccin": "dactyl-catppuccin-mocha", "catppuccin-mocha": "dactyl-catppuccin-mocha",
    "gruvbox": "dactyl-gruvbox-dark", "gruvbox-dark": "dactyl-gruvbox-dark", "gruvbox-light": "dactyl-gruvbox-light",
    "rose-pine": "dactyl-rose-pine", "rosepine": "dactyl-rose-pine",
    "rose-pine-dawn": "dactyl-rose-pine-dawn", "rosepine-dawn": "dactyl-rose-pine-dawn", "dawn": "dactyl-rose-pine-dawn",
}
SETTINGS = ("font", "font_size", "ui_font", "font_weight", "font_weight_bold", "font_ligatures", "terminal_line_height",
            "terminal_cell_width", "terminal_scroll_speed", "terminal_rtl", "minimum_contrast", "pane_scrollbars",
            "copy_on_select", "clipboard_write", "zoom", "appearance", "sounds", "worktrees")
COMMANDS = ("space.", "tab.", "pane.", "terminal.", "agent.", "app.", "send:")
NAMES_SHOWN = 20
LARGEST = 32 << 20
# this many terminals started at once is asked about first
LARGE = 20
# seconds between sessions for each terminal: without it the window answers ten times slower while a copy runs
PACE = 0.2
# the window waits 20 seconds for find
REX_WAIT = 6


class Failed(Exception):
    """message is what the person reads, detail what went wrong as the program said it"""

    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.detail = why, detail

    def said(self):
        return {"state": "failed", "why": self.why, "message": str(self), **({"detail": self.detail} if self.detail else {})}


def unforeseen(e):
    name = one_line(os.path.basename(str(e.filename))) if isinstance(e, OSError) and e.filename else ""
    return Failed("failed", f"{name} could not be read or saved" if name else "Could not be copied", f"{type(e).__name__}: {e}"[:300])


def script(name, folder=SETUP):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(folder, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def under(variable, *fallback):
    return os.environ.get(variable) or os.path.join(os.path.expanduser("~"), *fallback)


def contents(path):
    """None when it is not there. opening a pipe would wait for its other end"""
    if not os.path.exists(path):
        return None
    if not os.path.isfile(path) or os.path.getsize(path) > LARGEST:
        raise ValueError("not a file this can read")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        raise ValueError(str(e))


def read(path, kind=dict):
    """None when it is not there. ValueError when it is not what it should be"""
    said = contents(path)
    if said is None:
        return None
    try:
        value = json.loads(said)
    except RecursionError as e:
        raise ValueError(str(e))
    if not isinstance(value, kind):
        raise ValueError("not what was expected")
    return value


def maybe(path):
    try:
        return read(path) or {}
    except ValueError:
        return {}


def items_in(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def one_line(value):
    return "".join(c for c in value if c.isprintable()) if isinstance(value, str) else ""


def text(value):
    return one_line(value)[:80]


def shown(names):
    return [n for n in map(text, names) if n][:NAMES_SHOWN]


def item(ident, kind, count, left, names=(), chosen=True, **more):
    state = "ready" if left else "done"
    return {"id": ident, "kind": kind, "state": state, "chosen": bool(chosen and left), "count": count, "left": left, "names": shown(names), **more}


class Places:
    def __init__(self, home):
        self.home = os.path.abspath(home)
        self.backups, self.copy = [], None
        config, state = under("XDG_CONFIG_HOME", ".config"), under("XDG_STATE_HOME", ".local", "state")
        self.herdr = os.path.join(os.path.expanduser("~"), ".config", "herdr-app")
        self.herdr_core = os.path.join(state, "herdr-core", os.environ.get("HC_SESSION") or "default")
        self.folders = os.path.join(os.path.expanduser("~"), ".config", "herdr-space-folders.json")
        self.terminal = os.path.join(config, "herdr")
        self.endpoints = os.path.join(state, "herdr", "client", "endpoints.json")
        self.rex = os.environ.get("REX_CONFIG") or os.path.join(config, "rex", "init.lua")
        self.rex_state = os.path.join(state, "rex")
        run_dir = os.environ.get("REX_RUNTIME_DIR") or os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "rex")
        self.rex_sockets = [os.path.join(run_dir, "server.sock"), os.path.join(self.rex_state, "run", "server.sock")]
        self.bridge = os.path.join(state, "dactyl", "rex", *(["session-" + re.sub(r"[^A-Za-z0-9_-]", "_", session)] if (session := core_env().get("DC_SESSION")) else []))
        self.ghostty = script("ghostty").config_files()
        self.own_lua = os.path.join(config, "dactyl", "init.lua")
        self.core = os.path.join(state, "dactyl-core", os.environ.get("DC_SESSION") or os.environ.get("HC_SESSION") or "default")
        # the layout of Dactyl on Herdr itself: one home, so there is nothing to copy
        self.shared_home = os.path.realpath(self.home) == os.path.realpath(self.herdr)
        try:
            with open(os.path.join(self.home, "dactyl", "core")) as f:
                self.on_herdr_core = f.read().strip() == "herdr"
        except OSError:
            self.on_herdr_core = False
        self.held = ()

    def own(self, *parts):
        return os.path.join(self.home, *parts)


# ---- sessions

def leaves(node):
    if not isinstance(node, dict):
        return []
    return [node] if node.get("type") == "block" else [leaf for child in node.get("children") or [] for leaf in leaves(child)]


def herdr_spaces(places):
    doc = read(os.path.join(places.herdr_core, "docs.json")) or {}
    try:
        spaces = items_in(((doc.get("herdr-app") or {}).get("value") or {}).get("spaces"))
    except AttributeError:
        raise ValueError("not a layout")
    out = []
    for space in spaces:
        tabs = [t for t in items_in(space.get("tabs")) if t.get("id") and leaves(t.get("root"))]
        if space.get("id") and tabs:
            out.append({**space, "tabs": tabs})
    return out


def split_tree(node, panes, ident, folders):
    if not isinstance(node, dict):
        raise ValueError("not a layout")
    if "Pane" in node:
        name = f"{ident}:{node['Pane']}"
        folders[name] = (panes.get(str(node["Pane"])) or {}).get("cwd")
        return {"type": "block", "id": name, "content": {"terminal": name}}
    split = node.get("Split")
    if not isinstance(split, dict):
        raise ValueError("not a layout")
    return {"type": "row" if split.get("direction") == "Horizontal" else "column",
            "children": [split_tree(split.get(side), panes, ident, folders) for side in ("first", "second")]}


def terminal_spaces(places):
    """(the workspaces of Herdr in the terminal in the window's form, the folder of each pane)"""
    files = [("default", os.path.join(places.terminal, "session.json"))]
    named = os.path.join(places.terminal, "sessions")
    with contextlib.suppress(OSError):
        files += [(n, os.path.join(named, n, "session.json")) for n in sorted(os.listdir(named))]
    spaces, folders = [], {}
    for session, path in files:
        for at, work in enumerate(items_in((read(path) or {}).get("workspaces"))):
            ident = f"herdr-terminal:{session}:{work.get('id') or at}"
            tabs = []
            # an older file has the one tab in the workspace itself
            for n, tab in enumerate(items_in(work.get("tabs")) or ([work] if work.get("layout") else [])):
                panes = tab.get("panes") if isinstance(tab.get("panes"), dict) else {}
                root = split_tree(tab.get("layout"), panes, f"{ident}:{n}", folders)
                tabs.append({"id": f"{ident}:{n}", "name": tab.get("custom_name") if tab is not work else None, "root": root})
            if tabs:
                spaces.append({"id": ident, "name": work.get("custom_name"), "folder": work.get("identity_cwd"), "tabs": tabs})
    return spaces, folders


def untouched(spaces):
    """what a first start leaves behind: one shell in the home folder"""
    if len(spaces) != 1 or len(spaces[0]["tabs"]) != 1:
        return False
    space, tab = spaces[0], spaces[0]["tabs"][0]
    return len(leaves(tab["root"])) == 1 and not space.get("name") and not tab.get("name") and space.get("folder") in (None, "", os.path.expanduser("~"))


def open_spaces(places):
    doc = maybe(os.path.join(places.core, "docs.json")).get("herdr-app") or {}
    return items_in((doc.get("value") or {}).get("spaces"))


def in_use(places):
    """whether the window holds more than what a first start or the welcome page leaves"""
    spaces = [s for s in open_spaces(places) if any((leaf.get("content") or {}).get("terminal")
              for t in items_in(s.get("tabs")) for leaf in leaves(t.get("root")))]
    return bool(spaces) and not untouched(spaces)


def missing_spaces(places, spaces):
    known = maybe(places.own("dactyl", "migrated-from-herdr-core.json")).get("spaces") or {}
    live = {s.get("id") for s in open_spaces(places)}
    return [s for s in spaces if known.get(s["id"]) not in live]


def session_item(places, ident, spaces, groups=0):
    if not spaces or untouched(spaces):
        return None
    tabs = [t for s in spaces for t in s["tabs"]]
    left = missing_spaces(places, spaces)
    terminals = sum(len(leaves(t["root"])) for s in left for t in s["tabs"])
    return item(ident, "sessions", len(spaces), len(left), chosen=terminals <= LARGE, tabs=len(tabs),
                panes=sum(len(leaves(t["root"])) for t in tabs), groups=groups, terminals=terminals, large=terminals > LARGE)


def near(folder):
    """the folder, or the nearest one above it that is still there"""
    while folder and os.path.isabs(folder) and not os.path.isdir(folder):
        up = os.path.dirname(folder)
        if up == folder:
            break
        folder = up
    return folder if folder and folder != "/" and os.path.isdir(folder) else os.path.expanduser("~")


def core_command():
    return os.environ.get("DACTYL_CORE") or shutil.which("dactyl-core") or shutil.which("dcore") or os.path.expanduser("~/.local/bin/dactyl-core")


def bring_sessions(places, spaces, folders):
    window(places)
    used = in_use(places)
    left = missing_spaces(places, spaces)
    if not left:
        return {"state": "already"}
    keep = Backup(places)
    keep.file(places.own("dactyl", "groups.json"))
    if not os.path.exists(places.own("dactyl", "groups.json")):
        run([sys.executable, "-I", os.path.join(SETUP, "import-herdr-folders.py"), places.home], 30)
    named = [{**s, "name": one_line(s.get("name")), "folder": near(s.get("folder")), "tabs": [{**t, "name": one_line(t.get("name"))} for t in s["tabs"]]} for s in spaces]
    with tempfile.TemporaryDirectory(prefix="bring-over-") as scratch:
        layout, terminals = os.path.join(scratch, "layout.json"), os.path.join(scratch, "terminals")
        with open(layout, "w") as f:
            json.dump({"herdr-app": {"value": {"spaces": named}}}, f)
        with open(terminals, "w") as f:
            f.writelines(json.dumps({"address": a, "cwd": near(cwd)}) + "\n" for a, cwd in folders.items() if cwd)
        going = places.copy.begin(used, sum(len(leaves(t["root"])) for s in left for t in s["tabs"]))
        done = run([sys.executable, "-B", os.path.join(SETUP, "migrate-to-dactyl-core.py"), "--home", places.home,
                    "--layout", layout, "--terminals", terminals, "--pace", str(PACE), "--record", going,
                    "--stop-file", places.own("dactyl", "bring-over.stop"), "--run", places.copy.ident,
                    "--core", core_command(), "--docs", os.path.join(places.core, "docs.json"),
                    *(["--keep-order"] if used else [])], 540, app_env(places), places.held)
    said = done.stdout.splitlines()
    made, there = (sum(line.startswith(word) for line in said) for word in ("made ", "skip "))
    if done.returncode and not made:
        raise Failed("failed", "The sessions could not be made", last(done))
    if "stopped" in said:
        return {"state": "stopped", "count": made, **keep.said()}
    # dactyl-core's own file can be older than what the window shows
    short = len(spaces) - made - there
    if not made and not short:
        return {"state": "already"}
    return {"state": "partly" if short else "done", "count": made, "failed": short, **({"detail": last(done)} if short else {}), **keep.said()}


# ---- theme

def pair_of(layouts, name):
    out, one = {}, None
    for path in (os.path.join(layouts, name + ".json"), os.path.join(layouts, ".state", name + ".json")):
        theme = maybe(path).get("theme")
        if isinstance(theme, str):
            out, one = {}, theme
        elif isinstance(theme, dict):
            out.update({h: theme[h] for h in ("dark", "light") if isinstance(theme.get(h), str)})
            one = None if out else one
    return one or out


def colors_of(source):
    """a theme is a file, or the colors themselves"""
    return source if isinstance(source, dict) else read(source)


def is_light(theme):
    r, g, b = (int(theme["background"][i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 127


def one_each(themes):
    """[(where it was picked for, half, ...)] without the second dark or light one: one of each can show"""
    out = {}
    for asked, half, *rest in sorted(themes, key=lambda t: t[0] != t[1]):
        out.setdefault(half, (half, *rest))
    return [out[h] for h in ("dark", "light") if h in out]


def herdr_themes(places):
    """[(half, the name in Herdr, its file or None)] of what the person picked, and whether it shows in light and dark alike"""
    layout = maybe(os.path.join(places.herdr, "shared.json")).get("layout")
    layout = layout if isinstance(layout, str) and re.fullmatch(r"[\w-]+", layout) else "main"
    layouts = os.path.join(places.herdr, "layouts")
    picked = pair_of(layouts, layout) or maybe(os.path.join(places.herdr, "settings.json")).get("theme")
    single = isinstance(picked, str)
    names = {None: picked} if single else {h: picked[h] for h in ("dark", "light") if isinstance(picked.get(h), str)} if isinstance(picked, dict) else {}
    out = []
    for asked, name in names.items():
        # a theme named like a layout belongs to that layout
        if name in STANDARD or not re.fullmatch(r"[\w .-]+", name) or os.path.exists(os.path.join(layouts, name + ".json")):
            continue
        path = os.path.join(places.herdr, "themes", name + ".json")
        if name in BUILT_IN:
            out.append((asked, BUILT_IN[name], name, None))
        elif os.path.isfile(path):
            with contextlib.suppress(ValueError, KeyError, TypeError):
                out.append((asked, "light" if is_light(read(path)) else "dark", name, path))
    return one_each(out), single


def target_name(name, path):
    if name in BUILT_IN or (path and os.path.basename(path).startswith("dactyl")):
        return name
    return "dactyl-my-" + script("import-theme").slug(name)


def palette_of(name):
    return re.sub(r"^dactyl-(glass|frost)(?=-|$)", "dactyl", name)


def current_pair(places):
    layout = maybe(places.own("shared.json")).get("layout")
    pair = pair_of(places.own("layouts"), layout if layout in LOOKS else "dactyl")
    return {h: palette_of(n) for h, n in ({**PLAIN, **pair} if isinstance(pair, dict) else dict.fromkeys(PLAIN, pair)).items()}


def theme_item(places, ident, themes, chosen=True):
    if not themes:
        return None
    now = current_pair(places)
    left = [t for t in themes if now[t[0]] != t[3]]
    colors = [{"name": text(name), "half": half, **({k: color for k in ("background", "foreground") if (color := (path if isinstance(path, dict) else maybe(path)).get(k)) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(color))} if path else {})}
              for half, name, path, _target in themes]
    replaces = any(now[t[0]] != PLAIN[t[0]] for t in left)
    return item(ident, "theme", len(themes), len(left), [t[1] for t in themes], chosen=chosen and not replaces, themes=colors, replaces=replaces)


def terminal_theme(places):
    found = re.search(r"^\[theme\][ \t]*(?:#.*)?$(.*?)(?=^\[|\Z)", contents(os.path.join(places.terminal, "config.toml")) or "", re.M | re.S)
    name = re.search(r"^[ \t]*name[ \t]*=[ \t]*[\"']([^\"'\n]*)[\"']", found[1], re.M) if found else None
    target = TERMINAL_THEMES.get(re.sub(r"[ _]", "-", name[1].lower())) if name else None
    path = os.path.join(os.path.dirname(SETUP), "theme", f"{target}.json")
    return [("light" if is_light(read(path)) else "dark", name[1], path, target)] if target and os.path.isfile(path) else []


def as_ghostty(theme):
    lines = [f"palette = {i}={c[:7]}" for i, c in enumerate(theme["ansi"])]
    keys = {"background": "background", "foreground": "foreground", "cursor": "cursor-color", "selection": "selection-background"}
    return "\n".join(lines + [f"{name} = {theme[k][:7]}" for k, name in keys.items() if theme.get(k)])


def bring_theme(places, themes, single):
    layout = window(places)
    tool, folder = script("import-theme"), places.own("themes")
    saved = script("merge").save
    now = current_pair(places)
    left = [t for t in themes if now[t[0]] != t[3]]
    if not left:
        return {"state": "already"}
    os.makedirs(folder, exist_ok=True)
    keep, done = Backup(places), []
    for _half, name, path, target in left:
        file = os.path.join(folder, target + ".json")
        if target.startswith("dactyl-my-"):
            try:
                solid = tool.convert(as_ghostty(colors_of(path)))
            except (ValueError, KeyError, TypeError) as e:
                raise Failed("unreadable", f"The theme {text(name)} could not be read", str(e))
            if maybe(file) != solid:
                keep.file(file)
                saved(file, solid)
        if layout != "dactyl":
            form = target.replace("dactyl", layout, 1)
            if target in BUILT_IN:
                raise Failed("glass", f"{name} has no form for a glass window. Turn off Glass window first")
            if not os.path.exists(os.path.join(folder, form + ".json")):
                look = layout.removeprefix("dactyl-")
                saved(os.path.join(folder, form + ".json"), tool.glass(read(file), look))
            target = form
        done.append(target)
    picked = os.path.join("layouts", ".state", f"{layout}.json")
    keep.file(places.own("layouts", f"{layout}.json"))
    keep.file(places.own(picked))
    keep.file(places.own("settings.json"))
    shipped = maybe(places.own("layouts", f"{layout}.json")).get("theme")
    if shipped and not os.path.exists(places.own(picked)):
        # the window makes this file when a theme is picked, so putting the backup back has to replace it
        keep.write(picked, {"theme": shipped})
    # a theme file made just now is not in the window's list until it has looked at the folder again
    for target in done:
        for attempt in range(20):
            got = app(places, "do", "app.theme", "--name", target)
            if got.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise Failed("failed", "The window did not take the theme", last(got))
    settings = places.own("settings.json")
    if single and "appearance" not in maybe(settings):
        keep.file(settings)
        saved(settings, {**(read(settings) or {}), "appearance": left[0][0]})
    return {"state": "done", "count": len(done), **keep.said()}


# ---- settings

def herdr_look(places):
    return read(os.path.join(places.herdr, "settings.json")) or {}


def new_settings(places, theirs):
    """(what can be copied, how many the person has already set to something else in Dactyl, all of them)"""
    own = maybe(places.own("settings.json"))
    have = {k: theirs[k] for k in SETTINGS if theirs.get(k) is not None and theirs[k] != {}}
    return {k: v for k, v in have.items() if k not in own}, sum(k in own and own[k] != v for k, v in have.items()), have


def settings_item(places, ident, theirs):
    new, kept, have = new_settings(places, theirs)
    if not have:
        return None
    fonts = {k: have[k] for k in ("font", "ui_font") if isinstance(have.get(k), str)}
    size = have.get("font_size")
    return item(ident, "settings", len(have), len(new), have, kept=kept, font=text(fonts.get("font")) or None,
                ui_font=text(fonts.get("ui_font")) or None, font_size=size if isinstance(size, (int, float)) else None)


def bring_settings(places, theirs):
    new, kept, _have = new_settings(places, theirs)
    if not new:
        return {"state": "already", "skipped": kept}
    path, keep = places.own("settings.json"), Backup(places)
    own = read(path) or {}
    keep.file(path)
    script("merge").save(path, {**own, **new})
    return {"state": "done", "count": len(new), "skipped": kept, **keep.said()}


# ---- keys

def herdr_keys(places):
    """{(section, key): action} to add, and how many are there already, taken by Dactyl, or for a panel it does not have"""
    merge = script("merge")
    theirs = read(os.path.join(places.herdr, "keys.json")) or {}
    own = maybe(places.own("keys.json"))
    standard, ours = merge.herdr_defaults(), merge.load(os.path.join(os.path.dirname(SETUP), "keys.json"))
    # Dactyl has its own settings, palette, help and switcher on the keys Herdr has its own on
    swap = {a: ours["global"][k] for k, a in standard["global"].items()
            if a in ("app.palette", "app.settings", "app.help", "mod.open:picker") and k in ours["global"]}
    add, there, taken, unsupported = {}, 0, 0, 0
    for section in ("global", "terminal"):
        plain = {str(merge.presses(k)): v for k, v in standard.get(section, {}).items()}
        for key, action in (theirs.get(section) if isinstance(theirs.get(section), dict) else {}).items():
            if not key.strip() or plain.get(str(merge.presses(key))) == action:
                continue
            name = action.get("command") if isinstance(action, dict) else action
            if isinstance(name, str) and name in swap:
                action = swap[name]
            elif not isinstance(name, str) or not (name == "terminal" or name.startswith(COMMANDS)):
                unsupported += 1
                continue
            presses = merge.presses(key)
            holders = [(where, k, v) for where, binds in own.items() if isinstance(binds, dict) and (where in ("global", "terminal") or where.startswith("layout:dactyl"))
                       for k, v in binds.items() if (n := min(len(presses), len(merge.presses(k)))) and merge.presses(k)[:n] == presses[:n]]
            if any(where == section and v == action for where, _k, v in holders):
                there += 1
            elif all(where == section and str(presses) in plain and v == plain[str(presses)] for where, _k, v in holders):
                add[section, key] = (action, [k for _where, k, _v in holders])
            else:
                taken += 1
    return add, there, taken, unsupported


def keys_item(places):
    add, there, taken, unsupported = herdr_keys(places)
    if not add and not there:
        return None
    return item("herdr.keys", "keys", len(add) + there, len(add), [key for _section, key in add], skipped=taken + unsupported, taken=taken, unsupported=unsupported)


def bring_keys(places):
    add, _there, taken, unsupported = herdr_keys(places)
    if not add:
        return {"state": "already", "skipped": taken + unsupported}
    path, keep = places.own("keys.json"), Backup(places)
    own = read(path) or {}
    keep.file(path)
    for (section, key), (action, old) in add.items():
        binds = own.setdefault(section, {})
        for k in old:
            binds.pop(k, None)
        binds[key] = action
    script("merge").save(path, own)
    return {"state": "done", "count": len(add), "skipped": taken + unsupported, **keep.said()}


# ---- machines

def ssh_place(target):
    return target.removeprefix("ssh://").rstrip("/")


def known_machines(places):
    names, targets = set(), set()
    with contextlib.suppress(ValueError):
        for m in items_in(read(os.path.join(places.core, "machines.json"), list)):
            names.add(m.get("name"))
            targets.add(ssh_place(str(m.get("target"))))
    hosts = (maybe(os.path.join(places.core, "docs.json")).get("rex-hosts") or {}).get("value") or {}
    for h in hosts.values() if isinstance(hosts, dict) else []:
        endpoint = h.get("endpoint") if isinstance(h, dict) else h
        targets.add(ssh_place(str(endpoint)))
        names.add(h.get("label") if isinstance(h, dict) else None)
    return names, targets


def plain_target(target):
    # one that starts with a dash would be read as an option
    return isinstance(target, str) and re.fullmatch(r"(ssh://)?[A-Za-z0-9_\[][^\s/]*/?", target) and ":" not in target.removeprefix("ssh://").rpartition("@")[0]


def herdr_machines(places):
    """([(name, ssh target)], how many are reached in a way that is not copied)"""
    found = [m for m in items_in(read(os.path.join(places.herdr_core, "machines.json"), list) or []) if not m.get("temporary")]
    good = [(m["name"], m["target"]) for m in found if not m.get("via") and text(m.get("name")) and plain_target(m.get("target")) and "://" not in ssh_place(m["target"])]
    return good, len(found) - len(good)


def terminal_machines(places):
    found = [m for m in items_in((read(places.endpoints) or {}).get("ssh")) if m.get("enabled") is not False]
    good = [(m["label"], m["target"]) for m in found if text(m.get("label")) and plain_target(m.get("target"))]
    return good, len(found) - len(good)


def missing_machines(places, machines):
    _names, targets = known_machines(places)
    return [m for m in machines if ssh_place(m[1]) not in targets]


def machine_item(places, ident, machines, skipped):
    if not machines and not skipped:
        return None
    left = missing_machines(places, machines)
    out = item(ident, "machines", len(machines), len(left), [n for n, _target in machines], chosen=False, skipped=skipped)
    return out if machines else {**out, "state": "no", "why": "custom-command"}


def bring_machines(places, machines, command):
    from concurrent.futures import ThreadPoolExecutor
    left = missing_machines(places, machines)
    if not left:
        return {"state": "already"}

    def add(machine):
        name, target = machine
        try:
            done = run(command(name, target), 90, core_env())
        except Failed as e:
            return {"name": text(name), **e.said()}
        if done.returncode == 0:
            return {"name": text(name), "state": "done"}
        try:
            error = json.loads(done.stderr.strip().splitlines()[-1])["error"]
        except (ValueError, KeyError, IndexError, TypeError):
            return {"name": text(name), **Failed("failed", "It could not be added", last(done)).said()}
        why = "needs-dactyl-core" if error.get("kind") in ("hc_missing", "incompatible") else "failed"
        message = "Needs dactyl-core" if why != "failed" else text(str(error.get("message")).replace(target, name))
        return {"name": text(name), "state": "failed", "why": why, "message": message}

    with ThreadPoolExecutor(4) as pool:
        out = list(pool.map(add, left))
    made = sum(m["state"] == "done" for m in out)
    return {"state": "done" if made == len(out) else "partly" if made else "failed", "count": made, "failed": len(out) - made, "machines": out}


def add_machine(name, target):
    core = os.environ.get("DACTYL_CORE") or shutil.which("dactyl-core") or shutil.which("dcore")
    if not core:
        raise Failed("no-core", "dactyl-core was not found")
    # without a terminal it asks nothing and copies nothing to the other computer
    return [core, "--json", "machine", "add", target, "--name", slugged(name)]


def slugged(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-.")[:32] or "machine"


# ---- rex

def rex_report(places):
    """what init.lua declares, None without one, {} when it could not be loaded in time"""
    if not os.path.isfile(places.rex):
        return None
    try:
        done = subprocess.run([sys.executable, "-B", os.path.join(COMPAT, "rex-lua", "plugins.py"), "report", places.rex],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        found = json.loads(done.stdout)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def has_lua():
    return bool(os.environ.get("DACTYL_LUA_BIN") or any(map(shutil.which, ("luajit", "lua5.1", "lua51", "lua"))))


def config_item(places, found):
    if found is None:
        return None
    mine = {k: [x for x in items_in(found.get(k)) if not x.get("managed")] for k in ("bindings", "actions", "plugins", "block_types")}
    if found and not any(mine.values()) and not items_in(found.get("issues")):
        return None
    why = "own-init" if os.path.isfile(places.own_lua) else "no-lua" if not has_lua() else None if found else "not-loaded"
    actions = shown(a.get("title") or a.get("name") for a in mine["actions"])
    return {"id": "rex.config", "kind": "config", "state": "no" if why else "automatic", "chosen": False, "why": why, "names": actions,
            "keys": len(mine["bindings"]), "actions": len(mine["actions"]), "problems": sum(i.get("level") == "error" for i in items_in(found.get("issues")))}


def rex_plugins(places, found):
    """[(name, source, commit, whether init.lua loads it, whether Dactyl's manager has it)]"""
    base = under("XDG_DATA_HOME", ".local", "share")
    if not any(os.path.isdir(os.path.join(base, "rex", n)) for n in ("plugins", "lazy", "clutch")):
        return []
    sys.path.insert(0, os.path.join(COMPAT, "rex-cli"))
    import pluginmanager
    have = {(e.get("source") or "").lower() for e in pluginmanager.store_safe(pluginmanager.store.locked).values()}
    # Rex's file is only loaded here when Dactyl has none of its own
    read_here = {} if os.path.isfile(places.own_lua) else found or {}
    return [(p["name"], p["source"], p["commit"], p["loaded"], (p["source"] or "-").lower() in have)
            for p in pluginmanager.from_rex({"files": read_here.get("files") or [], "plugins": []}) if p["manager"]]


def plugin_item(places, found):
    plugins = rex_plugins(places, found)
    left = [p for p in plugins if p[1] and not p[3] and not p[4]]
    if not plugins:
        return None
    out = item("rex.plugins", "plugins", len(plugins), len(left), [p[0] for p in left or plugins], chosen=False,
               automatic=sum(p[3] for p in plugins), skipped=sum(not p[1] and not p[3] for p in plugins))
    if left or any(p[4] for p in plugins):
        return out
    return {**out, "state": "automatic"} if out["automatic"] else {**out, "state": "no", "why": "no-link"}


def bring_plugins(places):
    left = [p for p in rex_plugins(places, rex_report(places)) if p[1] and not p[3] and not p[4]]
    if not left:
        return {"state": "already"}
    out = []
    for name, source, commit, _loaded, _have in left:
        try:
            done = run([*dactyl(), "plugin", "add", source, *(["--commit", commit] if commit else []), "--yes", "--json"], 180, core_env())
            said = json.loads(done.stdout) if done.stdout.strip().startswith("{") else {}
            good = said.get("enabled") is True and not said.get("error")
            out.append({"name": text(name), "state": "done" if good else "off" if said else "failed", **({} if good else {"message": text(said.get("error")) or "It could not be added", "detail": last(done)})})
        except (Failed, ValueError) as e:
            out.append({"name": text(name), **(e if isinstance(e, Failed) else Failed("failed", "It could not be added", str(e))).said()})
    made = sum(p["state"] == "done" for p in out)
    return {"state": "done" if made == len(out) else "partly" if made else "failed", "count": made, "failed": len(out) - made, "plugins": out}


def rex_bridge(seconds):
    from importlib.machinery import SourceFileLoader
    loader = SourceFileLoader("dactyl_rex", os.path.join(COMPAT, "rex-bridge", "dactyl-rex"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_rex", loader))
    loader.exec_module(module)
    module.FIRST_WAIT = module.QUIET_WAIT = module.ANSWER_WAIT = 2
    end, ready = time.monotonic() + seconds, module.Pipe.ready
    module.Pipe.ready = lambda pipe, wait: ready(pipe, min(wait, end - time.monotonic()))
    return module


class RexServer:
    """Rex's own server on this computer, asked through its socket. nothing here can start one"""

    def __init__(self, socket, seconds):
        self.socket, self.rx = socket, rex_bridge(seconds)
        self.ctl = self.rx.Control("unix://" + socket, "rex")
        # Dactyl's own answer to Rex's clients can sit on the same socket. it names no build
        self.real = "commit" in self.ctl.call("server.version")
        self.views = self.rx.survey(self.ctl) if self.real else []
        self.here = self.ctl.call("server.status").get("host_id")
        self.ctl.terminal_flavors()

    def tree(self, node, keep):
        if not isinstance(node, dict):
            return None
        if not node.get("split"):
            ident = node.get("block_id")
            return {"type": "block", "id": ident, "content": {"terminal": ident}} if ident in keep else None
        split = node["split"]
        kids = [k for k in (self.tree(split.get(side), keep) for side in ("before", "after")) if k]
        return kids[0] if len(kids) == 1 else {"type": "column" if split.get("direction") == "vertical" else "row", "children": kids} if kids else None

    def spaces(self):
        """(the sessions in the window's form, each terminal's (session, block record))"""
        out, blocks = [], {}
        for view in self.views:
            tabs = []
            for w in view.get("windows") or []:
                trees = []
                for layer in w.get("layers") or []:
                    keep = {b["block_id"]: (view["session_id"], b) for b in layer.get("blocks") or [] if self.ctl.kind(b)}
                    blocks.update(keep)
                    trees.append(self.tree(layer.get("layout"), keep))
                trees = [t for t in trees if t]
                if trees:
                    label = w.get("label") or ""
                    tabs.append({"id": w["window_id"], "name": None if re.fullmatch(r"Window [0-9a-f]{8}", label) else text(label) or None,
                                 "root": trees[0] if len(trees) == 1 else {"type": "row", "children": trees}})
            if tabs:
                out.append({"id": "rex:" + view["session_id"], "name": text(view.get("label")) or None, "tabs": tabs})
        return out, blocks

    def folders(self, blocks):
        out = {}
        for ident, (session, b) in blocks.items():
            # a folder of another computer says nothing here
            if b.get("host_id") not in (None, self.here):
                continue
            with contextlib.suppress(self.rx.Fail):
                got = self.ctl.block("process", session, ident, plugin=self.ctl.kind(b) == "plugin")
                out[ident] = (got.get("foreground") or {}).get("cwd") or (got.get("child") or {}).get("cwd")
        return out

    def colors(self, blocks):
        """the colors a Rex app gave its terminals, or None"""
        for ident, (session, b) in list(blocks.items())[:4]:
            with contextlib.suppress(self.rx.Fail, KeyError, ValueError, OSError):
                plugin = self.ctl.kind(b) == "plugin"
                cell = {"tag": "active", "x": 0, "y": 0}
                said = self.ctl.block("format", session, ident, {"format": "vt", "extra_palette": True, "area": {"from": cell, "to": cell}}, plugin)["content"]
                ansi = {int(n): bytes.fromhex(r + g + b) for n, r, g, b in re.findall(r"\x1b\]4;(\d+);rgb:(\w\w)/(\w\w)/(\w\w)", said)}
                palette = b"".join(ansi[n] for n in range(16))
                self.rx.join(self.ctl, session)
                stream, _ = self.rx.open_stream(self.ctl, "unix://" + self.socket, "rex", session, ident)
                try:
                    held = getattr(stream, "held", [])
                    _op, raw = held.pop(0) if held else stream.next(time.monotonic() + 1)
                finally:
                    stream.close()
                if (found := snapshot_colors(raw, palette)):
                    return found
        return None

    def close(self):
        self.ctl.ws.close()


def snapshot_colors(raw, palette):
    """background, foreground and cursor stand before the palette in the stream's first message, with one bit for each
    column of the terminal between them. its layout has no documentation, so the palette that Rex's api gives has to
    be where it was in 1.0.1 and 1.1.0"""
    at = 123 + (int.from_bytes(raw[20:22], "little") + 7) // 8
    if raw[:12] != b"GHOSTSNP\x01\x00\x01\x00" or raw[at:at + 48] != palette:
        return None
    records = [raw[n:n + 8] for n in (83, 91, 99)]
    if any(r[0] > 1 or r[4:7] != b"\0\0\0" for r in records) or not (records[0][0] and records[1][0]):
        return None
    color = ["#" + r[1:4].hex() for r in records]
    # what Rex uses when no app gave it colors
    if color[:2] == ["#282c34", "#ffffff"]:
        return None
    return {"background": color[0], "foreground": color[1], **({"cursor": color[2]} if records[2][0] else {}),
            "ansi": ["#" + palette[n:n + 3].hex() for n in range(0, 48, 3)]}


def rex_server(places, seconds=60):
    for path in places.rex_sockets:
        if not os.path.exists(path):
            continue
        try:
            server = RexServer(path, seconds)
        except Exception:
            continue
        if server.real:
            return server
        server.close()
    return None


def rex_connection(places, server):
    """the state of the bridge to this server: connected, failed, ... or None"""
    target = "unix://" + server.socket
    entry = next((s for s in items_in(maybe(os.path.join(places.bridge, "servers.json")).get("servers")) if s.get("target") == target and s.get("want")), None)
    return (entry, maybe(os.path.join(places.bridge, f"{entry['id']}.status.json"))) if entry else (None, {})


def rex_session_item(places, server):
    if not server:
        saved = os.path.join(places.rex_state, "servers")
        with contextlib.suppress(OSError):
            if any(os.path.isfile(os.path.join(saved, n, "snapshot", "snapshot.db")) for n in os.listdir(saved)):
                return {"id": "rex.sessions", "kind": "sessions", "state": "no", "why": "not-running", "chosen": False, "count": None, "left": 0, "names": []}
        return None
    spaces, _blocks = server.spaces()
    out = session_item(places, "rex.sessions", spaces)
    if not out:
        return None
    live = rex_connection(places, server)[1].get("state") == "connected"
    return {**out, "names": shown(s["name"] for s in spaces), "ways": ["live", "copy"], "way": "live", "live": live,
            **({"state": "done", "left": 0, "chosen": False} if live else {})}


def rex_theme(server):
    colors = server and server.colors(server.spaces()[1])
    return [("light" if is_light(colors) else "dark", "Rex", colors, "dactyl-my-rex")] if colors else []


def running_rex(places):
    server = rex_server(places)
    if not server:
        raise Failed("not-running", "Rex is not running")
    return server


def copy_rex_sessions(places):
    server = running_rex(places)
    spaces, blocks = server.spaces()
    folders = server.folders(blocks)
    server.close()
    return bring_sessions(places, [{**s, "folder": folders.get(leaves(s["tabs"][0]["root"])[0]["id"])} for s in spaces], folders)


def show_rex_sessions(places):
    window(places)
    server = running_rex(places)
    count = len(server.spaces()[0])
    server.close()
    bridge = places.own("dactyl", "rex", "dactyl-rex")
    if not os.path.isfile(bridge):
        raise Failed("failed", "The connection to Rex servers is not installed")
    done = run([sys.executable, "-B", bridge, "connect", "--", "unix://" + server.socket], 30, app_env(places))
    if done.returncode:
        raise Failed("failed", "The connection to Rex could not be made", last(done))
    for _ in range(120):
        status = rex_connection(places, server)[1]
        if status.get("state") == "connected":
            return {"state": "done", "count": count}
        if status.get("state") == "failed":
            raise Failed("failed", text(status.get("reason")) or "The connection failed")
        time.sleep(0.25)
    raise Failed("timeout", "Rex did not answer within 30 seconds")


def rex_hosts(found):
    hosts = items_in((found or {}).get("hosts"))
    good = [(h["label"], ways[0]) for h in hosts if text(h.get("label"))
            and (ways := [e for e in h.get("endpoints") or [] if isinstance(e, str) and e.startswith("ssh://") and plain_target(e)])]
    return good, len(hosts) - len(good)


# ---- ghostty

def ghostty_config(places):
    unreadable = []
    config = script("ghostty").settings(places.ghostty, unreadable)
    if unreadable and not config:
        raise ValueError("no config that can be read")
    return config


def ghostty_themes(places):
    ghostty, tool, out = script("ghostty"), script("import-theme"), []
    config = ghostty_config(places)
    halves = ghostty.picked(config)
    for asked, name in halves.items():
        path = ghostty.theme_file(name)
        if not path:
            continue
        with contextlib.suppress(ValueError, OSError):
            keys, ansi = tool.parse("\n".join([tool.read(tool.Path(path)), *ghostty.color_lines(config)]))
            colors = {"background": keys["background"], "foreground": keys["foreground"], "ansi": ansi,
                      **{k: keys[v] for k, v in (("cursor", "cursor-color"), ("selection", "selection-background")) if v in keys}}
            label = os.path.basename(name)
            out.append((asked, "light" if is_light(colors) else "dark", label, colors, "dactyl-my-" + tool.slug(label)))
    return one_each(out), len(halves) == 1 and None in halves


def ghostty_look(places):
    config = ghostty_config(places)
    out = {}
    if config.get("font-family"):
        out["font"] = config["font-family"][0]
    with contextlib.suppress(ValueError, KeyError):
        size = float(config["font-size"][-1])
        # Ghostty counts points and Dactyl pixels: the same on macos, 3 to 4 elsewhere
        size = size if sys.platform == "darwin" else size * 4 / 3
        if 1 <= size <= 200:
            out["font_size"] = round(size)
    return out


# ---- running things

def run(argv, seconds, env=None, hold=()):
    try:
        return subprocess.run(argv, pass_fds=hold, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=seconds, env=env)
    except subprocess.TimeoutExpired:
        raise Failed("timeout", f"No answer within {seconds} seconds")
    except OSError as e:
        raise Failed("failed", f"{os.path.basename(argv[0])} could not be started: {e.strerror}")


def last(done):
    lines = (done.stderr.strip() or done.stdout.strip()).splitlines()
    return re.sub(r"^(\w*Error|error|dactyl|rex): ", "", lines[-1])[:300] if lines else f"It ended with code {done.returncode}"


def dactyl():
    return [sys.executable, "-B", os.path.join(COMPAT, "rex-cli", "dactyl")]


def core_env():
    env = dict(os.environ)
    if env.get("HC_SESSION"):
        env.setdefault("DC_SESSION", env["HC_SESSION"])
    return env


def app_env(places):
    env = {**core_env(), "HERDR_APP_HOME": places.home}
    if not shutil.which("herdr-app"):
        env["PATH"] = os.path.expanduser("~/.local/share/dactyl/app") + os.pathsep + env.get("PATH", "")
    return env


def app(places, *args):
    env = app_env(places)
    return run([shutil.which("herdr-app", path=env["PATH"]) or "herdr-app", *args], 30, env)


def window(places):
    """the layout of the open Dactyl window"""
    if places.on_herdr_core or places.shared_home:
        raise Failed("herdr-core", "This window runs on herdr-core")
    try:
        done = app(places, "status")
        layout = json.loads(done.stdout).get("layout") if done.returncode == 0 else None
    except (Failed, ValueError, AttributeError):
        layout = None
    if layout is None:
        raise Failed("no-window", "Open the Dactyl window first")
    if layout not in LOOKS:
        raise Failed("other-layout", "Switch the window to a Dactyl layout first")
    return layout


class Backup:
    def __init__(self, places):
        self.places, self.folder, self.changes = places, None, {}
        places.backups.append(self)

    def place(self, name):
        if not self.folder:
            root = self.places.own("dactyl", "backups")
            os.makedirs(root, mode=0o700, exist_ok=True)
            self.folder = tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=root)
        target = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        return target

    def file(self, path):
        name = os.path.relpath(path, self.places.home)
        self.changes.setdefault(name, maybe(path) if os.path.isfile(path) else None)
        if os.path.isfile(path):
            shutil.copy2(path, self.place(name))

    def write(self, name, value):
        self.changes[name] = value
        script("merge").save(self.place(name), value)

    def said(self):
        return {"backup": self.folder} if self.folder else {}


# ---- a copy, and taking it back

class Copy:
    """HOME/dactyl/bring-over.run.json: what copies made and changed, until remove or restore has handled it"""

    def __init__(self, places, ident=""):
        self.places, self.ident = places, ident or str(int(time.time() * 1000))
        self.path = places.own("dactyl", "bring-over.run.json")

    def read(self):
        try:
            record = read(self.path) or {}
        except ValueError:
            # kept to one side rather than written over
            os.replace(self.path, self.path + ".unreadable")
            record = {}
        record = {"sessions": [], "files": {}, **record}
        if record.get("run") != self.ident:
            record.update(run=self.ident, total=0, shells=0, fresh=False, brief=False, stopped=False)
        return record

    def save(self, record):
        script("merge").save(self.path, record)

    def begin(self, used, shells):
        record = self.read()
        if not record["total"]:
            record["fresh"] = not used
        record["shells"] += shells
        # a small copy into a new window leaves nothing to decide
        record["brief"] = record["fresh"] and record["shells"] <= LARGE
        self.save(record)
        return self.path

    def stopped(self):
        try:
            return (contents(self.places.own("dactyl", "bring-over.stop")) or "").strip() == self.ident
        except ValueError:
            return False

    def keep(self):
        """adds one step for each backed up file that says something else now"""
        record, changed = self.read(), False
        for backup in self.places.backups:
            for name, before in backup.changes.items():
                after = maybe(self.places.own(name)) if os.path.isfile(self.places.own(name)) else None
                if theme_file(name):
                    before, after = ({"theme": v["theme"]} if v and "theme" in v else None for v in (before, after))
                # groups go with the sessions, which remove takes back
                if name != os.path.join("dactyl", "groups.json") and not name.startswith("themes" + os.sep) and after != before:
                    record["files"].setdefault(name, []).append({"before": before, "after": after})
                    changed = True
        self.places.backups.clear()
        if changed or os.path.isfile(self.path) and maybe(self.path).get("run") == self.ident:
            self.save({**record, "stopped": self.stopped()})


def theme_file(name):
    return name.startswith(os.path.join("layouts", ".state", ""))


def back(now, before, after, name, kept):
    """`now` without what changed between before and after. what was changed again since then stays, and is named"""
    if now == after:
        return before
    if before == after:
        return now
    if all(v is None or isinstance(v, dict) for v in (now, before, after)):
        now, before, after = (v or {} for v in (now, before, after))
        out = {k: back(now.get(k), before.get(k), after.get(k), k, kept) for k in dict.fromkeys([*before, *now, *after])}
        return {k: v for k, v in out.items() if v is not None}
    if now != before:
        kept.add(name)
    return now


def restore(places):
    copy = Copy(places)
    record = maybe(copy.path)
    files, restored, kept, unread, backup = record.get("files") or {}, 0, set(), set(), Backup(places)
    for name, steps in list(files.items()):
        path, left = places.own(name), set()
        theme = theme_file(name)
        what = "theme" if theme else "shortcuts" if name.endswith("keys.json") else "settings"
        try:
            now = read(path)
        except (ValueError, OSError):
            # a file that can not be read would be replaced by the little that is known of it
            unread.add(what)
            continue
        was = (now or {}).get("theme") if theme else now
        value = was
        for step in reversed(steps):
            before, after = ((v or {}).get("theme") if theme else v for v in (step["before"], step["after"]))
            value = back(value, before, after, os.path.basename(name), left)
        if value != was:
            backup.file(path)
        if theme and value != was:
            # the window keeps the theme it has until it is told
            old, new = (v if isinstance(v, dict) else {"dark": v, "light": v} for v in (was, value))
            with contextlib.suppress(Failed):
                for half in ("dark", "light"):
                    if isinstance(new.get(half), str) and new.get(half) != old.get(half):
                        app(places, "do", "app.theme", "--name", new[half])
            value = {**(maybe(path) or {}), "theme": value}
        elif theme:
            value = now
        if value != now:
            if not value and steps[0]["before"] is None:
                os.remove(path)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                script("merge").save(path, value)
            restored += 1
        if left:
            kept |= {k.replace("_", " ") for k in left} if what == "settings" else {what}
        # what was kept is theirs now, and another restore must not take it
        del files[name]
        copy.save({**record, "files": files})
    return {"restored": restored, "kept": sorted(kept), "unread": sorted(unread), **backup.said()}


def parents():
    """the processes that have a child"""
    return {int(line) for line in run(["ps", "-A", "-o", "ppid="], 10).stdout.split()}


def core_json(*args):
    done = run([core_command(), *args], 10, core_env())
    try:
        return json.loads(done.stdout) if done.returncode == 0 else None
    except ValueError:
        return None


def tied(made):
    """the sessions, tabs and terminals that something outside the layout hangs on: a floating pane, a layer, a sub-agent"""
    listed = core_json("ls", "--json")
    if listed is None:
        raise Failed("failed", "The terminals could not be listed")
    ours = {t for m in made for t in m["terminals"]}
    out = set()
    for address in (t.get("address") for t in items_in(listed.get("terminals"))):
        if address in ours:
            continue
        rec = core_json("get", address, "--json") or {}
        labels = rec.get("labels") or {}
        out |= {labels.get("herdr.space"), rec.get("parent")}
        with contextlib.suppress(ValueError, KeyError, TypeError):
            out.add(json.loads(labels["rex.layer"])["window"])
    return out - {None}


def unmoved(was, now):
    """the ids that are in every longest run that kept its order, so one of two that swapped is not taken for still"""
    now = [i for i in now if i in set(was)]
    at = [was.index(i) for i in now]
    up, down = [1] * len(at), [1] * len(at)
    for i in range(len(at)):
        up[i] = 1 + max((up[j] for j in range(i) if at[j] < at[i]), default=0)
    for i in reversed(range(len(at))):
        down[i] = 1 + max((down[j] for j in range(i + 1, len(at)) if at[j] > at[i]), default=0)
    longest = max(up, default=0)
    on = [up[i] + down[i] - 1 == longest for i in range(len(at))]
    return {now[i] for i in range(len(at)) if on[i] and sum(on[j] and up[j] == up[i] for j in range(len(at))) == 1}


def pairs_of(tabs):
    return sorted((leaf.get("id"), (leaf.get("content") or {}).get("terminal")) for t in tabs for leaf in leaves(t.get("root"))
                  if (leaf.get("content") or {}).get("terminal"))


def standing(session, doc, shown, groups, order, hung, busy, migrate):
    """why a copied session stays, or None for one that is as it was left"""
    ident = session["space"]
    made = session.get("doc")
    if (not made or doc != made or shown != pairs_of(made["tabs"]) or groups.get(ident) != session.get("group")
            or ident not in unmoved(session.get("order") or [], order)
            or hung & {ident, *(t["id"] for t in made["tabs"]), *session["terminals"]}):
        return "changed"
    for terminal, was in session["terminals"].items():
        if not was:
            return "unknown"
        rec = core_json("get", terminal, "--json") or {}
        front = rec.get("foreground") or {}
        if (rec.get("state") != "live" or rec.get("pid") != was["pid"] or front.get("pid") != was["pid"]
                or front.get("name") not in migrate.SHELLS or was["pid"] in busy
                or migrate.typed(was["pid"]) != was["read"] or migrate.born(was["pid"]) != was.get("born")):
            return "used"
    return None


def panes_shown(places):
    listed = app(places, "ls")
    try:
        return {s["id"]: sorted((t["pane"], t["terminal"]) for tab in s["tabs"] for t in tab["terminals"]) for s in json.loads(listed.stdout)["spaces"]}
    except (ValueError, KeyError, TypeError):
        raise Failed("failed", "The window did not list its sessions", last(listed))


def remove(places, dry=False):
    window(places)
    copy = Copy(places)
    record = maybe(copy.path)
    made = [m for m in items_in(record.get("sessions")) if isinstance(m.get("terminals"), dict)]
    migrate = script("migrate-to-dactyl-core")
    hung, shown = tied(made), panes_shown(places)
    first = [s.get("id") for s in open_spaces(places)]
    out = {"removed": 0, "used": 0, "changed": 0, "unknown": 0}
    closed, gone = set(), set()
    try:
        for at, m in enumerate(made):
            ident = m["space"]
            if ident not in shown:
                gone.add(ident)
                continue
            try:
                if closed:
                    # closing many takes seconds, in which the person goes on working
                    hung, shown = tied(made), panes_shown(places)
                docs = {s.get("id"): s for s in open_spaces(places)}
                # the ones closed here keep their place, so the rest do not look moved
                order = first if list(docs) == [i for i in first if i not in closed] else list(docs)
                groups = maybe(places.own("dactyl", "groups.json")).get("of") or {}
                why = standing(m, docs.get(ident), shown.get(ident), groups, order, hung, parents(), migrate)
                if not why and not dry:
                    if app(places, "do", "space.close", json.dumps({"id": ident, "confirmed": True})).returncode:
                        why = "changed"
                    else:
                        closed.add(ident)
            except Failed:
                if not closed:
                    raise
                out["unknown"] += sum(x["space"] in shown for x in made[at:])
                break
            out[why or "removed"] += 1
    finally:
        if not dry:
            forget(places, closed, [m for m in made if m["space"] in closed])
            if record:
                copy.save({**record, "sessions": [m for m in made if m["space"] not in closed | gone]})
    return out


def forget(places, removed, sessions):
    """takes closed sessions out of the map of what was copied, and out of their groups"""
    save = script("merge").save
    path = places.own("dactyl", "migrated-from-herdr-core.json")
    mapping = maybe(path)
    if removed and mapping:
        panes = {pane for m in sessions for pane, _terminal in pairs_of(m["doc"]["tabs"])}
        mapping["spaces"] = {k: v for k, v in (mapping.get("spaces") or {}).items() if v not in removed}
        mapping["panes"] = {k: v for k, v in (mapping.get("panes") or {}).items() if v not in panes}
        mapping["grouped"] = [v for v in mapping.get("grouped") or [] if v not in removed]
        save(path, mapping)
    path = places.own("dactyl", "groups.json")
    groups = maybe(path)
    if removed & set(groups.get("of") or {}):
        save(path, {**groups, "of": {k: v for k, v in groups["of"].items() if k not in removed}, "at": int(time.time() * 1000)})


def state(places):
    import fcntl
    running = False
    try:
        with open(places.own("dactyl", "bring-over.lock")) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                running = True
    except OSError:
        pass
    record = maybe(places.own("dactyl", "bring-over.run.json"))
    sessions = items_in(record.get("sessions"))
    return {"running": running, "run": record.get("run"), "made": sum(m.get("run") == record.get("run") for m in sessions),
            "total": record.get("total", 0), "copied": len(sessions), "changed": bool(record.get("files")),
            "stopped": bool(record.get("stopped")), "brief": bool(record.get("brief"))}


# ---- what there is, and copying it

def herdr_theme_list(places):
    themes, single = herdr_themes(places)
    return [(half, name, path, target_name(name, path)) for half, name, path in themes], single


def pane_folders(places):
    """the last folder of each terminal, from the file herdr-core keeps: asking hc could start it"""
    records = maybe(os.path.join(places.herdr_core, "terminals.json")).get("terminals")
    out = {}
    for r in records.values() if isinstance(records, dict) else []:
        if isinstance(r, dict) and r.get("address"):
            front = r.get("foreground") if isinstance(r.get("foreground"), dict) else {}
            out[r["address"]] = front.get("cwd") or r.get("last_cwd") or r.get("cwd")
    return out


def find(places):
    unreadable = []

    def look(ident, work):
        try:
            return work()
        except Exception:
            unreadable.append(ident)
            return None

    def groups():
        return len(items_in(maybe(places.folders).get("list")))

    herdr = [] if places.shared_home else [
        None if places.on_herdr_core else look("herdr.sessions", lambda: session_item(places, "herdr.sessions", herdr_spaces(places), groups())),
        look("herdr.theme", lambda: theme_item(places, "herdr.theme", herdr_theme_list(places)[0])),
        look("herdr.settings", lambda: settings_item(places, "herdr.settings", herdr_look(places))),
        look("herdr.keys", lambda: keys_item(places)),
        None if places.on_herdr_core else look("herdr.machines", lambda: machine_item(places, "herdr.machines", *herdr_machines(places))),
    ]
    # one theme can show, so the first source that has one is the one ticked
    def first(*before):
        return not any(i and i["kind"] == "theme" and i["state"] == "ready" for i in before)

    terminal = [
        look("herdr-terminal.sessions", lambda: session_item(places, "herdr-terminal.sessions", terminal_spaces(places)[0])),
        look("herdr-terminal.theme", lambda: theme_item(places, "herdr-terminal.theme", terminal_theme(places), chosen=first(*herdr))),
        look("herdr-terminal.machines", lambda: machine_item(places, "herdr-terminal.machines", *terminal_machines(places))),
    ]
    found = rex_report(places)
    server = look("rex.sessions", lambda: rex_server(places, REX_WAIT))
    rex = [
        look("rex.sessions", lambda: rex_session_item(places, server)),
        look("rex.theme", lambda: theme_item(places, "rex.theme", rex_theme(server), chosen=first(*herdr, *terminal))),
        look("rex.config", lambda: config_item(places, found)),
        look("rex.plugins", lambda: plugin_item(places, found)),
        look("rex.machines", lambda: machine_item(places, "rex.machines", *rex_hosts(found))),
    ]
    if server:
        server.close()
    ghostty = [
        look("ghostty.theme", lambda: theme_item(places, "ghostty.theme", ghostty_themes(places)[0], chosen=first(*herdr, *terminal, *rex))),
        look("ghostty.settings", lambda: settings_item(places, "ghostty.settings", ghostty_look(places))),
    ]
    sources = [{"id": ident, "name": name, "items": [i for i in items if i]}
               for ident, name, items in (("herdr", "Herdr", herdr), ("herdr-terminal", "Herdr in the terminal", terminal), ("rex", "Rex", rex), ("ghostty", "Ghostty", ghostty))]
    sources = [s for s in sources if s["items"]]
    used = in_use(places)
    for i in (i for s in sources for i in s["items"]):
        # in a window that is being used, nothing that adds sessions or changes how it looks is ticked beforehand
        if used and i["kind"] in ("sessions", "theme", "settings"):
            i["chosen"] = False
    return {"version": 1, "in_use": used, "large": LARGE, "found": bool(sources), "ready": sum(i["state"] == "ready" for s in sources for i in s["items"]),
            "sources": sources, "unreadable": unreadable}


APPLY = {
    "herdr.sessions": lambda p: bring_sessions(p, herdr_spaces(p), pane_folders(p)),
    "herdr.theme": lambda p: bring_theme(p, *herdr_theme_list(p)),
    "herdr.settings": lambda p: bring_settings(p, herdr_look(p)),
    "herdr.keys": bring_keys,
    "herdr.machines": lambda p: bring_machines(p, herdr_machines(p)[0], add_machine),
    "herdr-terminal.sessions": lambda p: bring_sessions(p, *terminal_spaces(p)),
    "herdr-terminal.theme": lambda p: bring_theme(p, terminal_theme(p), True),
    "herdr-terminal.machines": lambda p: bring_machines(p, terminal_machines(p)[0], add_machine),
    "rex.sessions": show_rex_sessions,
    "rex.sessions:live": show_rex_sessions,
    "rex.sessions:copy": copy_rex_sessions,
    "rex.theme": lambda p: bring_theme(p, rex_theme(running_rex(p)), True),
    "rex.plugins": bring_plugins,
    "ghostty.theme": lambda p: bring_theme(p, *ghostty_themes(p)),
    "ghostty.settings": lambda p: bring_settings(p, ghostty_look(p)),
    # this also takes a computer that has only a Rex server or only ssh
    "rex.machines": lambda p: bring_machines(p, rex_hosts(rex_report(p))[0], lambda name, target: [*dactyl(), "hosts", "add", slugged(name), target]),
}


def apply(places, wanted, dry):
    there = {i["id"]: i for s in find(places)["sources"] for i in s["items"]}
    failed = False
    # in one order whatever was asked, so the theme picked first is the one left showing
    for ident in dict.fromkeys(wanted):
        now = there.get(ident.partition(":")[0])
        if places.copy.stopped():
            out = {"state": "stopped", "count": 0}
        elif ident not in APPLY:
            out = {"state": "failed", "why": "unknown", "message": "There is no item of that name"}
        elif now and now.get("why") == "not-running":
            out = {"state": "failed", "why": "not-running", "message": "Rex is not running"}
        elif not now or now["state"] in ("no", "automatic"):
            out = {"state": "failed", "why": "not-found", "message": "There is nothing to copy"}
        elif now["state"] == "done":
            out = {"state": "already"}
        elif dry:
            out = {"state": "would", "count": now["left"]}
        else:
            try:
                out = APPLY[ident](places)
            except Failed as e:
                out = e.said()
            except Exception as e:
                out = unforeseen(e).said()
            finally:
                places.copy.keep()
        failed |= out["state"] in ("failed", "partly")
        print(json.dumps({"item": ident, **out}), flush=True)
    return 1 if failed else 0


@contextlib.contextmanager
def alone(places):
    import fcntl
    os.makedirs(places.own("dactyl"), exist_ok=True)
    with open(places.own("dactyl", "bring-over.lock"), "w") as f:
        # state holds it for an instant while it looks
        for tries in range(20, -1, -1):
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if not tries:
                    sys.exit("this is already running for this window")
                time.sleep(0.05)
        # handed to the copy itself, which can outlive this process
        places.held = (f.fileno(),)
        yield


def tell(found):
    for source in found["sources"]:
        print(source["name"])
        for i in source["items"]:
            names = ", ".join(i["names"])
            print(f"  {i['id']:26}{i['state']:11}{i.get('left', '') if i['state'] == 'ready' else ''}  {names}".rstrip())
    if not found["sources"]:
        print("no Herdr, Rex or Ghostty setup was found")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="verb", required=True)
    for verb in ("find", "apply", "state", "remove", "restore"):
        p = sub.add_parser(verb)
        p.add_argument("--home", default=under("DACTYL_APP_HOME", ".herdr-app-dactyl"), help="Dactyl's app home")
        if verb == "find":
            p.add_argument("--json", action="store_true", help="print json")
        elif verb == "apply":
            p.add_argument("items", nargs="+", metavar="ITEM", help="an id that find lists")
            p.add_argument("--run", default="", help="an id for this copy, for stopping it")
            p.add_argument("--dry-run", action="store_true", help="say what would be copied, change nothing")
        if verb == "remove":
            p.add_argument("--dry-run", action="store_true", help="count what would be closed, close nothing")
    args = ap.parse_args()
    places = Places(args.home)
    if args.verb == "find":
        found = find(places)
        print(json.dumps(found)) if args.json else tell(found)
        return 0
    if args.verb == "state":
        print(json.dumps(state(places)))
        return 0
    if args.verb == "apply":
        places.copy = Copy(places, args.run)
        if args.dry_run:
            return apply(places, args.items, True)
    if not os.path.isdir(places.home):
        sys.exit(f"no Dactyl app home at {places.home}")
    with alone(places):
        if args.verb == "apply":
            return apply(places, args.items, False)
        try:
            print(json.dumps(remove(places, args.dry_run) if args.verb == "remove" else restore(places)))
        except Failed as e:
            print(json.dumps(e.said()))
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main())
