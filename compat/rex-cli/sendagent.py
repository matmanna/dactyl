"""dactyl send-to-agent: text and a picture for the agent beside a pane, put in its input and never submitted"""

import os
import re
import sys

import rexhosts
import rexlayout
from agentprompts import in_front, look, modes, program

PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
CONTROLS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def plain(text):
    """text without control characters. line breaks and tabs stay"""
    return CONTROLS.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))


def here(b):
    """whether this block is a running terminal of this machine"""
    return b["live"] and "/" not in b["addr"] and not b["rec"].get("remote") and not rexhosts.of(b["rec"])


def picture(rex, path):
    """the whole path of a picture, or raise"""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise rex.Fail(rex.NOT_FOUND, f"Error: there is no file {rex.shown(path)}")
    if not path.lower().endswith(PICTURES):
        raise rex.Fail(rex.USAGE, "rex: --image takes a " + ", ".join(PICTURES[:-1]) + " or " + PICTURES[-1] + " file")
    if not path.isprintable():
        raise rex.Fail(rex.USAGE, "rex: the path of the picture has characters that cannot be sent")
    return path


def dropped(path, name):
    """the path as a terminal writes a dropped file. agents attach a pasted path to a picture"""
    if name == "pi":
        # it leaves the path as text, for its model to open as written
        return f'"{path}"' if " " in path and '"' not in path else path
    return re.sub(r"([^\w@%+=:,./-])", r"\\\1", path)


def beside(ctx, me):
    """the other panes of a block's window, the ones that touch it first"""
    if not me["window"]:
        return []
    root = (ctx.world.doc_tabs.get(me["window"]["raw"]) or {}).get("root") or {}
    near = [rexlayout.neighbor(root, me["addr"], side) for side in ("left", "right", "above", "below")]
    pool = [b for b in me["window"]["blocks"] if b is not me and here(b)]
    return sorted(pool, key=lambda b: near.index(b["addr"]) if b["addr"] in near else len(near))


def target(rex, ctx, me, only=False):
    """(the block to send to, whether an agent runs in it). only leaves out a terminal without one"""
    opener = (me["rec"].get("labels") or {}).get(rex.L_OPENER)
    near = beside(ctx, me)
    for b in [b for b in ctx.world.visible_blocks() if b["addr"] == opener and b is not me and here(b)] + near:
        if in_front(b["rec"]):
            return b, True
    if only:
        raise rex.Fail(rex.NOT_FOUND, "Error: no agent runs in this tab or in the pane that opened this one")
    found = next((b for b in near if rex.flavor_of(b["rec"]) == rex.FLAVOR), None)
    if not found:
        raise rex.Fail(rex.NOT_FOUND, "Error: there is no agent pane: no agent runs in this tab or in the pane that opened "
                                      "this one, and no terminal is beside it")
    return found, False


def type_into(rex, ctx, b, make, agent=False):
    """send what make(whether the program takes pastes) returns, unless the program there waits for an answer"""
    address = b["addr"]
    if not here(b):
        raise rex.Fail(rex.FAILED, f"rex: {address} is not a running terminal of this machine, so nothing was sent")
    ctx.need_feature("terminal_modes", "sending to a pane")

    def data(call):
        if agent and not in_front(call("terminal.get", {"terminal": address})):
            raise rex.Fail(rex.FAILED, f"rex: another program runs in {address} now, so nothing was sent")
        if look(call, address):
            raise rex.Fail(rex.FAILED, f"rex: {address} waits for an answer and text could give one, so nothing was sent")
        return make(2004 in modes(call, address)).encode("utf-8", "replace")

    rex.raw_input(ctx, address, data)


def deliver(rex, ctx, b, text, path=None, agent=False):
    text = plain(text)
    path = path and dropped(path, program(b["rec"]))

    def make(pastes):
        if not pastes:
            # without the paste marks a line break is the enter key
            return " ".join(text.split() + ([path] if path else []))
        gap = " " if path and text and not text[-1].isspace() else ""
        return "".join(f"\x1b[200~{part}\x1b[201~" for part in (text + gap, path) if part)

    type_into(rex, ctx, b, make, agent)


def focus(rex, ctx, b):
    ctx.app_do("pane.focus", {"terminal": b["addr"]})


def command(rex, verb, ctx, opts, pos):
    if len(pos) > 1:
        raise rex.Fail(rex.USAGE, "rex: send-to-agent takes one TEXT (quote it)")
    if ctx.machine:
        raise rex.unsupported("send-to-agent on another machine")
    path = picture(rex, opts["image"]) if opts.get("image") is not None else None
    if pos and pos[0] != "-":
        text = pos[0]
    elif path and not pos and sys.stdin.isatty():
        text = ""
    else:
        text = sys.stdin.buffer.read().decode("utf-8", "replace")
    text = plain(text).rstrip("\n")
    if not text.strip() and not path:
        raise rex.Fail(rex.USAGE, "rex: there is no text to send")
    if opts.get("block") is not None:
        b = rex.pick_block(ctx, opts)
        agent = here(b) and in_front(b["rec"])
        if opts.get("agents_only") and not agent:
            raise rex.Fail(rex.NOT_FOUND, f"Error: no agent runs in {b['addr']}")
    else:
        me = rex.env_block(ctx, ctx.world.visible_blocks())
        if not me:
            raise rex.Fail(rex.NOT_FOUND, "Error: this does not run in a dactyl terminal, name the pane to send to with -b")
        b, agent = target(rex, ctx, me, opts.get("agents_only"))
    deliver(rex, ctx, b, text, path, agent)
    focused = opts.get("focus") is not False
    try:
        if focused:
            focus(rex, ctx, b)
    except rex.Fail as e:
        focused = False
        sys.stderr.write(f"rex: sent, but the pane was not focused: {rex.shown(e.message.removeprefix('rex: '))}\n")
    name = program(b["rec"])
    if opts.get("json"):
        return rex.emit_json({"block_id": b["id"], "program": name, "agent": agent, "focused": focused})
    rex.emit(f"sent to {b['addr']} ({rex.shown(name)})" + ("" if agent else ", where no agent runs"))
