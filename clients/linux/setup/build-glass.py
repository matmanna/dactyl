#!/usr/bin/env python3
"""writes the glass layouts and themes from the plain dactyl ones, so they cannot drift"""
import importlib.util, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# alpha per token. chrome is drawn twice (layout node and mod root): 0x9C twice is about 85 percent,
# which keeps dim text readable over a white window. the terminal sits on one chrome layer and two
# well layers: about 80 percent
LOOKS = {
    "glass": {"chrome": 0x9C, "well": 0x48, "popover": 0xE6},
    "frost": {"chrome": 0xB8, "well": 0xEB, "popover": 0xF5},
}
# charcoal's grey accents and muted ansi colours need a denser glass to stay at 4.5:1
DENSER = {"-charcoal": {"glass": {"chrome": 0xB8, "well": 0x78}}}
CLEAR = "#00000000"
# per palette, the quiet text over an unknown backdrop: (dim, muted), dark then light
QUIET = {
    "": (("#B4B7BD", "#CDCFD4"), ("#4E515A", "#3C3F47")),
    "-charcoal": (("#BABABA", "#D0D0D0"), ("#474747", "#333333")),
}


def alpha(color, a):
    return f"{color[:7]}{a:02X}"


def theme(base, look, light, quiet=""):
    a = {**LOOKS[look], **DENSER.get(quiet, {}).get(look, {})}
    out = json.loads(json.dumps(base))
    c = out["colors"]
    ink = "#000000" if light else "#FFFFFF"
    # the window base: any alpha left here tints every region again
    c["background"] = CLEAR
    c["well"] = alpha(c["well"], a["well"])
    c["chrome"] = alpha(c["chrome"], a["chrome"])
    c["canvas"] = CLEAR
    c["surface"] = CLEAR
    c["popover"] = alpha(c["popover"], a["popover"])
    c["raised"] = alpha("#FFFFFF", 0xA6 if light else 0x1A)
    c["hover"] = alpha(ink, 0x0F if light else 0x14)
    c["selected"] = alpha(ink, 0x17 if light else 0x21)
    # quiet text one step stronger, since the backdrop is no longer fixed
    c["dim"], c["muted"] = QUIET[quiet][light]
    for k in ("idle", "unknown", "working"):
        c[k] = c["dim"]
    for k in ("border", "input", "hairline", "ring", "split", "grip"):
        c[k] = alpha(ink, 0x1F if light else 0x24)
    if quiet == "-charcoal":
        c["input"] = alpha(ink, 0x80 if light else 0x66)
    return out


def layout(base, look):
    out = json.loads(json.dumps(base))
    out["title"] = "Dactyl Glass" if look == "glass" else "Dactyl Glass (no blur)"
    out["window_blur"] = look == "glass"
    # the terminal paints its own fill; this lets the tinted pane behind it show
    out["terminal_opacity"] = 0
    sheet = find(out, "sheet")
    if sheet:
        sheet["background"] = "canvas"
    # a translucent line color behind the panes would tint them, so here the panes draw their own
    out["options"]["pane_gaps"]["set"]["off"] = {"main": {"content": {"pane": {"gap": 0, "corners": None}}}}
    out["theme"] = {"light": f"dactyl-{look}-light", "dark": f"dactyl-{look}"}
    return out


def find(node, node_id):
    if node.get("id") == node_id:
        return node
    for child in node.get("children", []):
        hit = find(child, node_id)
        if hit:
            return hit
    return None


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(path.relative_to(ROOT))


def main():
    plain = json.loads((ROOT / "layout/dactyl.json").read_text())
    for look in LOOKS:
        for quiet in QUIET:
            for end, base, is_light in (("", "", False), ("-light", "-light", True)):
                source = json.loads((ROOT / f"theme/dactyl{quiet}{base}.json").read_text())
                write(ROOT / f"theme/dactyl-{look}{quiet}{end}.json", theme(source, look, is_light, quiet))
        write(ROOT / f"layout/dactyl-{look}.json", layout(plain, look))
    # themes made from terminal palettes: how strong their glass has to be depends on their colors
    spec = importlib.util.spec_from_file_location("import_theme", ROOT / "setup/import-theme.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    own = re.compile(r"dactyl(-(charcoal|black|night|catppuccin-mocha))?(-light)?|dactyl-(glass|frost)(-.*)?")
    for path in sorted((ROOT / "theme").glob("dactyl-*.json")):
        if own.fullmatch(path.stem):
            continue
        for look in LOOKS:
            write(ROOT / f"theme/dactyl-{look}-{path.stem.removeprefix('dactyl-')}.json", tool.glass(json.loads(path.read_text()), look))


if __name__ == "__main__":
    main()
