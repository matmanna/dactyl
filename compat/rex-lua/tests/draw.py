#!/usr/bin/env python3
"""how dactyl-block draws: a list given only the rows in view, and writing only the rows that changed"""
import importlib.machinery
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from screen import Screen

loader = importlib.machinery.SourceFileLoader("dactyl_block", os.path.join(HERE, "..", "dactyl-block"))
block = importlib.util.module_from_spec(importlib.util.spec_from_loader("dactyl_block", loader))
loader.exec_module(block)

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL: %s %s" % (name, str(detail)[-700:]))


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

print("draw passed: %d, failed: %d" % (passed, failed))
sys.exit(1 if failed else 0)
