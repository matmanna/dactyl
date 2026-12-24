#!/usr/bin/env python3
"""writes the glass layouts and themes from the plain dactyl ones, so they cannot drift"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# alpha per token. chrome is drawn twice (layout node and mod root): 0xB8 twice is about 92 percent,
# which keeps the state colours readable over a white window. the terminal sits on one chrome layer and
# two well layers: about 89 percent
LOOKS = {
    "glass": {"chrome": 0xB8, "well": 0x60, "popover": 0xE6},
    "frost": {"chrome": 0xB8, "well": 0xEB, "popover": 0xF5},
}
# charcoal's grey accents and muted ansi colours need a denser glass to stay at 4.5:1
DENSER = {"-charcoal": {"glass": {"well": 0x78}}}
# for Dactyl's own glass only: the solid theme's state hues, pushed until they read on it, dark then light. finished is the
# dot of an unseen finished agent; select stays as it is because selected rows are filled with it.
# the lightness steps between blocked, failed and done are for red-green colour blindness
STATE = (
    {"blocked": "#FFB08A", "needs": "#FFB08A", "failed": "#F79A95", "done": "#8CE8B4", "finished": "#6192E0"},
    {"blocked": "#973309", "needs": "#973309", "failed": "#BA2C27"},
)
# Dactyl's own terminal colours that fall under 4.5:1 (3:1 for 8) on glass over a white or black window, dark then light
ANSI = {"glass": (
    {1: "#F4756F", 4: "#709CE3", 5: "#B690AF", 8: "#787C88", 12: "#6E9AF1"},
    {1: "#BA2C28", 2: "#177143", 3: "#865900", 4: "#235DCB", 5: "#8540C2", 6: "#0C6E77", 7: "#60636C",
     9: "#C21C21", 10: "#207043", 11: "#865A00", 12: "#1159DD", 13: "#8935D2", 14: "#0D6D77"},
)}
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
    # the window base has no alpha, or it tints every region. reverse video draws its text in this colour
    c["background"] = alpha(c["background"], 0)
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
    gaps = out["options"]["pane_gaps"]["set"]
    gaps["off"] = {"main": {"content": {"pane": {"gap": 0, "corners": None}}}}
    # the plain gap sets put chrome back on these two, which stacks three chrome layers under each pane
    for size in ("4", "8", "12"):
        del gaps[size]["sheet"]["background"], gaps[size]["main"]["background"], gaps[size]["panel"]["background"]
    # files and changes draw no fill of their own, and one chrome layer is too thin for their text
    find(out, "panel")["background"] = "chrome"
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
                out = theme(source, look, is_light, quiet)
                if not quiet:
                    out["colors"].update(STATE[is_light])
                    for i, color in ANSI.get(look, ({}, {}))[is_light].items():
                        out["ansi"][i] = color
                write(ROOT / f"theme/dactyl-{look}{quiet}{end}.json", out)
        write(ROOT / f"layout/dactyl-{look}.json", layout(plain, look))


if __name__ == "__main__":
    main()
