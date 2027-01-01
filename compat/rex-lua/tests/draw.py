#!/usr/bin/env python3
"""how dactyl-block draws: a list given only the rows in view, and writing only the rows that changed"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, ".."))
import luablock as block
from harness import check, finish
from screen import Screen


def drawn(data, cols, rows, screen=None):
    screen = screen or Screen(cols, rows)
    screen.feed(data)
    return screen


class Out:
    """the drawing half of a block, writing into memory"""

    def __init__(self):
        self.shown = self.shown_size = None
        self.data = b""

    def show(self, lines, size):
        real, out = os.write, []
        block.os.write = lambda fd, data: out.append(bytes(data)) or len(data)
        try:
            block.Block.show(self, lines, size)
        finally:
            block.os.write = real
        return b"".join(out)


names = ["plain", "宽字符 wide row", "e\u0301 combi\u0301ne", "x" * 80, "", "tab\there", "bad\x1b[31m", "ｆｕｌｌ" * 9]


def tree(offset, selected, count=len(names) * 3, title="title"):
    items = [{"text": "%d %s" % (n, names[(n + offset) % len(names)]), "style": "accent" if n % 3 == 0 else None}
             for n in range(count)]
    return [{"kind": "text", "text": title, "style": "bold"}, {"kind": "list", "items": items, "selected": selected},
            {"kind": "text", "text": "end", "style": "dim"}]


def lines_of(t, size, offsets):
    lines = block.render(t, size[0], size[1], offsets)
    return lines + [""] * (size[1] - len(lines))


out, screen, offsets, size = Out(), Screen(30, 8), {}, (30, 8)
steps = [tree(0, 1), tree(0, 2), tree(0, 2), tree(0, 9), tree(0, 10), tree(0, 3), tree(1, 3), tree(1, 3, 2),
         tree(1, 1, 0), tree(2, 24), tree(5, 23, title="宽" * 40), tree(5, 22, title="e\u0301" * 40)]
for number, step in enumerate(steps):
    lines = lines_of(step, size, offsets)
    data = out.show(lines, size)
    screen.feed(data)
    full = drawn(Out().show(lines, size), *size)
    check("step %d is what a full repaint draws, colours too" % number, screen.shown == full.shown,
          (screen.text(), full.text()))
    if number == 1:
        check("moving the selection rewrites two rows", data.count(b"\x1b[K") == 2 and b"\x1b[H" not in data, data)
    if number == 2:
        check("an unchanged screen writes nothing", data == b"", data)
    if data:
        check("step %d is synchronized output" % number,
              data.startswith(b"\x1b[?2026h") and data.endswith(b"\x1b[?2026l"), data)

size = (20, 6)
screen.resize(*size)
lines = lines_of(steps[-1], size, offsets)
data = out.show(lines, size)
screen.feed(data)
check("a new size repaints every row", data.count(b"\x1b[K") == 6 and b"\x1b[H" in data, data)
check("and matches", screen.shown == drawn(Out().show(lines, size), *size).shown, screen.text())


def virtual(whole, size, offsets):
    """render whole with its list given by total, sending only the rows asked for"""
    cut = [dict(node) if node["kind"] == "list" else node for node in whole]
    items = cut[1].pop("items")
    cut[1]["total"] = len(items)
    want = []
    lines = block.render(cut, size[0], size[1], offsets, want)
    for w in want:
        cut[1].update(first=w["from"], items=items[w["from"] - 1:w["to"]])
        lines = block.render(cut, size[0], size[1], offsets)
    return lines, want


a, b, wrong, asked = {}, {}, [], 0
for step, selected in enumerate([1, 2, 5, 9, 24, 23, 10, 1, None, 99, 0, 7]):
    for size in ((30, 8), (30, 3), (30, 2), (12, 40)):
        for count in (0, 1, 5, 24):
            t = tree(step, selected, count)
            full = block.render(t, size[0], size[1], a)
            got, want = virtual(t, size, b)
            asked += len(want)
            if got != full or a != b:
                wrong.append((selected, size, count, got, full))
check("a list given only its rows in view draws as the whole list does", not wrong and asked, wrong[:1])

def plain_rows(ops, width, height):
    out = Out()
    lines = block.render({"kind": "frame", "ops": ops}, width, height, {})
    return drawn(out.show(lines, (width, height)), width, height).text().split("\n")


rows = plain_rows([[1, 1, "abcdef", ""], [3, 1, "宽", "1"], [2, 2, "xy", ""], [0, 3, 1, "7"], [-1, 3, "abc", "7"]], 10, 3)
check("a frame writes over what is there", rows[0] == "ab宽ef", rows)
check("and clips at the left edge", rows[1] == " xy" and rows[2].startswith("c"), rows)
rows = plain_rows([[1, 1, "宽宽", ""], [2, 1, "x", ""]], 6, 1)
check("half of a wide character is blanked", rows[0] == " x宽", rows)
lines = block.render({"kind": "frame", "ops": [[1, 1, "a\x1b[31mb", "1;\x1b"], [1, 9, "off", ""], [1, "no", "", ""]]}, 20, 2, {})
check("a frame cannot drive the terminal", lines == ["a?[31mb", ""], lines)

prompt = block.Prompt(1, "Name")
for key in list("one") + ["space"] + list("two"):
    prompt.press(key)
for key, want in (("ctrl+w", "one "), ("home", "one "), ("delete", "ne "), ("ctrl+k", "")):
    prompt.press(key)
    check("prompt %s" % key, "".join(prompt.text) == want, prompt.text)
for key in "abcdefghij" * 3:
    prompt.press(key)
line = drawn(prompt.line(20).encode(), 20, 1).text()
check("a long answer scrolls with the cursor", line.startswith(" Name ") and line.endswith("j") and len(line) <= 20, line)
check("enter and esc end a prompt", prompt.press("enter") == "done" and prompt.press("esc") == "cancel")

for width in (-1, 0, 3, 10):
    check("fit cuts plain text at %d" % width, block.fit("abcdefg", width) == "abcdefg"[:max(0, width)])

check("a mark adds a style to the cell that is there", block.render({"kind": "frame", "ops": [
    [1, 1, "ab", "1"], [2, 1, False, "7"], [4, 1, False, "7"]]}, 4, 1, {}) == ["\x1b[1ma\x1b[0m\x1b[1;7mb\x1b[0m \x1b[7m \x1b[0m"],
      block.render({"kind": "frame", "ops": [[1, 1, "ab", "1"], [2, 1, False, "7"], [4, 1, False, "7"]]}, 4, 1, {}))
for given, want in (("\x1b[1;5D", "ctrl+left"), ("\x1b[3;3~", "alt+delete"), ("\x1b\x7f", "alt+backspace"),
                    ("\x1b[15~", "f5"), ("\x1bOP", "f1"), ("\x1b[1;2H", "shift+home")):
    check("key %s" % want, block.keys_of(given) == [want], block.keys_of(given))
parts, left, _ = block.split_input("a\x1b[200~b\nc\x1b[201~d\x1b[200~e")
check("input is split at a paste", parts == [("keys", "a"), ("paste", "b\nc"), ("keys", "d")] and left == "\x1b[200~e", (parts, left))


def fed(text, size):
    """the parts of text read size characters at a time, with keys next to each other as one"""
    out, left, dropping = [], "", False
    for i in range(0, len(text), size):
        parts, left, dropping = block.split_input(left + text[i:i + size], dropping)
        for kind, value in parts:
            if kind == "keys" and out and out[-1][0] == "keys":
                out[-1] = ("keys", out[-1][1] + value)
            else:
                out.append((kind, value))
    return out, left, dropping


large = "p" * 1200000
for size in (4096, 65536, len(large) + 20):
    got = fed("a\x1b[200~" + large + "\x1b[201~b", size)
    check("a paste of 1.2 MB is left out, read by %d" % size, got == ([("keys", "a"), ("dropped", None), ("keys", "b")], "", False), str(got)[:200])
_, left, dropping = block.split_input("\x1b[200~" + large)
for cut in range(1, 6):
    one, rest, still = block.split_input(left + "\x1b[201~"[:cut], dropping)
    two = block.split_input(rest + "\x1b[201~"[cut:] + "b", still)
    check("its end marker split after %d" % cut, (one, still, two) == ([], True, ([("keys", "b")], "", False)), (one, still, two))
check("a paste of 1 MiB still arrives", fed("\x1b[200~" + "p" * block.MAX_LINE + "\x1b[201~", 4096)[0] == [("paste", "p" * block.MAX_LINE)])
for cut in (3, 4, 5):
    check("a start marker split after %d" % cut, fed("\x1b[200~"[:cut], 9)[0] == [] and
          block.split_input(fed("\x1b[200~"[:cut], 9)[1] + "\x1b[200~"[cut:] + "x\x1b[201~")[0] == [("paste", "x")])
check("osc 11 says light or dark", block.is_light("rgb:ffff/ffff/ffff") and block.is_light("rgb:1e1e/1e1e/2e2e") is False
      and block.is_light("nonsense") is None)
pair = {"sgr": "1;{31~32}"}
dark = block.sgr_of(pair)
block.light_terminal = True
light = block.sgr_of(pair)
block.light_terminal = False
check("a colour pair follows the background", (dark, light) == ("1;32", "1;31"), (dark, light))
prompt = block.Prompt(2, "Name")
prompt.paste("a\nb\tc\x1b")
check("a paste into a prompt drops control characters", "".join(prompt.text) == "abc", prompt.text)

finish("draw")
