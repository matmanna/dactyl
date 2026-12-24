#!/usr/bin/env python3
"""writes the pages the stitch programs read: a full-screen app scrolled up three rows at a time, five ways"""
import random
import sys

W, H, STEP = 120, 50, 3
rng = random.Random(7)
WORDS = [w.strip() for w in "alpha beta gamma delta build test parse error warning line file open close read write merge page row scroll screen terminal agent status done".split()]


def transcript(n, blank_every=0, repeats=False):
    out = []
    for i in range(n):
        if blank_every and i % blank_every < 60 and i > 100:
            out.append("")
        elif rng.random() < 0.1:
            out.append("")
        elif repeats and rng.random() < 0.6:
            out.append("    ok")
        else:
            out.append((" ".join(rng.choice(WORDS) for _ in range(rng.randint(2, 14))) + " %d" % rng.randint(0, 10 ** 6))[:W - 2])
    return out


def pages(lines, bar=False, header=False, status=False):
    top = len(lines) - H
    n = 0
    while top >= 0:
        rows = [l.ljust(W) for l in lines[top:top + H]]
        if header:
            rows[0] = "== session: demo ==".ljust(W)
        if status:
            rows[H - 1] = ("elapsed %ds" % n).ljust(W)
        if bar:
            thumb = top * (H - 4) // max(1, len(lines) - H)
            rows = [r[:W - 1] + ("┃" if thumb <= i < thumb + 4 else "│") for i, r in enumerate(rows)]
        yield rows
        top -= STEP
        n += 1


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    captures = [
        pages(transcript(n)),
        pages(transcript(n), bar=True),
        pages(transcript(n), header=True, status=True),
        pages(transcript(n, blank_every=400), bar=True),
        pages(transcript(n, repeats=True)),
    ]
    out = [str(H)]
    for i, c in enumerate(captures):
        if i:
            out.append("==")
        for rows in c:
            out.extend(rows)
    sys.stdout.write("\n".join(out) + "\n")


main()
