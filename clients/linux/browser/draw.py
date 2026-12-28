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
SHAPES = {
    "back": [[(19, 12), (5, 12)], [(12, 19), (5, 12), (12, 5)]],
    "forward": [[(5, 12), (19, 12)], [(12, 5), (19, 12), (12, 19)]],
    "reload": [ARC + [(20.5, 8)], [(20.5, 3), (20.5, 8), (15.5, 8)]],
    "stop": [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    "plus": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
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


def mix(under, over, share):
    return tuple(round(u + (o - u) * share) for u, o in zip(under, over))
