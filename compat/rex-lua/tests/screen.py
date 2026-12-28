"""a screen for tests: the few terminal sequences dactyl-block writes, applied to a grid of cells"""
import codecs
import re
import unicodedata

TOKEN = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])|\x1b\][^\x07]*\x07|\r|\n|[^\x1b\r\n]", re.S)
PARTIAL = re.compile(r"\x1b(\[[0-9;?]*|\][^\x07]*)?\Z")


class Screen:
    def __init__(self, cols, rows):
        self.decode = codecs.getincrementaldecoder("utf-8")("replace")
        self.left = ""
        self.style = ""
        self.writes = 0
        self.resize(cols, rows)

    def resize(self, cols, rows):
        self.cols, self.rows, self.x, self.y = cols, rows, 0, 0
        self.cells = [[(" ", "")] * cols for _ in range(rows)]
        self.shown = self.snapshot()
        self.held = False

    def snapshot(self):
        return tuple(tuple(row) for row in self.cells)

    def feed(self, data):
        text = self.left + self.decode.decode(data)
        partial = PARTIAL.search(text)
        self.left = partial.group(0) if partial else ""
        for m in TOKEN.finditer(text[:len(text) - len(self.left)]):
            token, args, name = m.group(0), m.group(1), m.group(2)
            if name:
                self.control(args, name)
            elif token == "\r":
                self.x = 0
            elif token == "\n":
                self.y = min(self.rows - 1, self.y + 1)
            elif not token.startswith("\x1b"):
                self.put(token)
        if not self.held:
            self.shown = self.snapshot()

    def control(self, args, name):
        if args == "?2026":
            # synchronized output: the screen changes when the whole redraw is in
            self.held = name == "h"
            if name == "h":
                self.writes += 1
            else:
                self.shown = self.snapshot()
        elif name == "H":
            row, col = (args.split(";") + ["", ""])[:2]
            self.y = min(self.rows, int(row or 1)) - 1
            self.x = min(self.cols, int(col or 1)) - 1
        elif name == "G":
            self.x = min(self.cols, int(args or 1)) - 1
        elif name == "K":
            self.cells[self.y][self.x:] = [(" ", "")] * (self.cols - self.x)
        elif name == "m":
            self.style = "" if args in ("", "0") else args

    def put(self, ch):
        row = self.cells[self.y]
        if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Cf"):
            at = self.x - 1
            while at > 0 and row[at][0] == "":
                at -= 1
            if at >= 0:
                row[at] = (row[at][0] + ch, row[at][1])
            return
        width = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        # autowrap is off, so the cursor stays on the last column
        self.x = min(self.x, self.cols - width)
        row[self.x:self.x + width] = [(ch, self.style)] + [("", self.style)] * (width - 1)
        self.x = min(self.cols - 1, self.x + width)

    def lines(self):
        return ["".join(ch for ch, _ in row).rstrip() for row in self.shown]

    def text(self):
        return "\n".join(self.lines())
