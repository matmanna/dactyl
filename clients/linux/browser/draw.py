"""the toolbar's icons, drawn at the size of the terminal's cells and in its text colour

the terminal's font has no glyph for reload, and a fallback font draws one smaller and lower than the arrows
beside it, so every button is a small picture instead
"""
import base64
import math
import struct
import zlib

# strokes in a 24 by 24 box, as lists of points joined by lines
ARC = [(12 + 8.5 * math.cos(math.radians(a)), 12 + 8.5 * math.sin(math.radians(a))) for a in range(0, 316, 15)]
LENS = [(12 + 3.4 * math.cos(math.radians(a)), 13 + 3.4 * math.sin(math.radians(a))) for a in range(0, 361, 30)]
SHAPES = {
    "back": [[(19, 12), (5, 12)], [(12, 19), (5, 12), (12, 5)]],
    "forward": [[(5, 12), (19, 12)], [(12, 5), (19, 12), (12, 19)]],
    "reload": [ARC + [(20.5, 8)], [(20.5, 3), (20.5, 8), (15.5, 8)]],
    "stop": [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "pick": [[(20, 9), (20, 4), (4, 4), (4, 20), (9, 20)], [(11, 11), (20.5, 14.5), (16.3, 16.3), (14.5, 20.5), (11, 11)]],
    "screenshot": [[(3.5, 7.5), (7.5, 7.5), (9.5, 4.5), (14.5, 4.5), (16.5, 7.5), (20.5, 7.5), (20.5, 19), (3.5, 19), (3.5, 7.5)], LENS],
    "devtools": [[(8, 6.5), (3, 12), (8, 17.5)], [(16, 6.5), (21, 12), (16, 17.5)], [(13.6, 5), (10.4, 19)]],
    "close": [[(7.5, 7.5), (16.5, 16.5)], [(16.5, 7.5), (7.5, 16.5)]],
}


def png(width, height, rgba):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + rgba[y * width * 4:(y + 1) * width * 4] for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def mask(name, width, height):
    """how much of each pixel the shape covers, 0 to 1, row by row"""
    side = min(width, height) * 0.92
    unit = side / 24
    left, top = (width - side) / 2, (height - side) / 2
    half = max(side / 11, 1.3) / 2
    lines = []
    for stroke in SHAPES[name]:
        points = [(left + x * unit, top + y * unit) for x, y in stroke]
        lines += list(zip(points, points[1:]))
    out = []
    for y in range(height):
        for x in range(width):
            px, py = x + 0.5, y + 0.5
            near = 1e9
            for (ax, ay), (bx, by) in lines:
                dx, dy = bx - ax, by - ay
                along = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ((dx * dx + dy * dy) or 1)))
                near = min(near, math.hypot(px - ax - along * dx, py - ay - along * dy))
            out.append(max(0.0, min(1.0, half + 0.5 - near)))
    return out


def icon(cover, width, height, color, strength):
    """a png of the mask in one colour, as base64"""
    r, g, b = color
    rgba = b"".join(bytes((r, g, b, int(255 * strength * c))) for c in cover)
    return base64.b64encode(png(width, height, rgba))


def box(width, height, radius):
    """how far each pixel is outside a rounded box of that size, row by row. under 0 is inside"""
    out = []
    for y in range(height):
        for x in range(width):
            qx, qy = abs(x + 0.5 - width / 2) - width / 2 + radius, abs(y + 0.5 - height / 2) - height / 2 + radius
            out.append(math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius)
    return out


def plate(width, height, radius, margin=0):
    """a mask like an icon's: a rounded box, with empty columns on both sides"""
    row = [0.0] * margin
    inner = width - 2 * margin
    cover = [max(0.0, min(1.0, 0.5 - d)) for d in box(inner, height, radius)]
    return [c for y in range(height) for c in row + cover[y * inner:(y + 1) * inner] + row]


def part(cover, width, left, right):
    """some columns of a mask"""
    return [c for at in range(0, len(cover), width) for c in cover[at + left:at + right]]


def rim(cell, cols, rows, gap, radius, line, ground, edge):
    """the eight pictures that go over a page of that many cells, by where they go: a line along a rounded box, and
    the pane's own colour outside it. gap is how many pixels under its first row the page starts.
    they have the size they are shown at, since a stretched one is smeared"""
    cw, ch = cell
    wide = max(-(-radius // cw), 1)
    width, height = (2 * wide + 1) * cw, 3 * ch
    rgba = [bytes((*ground, 255))] * (width * gap)
    for d in box(width, height - gap, radius):
        out, on = max(0.0, min(1.0, d + 0.5)), max(0.0, min(1.0, line / 2 + 0.5 - abs(d + line / 2)))
        alpha = out + on * (1 - out)
        color = mix(edge, ground, out / alpha) if alpha else edge
        rgba.append(bytes((*color, round(alpha * 255))))
    made = {}
    for down, times in enumerate((1, rows - 2, 1)):
        for across, (left, size) in enumerate(((0, wide * cw), (wide * cw, cw), ((wide + 1) * cw, wide * cw))):
            if (down, across) != (1, 1):
                more = cols - 2 * wide if across == 1 else 1
                lines = [b"".join(rgba[y * width + left:y * width + left + size]) * more for y in range(down * ch, (down + 1) * ch)]
                made[down, across] = base64.b64encode(png(size * more, ch * times, b"".join(lines) * times))
    return wide, made


def mix(under, over, share):
    return tuple(round(u + (o - u) * share) for u, o in zip(under, over))
