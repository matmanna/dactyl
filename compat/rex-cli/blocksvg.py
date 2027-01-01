"""says what it takes to draw an svg, before the window draws it. each shape costs the pixels that it can cover and the
length of its path or text, again for every use of it. opacity, clips, masks and filters cost a layer of pixels each"""

import math
import re
from xml.parsers import expat

SPACE = "http://www.w3.org/2000/svg"
LINKS = ("http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace")
GROUPS = ("svg", "g", "a", "switch")
SHAPES = ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon")
# these are drawn where something else names them
NAMED = ("defs", "symbol", "linearGradient", "radialGradient", "clipPath", "mask", "marker", "filter")
# and these are not drawn at all
SILENT = ("title", "desc", "metadata", "style", "script", "foreignObject", "view", "cursor", "animate", "animateTransform", "animateMotion", "animateColor", "set",
          "font", "font-face", "font-face-src", "font-face-name", "font-face-uri", "glyph", "missing-glyph", "hkern", "vkern", "color-profile", "solidColor", "namedview", "RDF", "perspective", "flowRoot", "path-effect", "grid", "page")
INSIDE = ("stop", "tspan", "feMergeNode", "feFuncR", "feFuncG", "feFuncB", "feFuncA", "feDistantLight", "fePointLight", "feSpotLight")
# what a step of a filter costs for each pixel of its region
STEPS = {"feOffset": 3, "feFlood": 2, "feTile": 4, "feMerge": 1, "feColorMatrix": 7, "feComponentTransfer": 8, "feBlend": 11, "feComposite": 11, "feDiffuseLighting": 9,
         "feDisplacementMap": 11, "feGaussianBlur": 21, "feSpecularLighting": 22, "feDropShadow": 33}
KNOWN = {*GROUPS, *SHAPES, *NAMED, *SILENT, *INSIDE, *STEPS, "use", "text"}

# 300 of these take about a microsecond
MOST = 700_000_000
# what is in memory at the same time, in bytes
MOST_BYTES = 120_000_000
# a larger one is drawn smaller. a pane does not show more
MOST_PIXELS, MOST_SIDE = 4_000_000, 8000
MOST_SHAPES, MOST_POINTS, DEEPEST = 20_000, 1_000_000, 200
LAYER, CLIP, MASK = 3, 5, 6
SHAPE, LETTER, LETTER_EDGE, BYTE = 1000, 12_000, 150, 6
LINE, CURVE, STROKE, ROUND = 400, 1200, 3, 6000
# edges that cross the same line are sorted against each other
SORTED, EDGE, BANDS, FEW = 2, 120, 256, 100

UNITS = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4, "q": 96 / 101.6}
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
LENGTH = re.compile(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-zA-Z]*|%)\s*$")
STEP = re.compile(r"([MmZzLlHhVvCcSsQqTtAa])([^MmZzLlHhVvCcSsQqTtAa]*)")
ARC = re.compile(r"\s*,?\s*".join([f"({NUMBER.pattern})"] * 3 + ["([01])"] * 2 + [f"({NUMBER.pattern})"] * 2))
MOVE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
TEXTS = re.compile(r"/\*.*?\*/|\"[^\"]*\"|'[^']*'", re.S)
NAME = re.compile(r"url\s*\(\s*[\"']?\s*#([^\"')\s]+)", re.I)
# the last name of a selector. what it asks for besides that only makes it mean less
SELECTOR = re.compile(r"(?:\[[^\]]*\]|::?[-\w]+(?:\([^)]*\))?)")

PASSED_ON = ("fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linejoin", "stroke-linecap", "font-size", "letter-spacing", "word-spacing", "marker-start", "marker-mid", "marker-end")
OWN = ("opacity", "clip-path", "mask", "filter", "mix-blend-mode", "isolation", "transform", "transform-origin", "overflow")
STYLED = {*PASSED_ON, *OWN, "marker"}
SIZES = {"xx-small": 9, "x-small": 10, "small": 13, "medium": 16, "large": 18, "x-large": 24, "xx-large": 32}


class Refused(ValueError):
    pass


class Much(Refused):
    pass


def much():
    return Much("Too much to draw")


class Node:
    __slots__ = ("kind", "attrs", "kids", "text", "size")

    def __init__(self, kind, attrs, size):
        self.kind, self.attrs, self.kids, self.text, self.size = kind, attrs, [], 0, size


def number(text, default=0.0):
    try:
        return max(-1e15, min(1e15, float(text)))
    except (TypeError, ValueError):
        return default


def numbers(text):
    return [number(n) for n in NUMBER.findall(text or "")]


def parse(data):
    """(the outer element, {id: elements}, the style sheets, where the outer element starts) of an svg"""
    stack, sheets, top, ids, css, first = [], [], [], {}, [], []

    def start(name, attrs):
        space, _, kind = name.rpartition("}")
        # what is inside an element that is not drawn is not read
        known = space in ("", SPACE) and not (stack and stack[-1].kind in (None, *SILENT))
        if not stack:
            first.append(parser.CurrentByteIndex)
        if not stack and (kind != "svg" or not known):
            raise Refused("Not a picture")
        if known and kind in ("image", "feImage"):
            raise Refused("Holds another picture")
        if known and kind not in KNOWN:
            raise Refused(f"Uses <{kind[:40]}>")
        if len(stack) > DEEPEST:
            raise much()
        own = {}
        for name, value in attrs.items():
            space, _, name = name.rpartition("}")
            if space in ("", SPACE, *LINKS):
                own.setdefault(name, value)
        node = Node(kind if known else None, own, sum(map(len, attrs.values())) + len(attrs) * 8)
        if known and "id" in own:
            ids.setdefault(own["id"], []).append(node)
        if stack:
            stack[-1].kids.append(node)
        stack.append(node)
        sheets.append(kind == "style")

    def end(_):
        sheets.pop()
        top.append(stack.pop())

    def words(text):
        if sheets[-1]:
            css.append(text)
        else:
            stack[-1].text += len(text) if text.isascii() else len(text) + 3 * sum(c > "\u024f" for c in text)

    parser = expat.ParserCreate("utf-8", "}")
    parser.buffer_text = True
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, words
    try:
        parser.Parse(data, True)
    except expat.ExpatError:
        raise Refused("Not a picture")
    return top[-1], ids, "".join(css), first[0]


def declared(text):
    for line in text.split(";"):
        name, colon, value = line.partition(":")
        name = name.strip().lower()
        if colon and name in STYLED:
            yield name, value.replace("!important", "").strip()


def bare(text):
    """css without its remarks, and without the signs in its texts that mean something outside of them"""
    return TEXTS.sub(lambda m: "" if m[0][0] == "/" else re.sub(r"[{};:/*]", "", m[0]), text)


def sheet(text):
    """({name: [(property, value)]}, how many selectors). the name is a tag, .class, #id or * of the last part of a selector"""
    text = bare(text)
    if "\\" in text or text.count("{") != text.count("}"):
        raise Refused("Its style sheet cannot be read")
    rules, count = {}, 0
    for names, body in re.findall(r"([^{};]*)\{([^{}]*)\}", text):
        found = list(declared(body))
        for name in names.split(","):
            count += 1
            last = re.split(r"[\s>+~]+", SELECTOR.sub("", name).strip())[-1]
            part = re.search(r"#[^.#*]+", last) or re.search(r"\.[^.#*]+", last) or re.match(r"[^.#*]+", last)
            if found:
                rules.setdefault(part[0] if part else "*", []).extend(found)
    return rules, count


def joined(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    out = (a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f)
    if not all(abs(v) < 1e18 for v in out):
        raise much()
    return out


def moved(text):
    """the matrix of a transform, or None when it cannot be read"""
    out = (1, 0, 0, 1, 0, 0)
    if MOVE.sub("", text).strip(" ,\t\r\n") not in ("", "none"):
        return None
    for name, inside in MOVE.findall(text):
        if re.search(r"%|[a-z]{2}", inside.replace("px", "").replace("deg", "")):
            return None
        v, name = numbers(inside), name.lower()
        if name == "matrix" and len(v) == 6:
            by = tuple(v)
        elif name.startswith("translate") and v:
            x, y = {"translate": (v[0], v[1] if len(v) > 1 else 0), "translatex": (v[0], 0), "translatey": (0, v[0])}.get(name, (0, 0))
            by = (1, 0, 0, 1, x, y)
        elif name.startswith("scale") and v:
            x, y = {"scale": (v[0], v[1] if len(v) > 1 else v[0]), "scalex": (v[0], 1), "scaley": (1, v[0])}.get(name, (1, 1))
            by = (x, 0, 0, y, 0, 0)
        elif name == "rotate" and v:
            s, c = math.sin(math.radians(v[0])), math.cos(math.radians(v[0]))
            by = (c, s, -s, c, 0, 0)
            if len(v) >= 3:
                by = joined(joined((1, 0, 0, 1, v[1], v[2]), by), (1, 0, 0, 1, -v[1], -v[2]))
        elif name in ("skewx", "skewy") and v:
            by = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0) if name == "skewy" else (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        else:
            return None
        out = joined(out, by)
    return out


def around(box, other):
    if not box or not other:
        return box or other
    return min(box[0], other[0]), min(box[1], other[1]), max(box[2], other[2]), max(box[3], other[3])


def placed(box, m):
    xs, ys = (box[0], box[2]), (box[1], box[3])
    points = [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x in xs for y in ys]
    return min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)


def widened(box, by):
    return box and (box[0] - by, box[1] - by, box[2] + by, box[3] + by)


def ellipse(x, y, rx, ry, turn, side, ex, ey):
    """the box of the whole ellipse that an arc is a part of"""
    if not rx or not ry or (x, y) == (ex, ey):
        return None
    c, s = math.cos(turn), math.sin(turn)
    px, py = (c * (x - ex) + s * (y - ey)) / 2, (c * (y - ey) - s * (x - ex)) / 2
    far = (px / rx) ** 2 + (py / ry) ** 2
    if far > 1:
        rx, ry, far = rx * math.sqrt(far), ry * math.sqrt(far), 1
    by = math.sqrt(1 / far - 1) * (1 if side else -1) if far else 0
    qx, qy = by * rx * py / ry, -by * ry * px / rx
    mx, my = c * qx - s * qy + (x + ex) / 2, s * qx + c * qy + (y + ey) / 2
    wide, high = math.hypot(rx * c, ry * s), math.hypot(rx * s, ry * c)
    return mx - wide, my - high, mx + wide, my + high


def steps(d):
    """the lines and curves of a path, each as its points. an arc is the corners of its ellipse"""
    out, x, y, sx, sy, cx, cy, before = [], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, ""
    for name, text in STEP.findall(d):
        kind, near = name.lower(), name.islower()
        if kind == "z":
            out.append((x, y, sx, sy))
            x, y, before = sx, sy, kind
            continue
        if kind == "a":
            for rx, ry, turn, large, sweep, ex, ey in ARC.findall(text):
                ex, ey = number(ex) + near * x, number(ey) + near * y
                box = ellipse(x, y, abs(number(rx)), abs(number(ry)), math.radians(number(turn) % 360), large != sweep, ex, ey)
                out.append((x, y, *(box or (x, y, ex, ey)), ex, ey))
                x, y = ex, ey
            before = kind
            continue
        v = [number(n) for n in NUMBER.findall(text)]
        if kind in "hv":
            for n in v:
                ex, ey = (n + near * x, y) if kind == "h" else (x, n + near * y)
                out.append((x, y, ex, ey))
                x, y = ex, ey
        elif kind in "mlt":
            for i in range(0, len(v) - 1, 2):
                ex, ey = v[i] + near * x, v[i + 1] + near * y
                if kind == "m" and not i:
                    sx, sy = ex, ey
                elif kind == "t":
                    cx, cy = (2 * x - cx, 2 * y - cy) if before in ("q", "t") else (x, y)
                    out.append((x, y, cx, cy, ex, ey))
                    before = kind
                else:
                    out.append((x, y, ex, ey))
                x, y = ex, ey
        else:
            size = {"c": 6, "s": 4, "q": 4}[kind]
            for i in range(0, len(v) - size + 1, size):
                p = [n + near * (y if k & 1 else x) for k, n in enumerate(v[i:i + size])]
                if kind == "s":
                    p[:0] = (2 * x - cx, 2 * y - cy) if before in ("c", "s") else (x, y)
                out.append((x, y, *p))
                cx, cy, x, y, before = p[-4], p[-3], p[-2], p[-1], kind
        before = kind
    return out


def pairs(rows, spread):
    """how many of these (from, to, how many) may lie beside each other, counted in bands"""
    low = min(r[0] for r in rows)
    band = (max(r[1] for r in rows) - low) / BANDS or 1
    begin, now = [0.0] * (BANDS + 1), [0.0] * (BANDS + 2)
    for a, b, many in rows:
        i, j = min(BANDS, int((a - low) / band)), min(BANDS, int((b - low) / band))
        if spread:
            many /= j - i + 1
            for k in range(i, j + 1):
                begin[k] += many
                now[k] += many
                now[k + 1] -= many
        else:
            begin[i] += many
            now[i] += many
            now[j + 1] -= many
    active = found = 0
    for k in range(BANDS + 1):
        active += now[k]
        found += begin[k] * active
    return found


class Look:
    """what an element gets from the ones around it"""
    __slots__ = ("m", "lost", "style", "wide", "high", "layers", "deep")

    def __init__(self, m, lost, style, wide, high, layers=0, deep=0):
        self.m, self.lost, self.style, self.wide, self.high, self.layers, self.deep = m, lost, style, wide, high, layers, deep

    def with_(self, **more):
        out = Look(self.m, self.lost, self.style, self.wide, self.high, self.layers, self.deep)
        for name, value in more.items():
            setattr(out, name, value)
        return out


class Count:
    def __init__(self, top, ids, rules, selectors, size):
        self.top, self.ids, self.rules, self.selectors = top, ids, rules, selectors
        self.size = size
        self.work = self.kept = self.seen = self.points = 0
        self.inside = set()
        self.paths, self.paints = {}, {}

    def spend(self, work):
        self.work += work
        if self.work > MOST:
            raise much()

    # a box may lie anywhere, so only its size counts. what is in a layer can be up to five times as wide and as high as the picture
    def area(self, box, layers):
        by = 5 if layers else 1
        return box and min(max(0, box[2] - box[0]) + 2, self.size[0] * by) * min(max(0, box[3] - box[1]) + 2, self.size[1] * by) or 0

    def everywhere(self):
        return -2 * self.size[0], -2 * self.size[1], 3 * self.size[0], 3 * self.size[1]

    def styled(self, node, look):
        """the values that each property may have here. a rule that may be meant for the element counts"""
        attrs, got = node.attrs, {}
        for name in STYLED:
            if name in attrs:
                got[name] = [attrs[name].strip()]
        if self.rules:
            for name in ("*", node.kind, *(f".{c}" for c in attrs.get("class", "").split()), "#" + attrs.get("id", "")):
                for key, value in self.rules.get(name, ()):
                    if value not in got.setdefault(key, []):
                        got[key].append(value)
        if "style" in attrs:
            text = bare(attrs["style"])
            if "\\" in text:
                raise much()
            for name, value in declared(text):
                got[name] = [value, *(got.get(name, []) if name in PASSED_ON else ())]
        for value in got.pop("marker", ()):
            for name in ("marker-start", "marker-mid", "marker-end"):
                got.setdefault(name, []).append(value)
        style = dict(look.style)
        for name in PASSED_ON:
            if name in got and got[name] != ["inherit"]:
                style[name] = got[name] + (look.style.get(name, []) if "inherit" in got[name] else [])
        if "font-size" in got:
            style["font-size"] = [max(self.letters(v, look.style["font-size"][0]) for v in style["font-size"])]
        return got, style

    def letters(self, value, around):
        if isinstance(value, float):
            return value
        value = value.lower()
        at = LENGTH.match(value)
        if not at:
            return float(SIZES.get(value, around * 1.5))
        size = abs(number(at[1]))
        return min(1e15, size * (UNITS[at[2]] if at[2] in UNITS else around / 100 if at[2] == "%" else around))

    def long(self, value, look, whole):
        at = LENGTH.match(value) if isinstance(value, str) else None
        if not at:
            return 0.0
        unit = at[2].lower()
        return number(at[1]) * (UNITS[unit] if unit in UNITS else whole / 100 if unit == "%" else look.style["font-size"][0])

    def wide(self, node, name, look, default="0"):
        return self.long(node.attrs.get(name, default), look, look.wide)

    def high(self, node, name, look, default="0"):
        return self.long(node.attrs.get(name, default), look, look.high)

    def named(self, values, kinds=None):
        for value in values or ():
            for name in NAME.findall(value) if isinstance(value, str) else ():
                for node in self.ids.get(name, ()):
                    if kinds is None or node.kind in kinds:
                        yield node

    # a gradient is made again for each shape, and looks at each of its colors for each pixel
    def paint(self, values):
        most = 1
        for node in self.named(values):
            if id(node) not in self.paints:
                stops, hops, seen, now = 0, 0, set(), [node]
                while now:
                    one = now.pop()
                    if id(one) in seen:
                        continue
                    seen.add(id(one))
                    hops += 1
                    stops += sum(k.kind == "stop" for k in one.kids)
                    now += self.ids.get(one.attrs.get("href", "").strip()[1:], ())
                self.paints[id(node)] = stops, hops
            stops, hops = self.paints[id(node)]
            self.spend(hops * SHAPE + stops * 20)
            most = max(most, 4 + stops / 16)
        return most

    def see(self, node):
        self.seen += 1
        self.kept += 1000
        if self.seen > MOST_SHAPES:
            raise much()
        self.spend(SHAPE + node.size * BYTE + self.selectors * 20)

    def walk(self, node, look):
        """(the box it draws in, the bytes in use at once while it is drawn)"""
        if node.kind is None or node.kind not in (*GROUPS, *SHAPES, "use", "text") or id(node) in self.inside:
            return None, 0
        if look.deep > DEEPEST:
            raise much()
        self.see(node)
        got, style = self.styled(node, look)
        look = look.with_(style=style, deep=look.deep + 1)
        if "transform" in got:
            by = moved(got["transform"][0]) if len(got["transform"]) == 1 else None
            if by is None or "transform-origin" in got and by[:4] != (1, 0, 0, 1):
                look.lost = True
            else:
                look.m = joined(look.m, by)
        effects = [f for f in got.get("filter", ()) if f.lower() != "none"]
        clips = list(self.named(got.get("clip-path"), ("clipPath",)))
        masks = list(self.named(got.get("mask"), ("mask",)))
        faded = any(number(v.rstrip("%"), .5) / (100 if "%" in v else 1) < 1 for v in got.get("opacity", ()))
        mixed = any(v.lower() not in ("normal", "auto") for name in ("mix-blend-mode", "isolation") for v in got.get(name, ()))
        layered = bool(effects or clips or masks or faded or mixed)
        cut = node.kind == "svg" and node is not self.top
        look.layers += layered + cut
        self.inside.add(id(node))
        if node.kind in SHAPES:
            box, live = self.shape(node, look)
        elif node.kind == "text":
            box, live = self.text(node, look)
        elif node.kind == "use":
            box, live = self.use(node, look)
        else:
            box, live = self.all(node, self.viewed(node, look, None) if cut else look)
        self.inside.discard(id(node))
        if cut:
            live = self.layer(box, live, CLIP)
        if layered and box:
            if effects:
                box, live = self.filtered(effects, box, look, live)
            for many, cost in ((clips, CLIP), (masks, MASK)):
                for other in many:
                    live = max(live, self.cut(other, box, look, cost))
            live = self.layer(box, live, 1 if mixed else 0)
        return box, live

    def layer(self, box, live, more=0):
        area = self.area(box, 1)
        self.spend(area * (LAYER + more))
        live += area * (8 if more else 4)
        if live > MOST_BYTES:
            raise much()
        return live

    def all(self, node, look):
        box, live = None, 0
        for kid in node.kids:
            b, n = self.walk(kid, look)
            box, live = around(box, b), max(live, n)
        return box, live

    def cut(self, node, box, look, cost):
        """a clip or a mask is drawn on a layer of its own"""
        if id(node) in self.inside:
            return 0
        self.inside.add(id(node))
        self.see(node)
        got, style = self.styled(node, look)
        units = node.attrs.get("clipPathUnits" if node.kind == "clipPath" else "maskContentUnits")
        m = (box[2] - box[0], 0, 0, box[3] - box[1], box[0], box[1]) if units == "objectBoundingBox" else look.m
        by = moved(got["transform"][0]) if len(got.get("transform", ())) == 1 else None
        inner = look.with_(m=joined(m, by) if by else m, lost=look.lost or "transform" in got and by is None, style=style, deep=look.deep + 1, layers=look.layers + 1)
        area = self.area(box, 1)
        self.spend(area * cost)
        _, live = self.all(node, inner)
        for other in [*self.named(got.get("clip-path"), ("clipPath",)), *self.named(got.get("mask"), ("mask",))]:
            live = max(live, self.cut(other, box, inner, cost))
        self.inside.discard(id(node))
        if live + area * 8 > MOST_BYTES:
            raise much()
        return live + area * 8

    def filtered(self, effects, box, look, live):
        # what is turned is drawn once more, straight
        turned = 1 if look.m[1] == look.m[2] == 0 else 2
        for text in effects:
            for node in self.named([text], ("filter",)):
                self.see(node)
                a = node.attrs
                if a.get("filterUnits") == "userSpaceOnUse":
                    x, y = self.wide(node, "x", look, "-10%"), self.high(node, "y", look, "-10%")
                    region = placed((x, y, x + self.wide(node, "width", look, "120%"), y + self.high(node, "height", look, "120%")), look.m)
                    if look.lost:
                        region = self.everywhere()
                else:
                    x, y, w, h = (self.long(v, look, 1) for v in (a.get("x", "-10%"), a.get("y", "-10%"), a.get("width", "120%"), a.get("height", "120%")))
                    bw, bh = box[2] - box[0], box[3] - box[1]
                    region = box[0] + x * bw, box[1] + y * bh, box[0] + (x + w) * bw, box[1] + (y + h) * bh
                area, kept = self.area(region, 1) * turned, 2
                for step in node.kids:
                    if step.kind not in STEPS:
                        continue
                    self.see(step)
                    parts = [k for k in step.kids if k.kind]
                    kept += 1
                    self.spend(area * (STEPS[step.kind] + 5 * sum(k.kind == "feMergeNode" for k in parts)) + SHAPE * len(parts) + 6 * step.size)
                live += area * 4 * kept
                box = around(box, region)
            inside = NAME.sub("", text)
            if "(" in inside.replace("url", ""):
                pad = 3 * sum(map(abs, numbers(inside)))
                box = widened(box, pad * self.scale(look))
                area = self.area(box, 1) * turned
                for name in re.findall(r"([\w-]+)\s*\(", inside):
                    wide = name.lower() in ("drop-shadow", "blur")
                    self.spend(area * (120 if wide else 12))
                    live += area * 4 * (12 if wide else 4)
            if live > MOST_BYTES:
                raise much()
        return box, live

    def scale(self, look):
        a, b, c, d = map(abs, look.m[:4])
        return max(a + c, b + d)

    def viewed(self, node, look, size):
        """what is inside an svg or a symbol, which has measures of its own"""
        given = size or {}
        w = self.long(given.get("width") or node.attrs.get("width", "100%"), look, look.wide)
        h = self.long(given.get("height") or node.attrs.get("height", "100%"), look, look.high)
        m = look.m if size else joined(look.m, (1, 0, 0, 1, self.wide(node, "x", look), self.high(node, "y", look)))
        view = numbers(node.attrs.get("viewBox"))
        if len(view) == 4 and view[2] > 0 and view[3] > 0:
            return look.with_(m=joined(m, fitted(view, w, h, node.attrs.get("preserveAspectRatio", ""))), wide=view[2], high=view[3])
        return look.with_(m=m, wide=w, high=h)

    def use(self, node, look):
        inner = look.with_(m=joined(look.m, (1, 0, 0, 1, self.wide(node, "x", look), self.high(node, "y", look))))
        box, live = None, 0
        for other in self.ids.get(node.attrs.get("href", "").strip()[1:], ()):
            if id(other) in self.inside:
                continue
            if other.kind in ("symbol", "svg"):
                self.inside.add(id(other))
                self.see(other)
                got, style = self.styled(other, inner)
                lost = inner.lost or "transform" in got
                b, n = self.all(other, self.viewed(other, inner.with_(style=style, lost=lost, layers=inner.layers + 1), node.attrs))
                n = self.layer(b, n, CLIP)
                if any(name in got for name in ("opacity", "filter", "mask", "clip-path", "mix-blend-mode")):
                    b, n = self.effects_of(other, got, b, n, inner)
                self.inside.discard(id(other))
            else:
                b, n = self.walk(other, inner)
            box, live = around(box, b), max(live, n)
        return box, live

    def effects_of(self, node, got, box, live, look):
        if not box:
            return box, live
        box, live = self.filtered([f for f in got.get("filter", ()) if f != "none"], box, look, live)
        for name, kind, cost in (("clip-path", "clipPath", CLIP), ("mask", "mask", MASK)):
            for other in self.named(got.get(name), (kind,)):
                live = max(live, self.cut(other, box, look, cost))
        return box, self.layer(box, live, 1)

    def outline(self, node, look):
        """the steps of a shape"""
        kind, a = node.kind, node.attrs
        if kind in ("path", "polyline", "polygon"):
            text = a.get("d" if kind == "path" else "points", "")
            key = kind, text
            if key not in self.paths:
                if kind == "path":
                    self.paths[key] = steps(text)
                else:
                    v = numbers(text)
                    points = list(zip(v[::2], v[1::2]))
                    points += points[:1]
                    self.paths[key] = [(*p, *q) for p, q in zip(points, points[1:])]
            return self.paths[key]
        x, y = self.wide(node, "x", look), self.high(node, "y", look)
        if kind == "rect":
            w, h = self.wide(node, "width", look), self.high(node, "height", look)
            if w <= 0 or h <= 0:
                return []
            if "rx" in a or "ry" in a:
                return [(x, y, x + w, y, x + w, y + h), (x + w, y + h, x, y + h, x, y)]
            return [(x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)]
        if kind == "line":
            return [(self.wide(node, "x1", look), self.high(node, "y1", look), self.wide(node, "x2", look), self.high(node, "y2", look))]
        most = max(look.wide, look.high)
        rx, ry = (self.long(a.get(n, "0"), look, most) for n in (("r", "r") if kind == "circle" else ("rx", "ry")))
        if kind == "ellipse":
            rx, ry = rx or ry, ry or rx
        cx, cy = self.wide(node, "cx", look), self.high(node, "cy", look)
        return [(cx - rx, cy, cx - rx, cy - ry, cx + rx, cy + ry, cx + rx, cy)] if rx > 0 and ry > 0 else []

    def shape(self, node, look):
        path = self.outline(node, look)
        if not path:
            return None, 0
        self.points += len(path)
        self.kept += 100 * len(path)
        if self.points > MOST_POINTS:
            raise much()
        m, style = look.m, look.style
        xs = [v for p in path for v in p[::2]]
        ys = [v for p in path for v in p[1::2]]
        box = self.everywhere() if look.lost else placed((min(xs), min(ys), max(xs), max(ys)), m)
        area = self.area(box, look.layers)
        curves = sum(len(p) > 4 for p in path)
        filled = style["fill"] != ["none"] and node.kind != "line"
        stroked = any(v != "none" for v in style["stroke"])
        live = 200 * len(path)
        if filled:
            self.spend(area * self.paint(style["fill"]) + (len(path) - curves) * LINE + curves * CURVE)
            self.edges(path, look, 1, 0, None)
        if stroked:
            sw = max(self.long(v, look, max(look.wide, look.high)) for v in style["stroke-width"])
            scale = self.scale(look) if not look.lost else 1e6
            length = sum(abs(p[i] - p[i - 2]) + abs(p[i + 1] - p[i - 1]) for p in path for i in range(2, len(p), 2))
            dash = self.dash(style, look)
            pieces = min(1e6, length / dash) * 2 if dash else 0
            pad = sw * scale * 2
            box = widened(box, min(pad, 4 * max(self.size)))
            paint = self.paint(style["stroke"])
            # the colors of a gradient are worked out for 16 pixels at a time, and a thin line has fewer beside each other
            least, over = (16, 4) if paint > 1 else (2, 1)
            covered = min(self.area(box, look.layers) * over, (length * scale + len(path) * (sw * scale + 2)) * (sw * scale + least))
            rounds = len(path) + pieces if any("round" in v for name in ("stroke-linejoin", "stroke-linecap") for v in style.get(name, ())) else 0
            self.spend(covered * paint + (len(path) + pieces) * LINE * 2 + curves * CURVE * 3 + rounds * ROUND)
            live += pieces * 200
            self.edges(path, look, STROKE, sw * scale, dash)
        for name in ("marker-start", "marker-mid", "marker-end"):
            for other in self.named(style.get(name), ("marker",)):
                b, n = self.marked(other, look, len(path) if name == "marker-mid" else 1)
                if b:
                    box = widened(box, max(b[2] - b[0], b[3] - b[1]) + max(abs(b[0] - m[4]), abs(b[1] - m[5])))
                live = max(live, n)
        return box, live

    def dash(self, style, look):
        """the length of a dash and its gap, the shortest that the line may have"""
        found = []
        for text in style.get("stroke-dasharray", ()):
            v = [abs(self.long(n, look, max(look.wide, look.high))) for n in re.split(r"[\s,]+", text) if n]
            if sum(v) > 0:
                found.append(sum(v) / len(v))
        return min(found, default=None)

    def edges(self, path, look, by, pad, dash):
        """what it takes to follow the edges of a path down the picture. those that cross each other are sorted again"""
        m = look.m
        most = self.size[1] * (5 if look.layers else 1)
        if look.lost:
            return self.spend(by * EDGE * most * len(path) * 3 + SORTED * (by * 3 * len(path)) ** 2 + (1e12 if dash else 0))
        scale = self.scale(look)
        if len(path) <= FEW and not dash:
            tall = sum(min(most, sum(abs(m[1] * (p[i] - p[i - 2]) + m[3] * (p[i + 1] - p[i - 1])) for i in range(2, len(p), 2)) + pad) for p in path)
            return self.spend(by * EDGE * tall + SORTED * (by * 3 * len(path)) ** 2)
        self.points += len(path)
        if self.points > MOST_POINTS:
            raise much()
        across, down, tall = [], [], 0
        for p in path:
            xs = [m[0] * p[i] + m[2] * p[i + 1] for i in range(0, len(p), 2)]
            ys = [m[1] * p[i] + m[3] * p[i + 1] for i in range(0, len(p), 2)]
            low, high = min(ys) - pad / 2, max(ys) + pad / 2
            many = by if len(p) == 4 or ys == sorted(ys) or ys == sorted(ys, reverse=True) else 3 * by
            pieces = 1
            if dash:
                pieces += min(1e6, sum(abs(p[i] - p[i - 2]) + abs(p[i + 1] - p[i - 1]) for i in range(2, len(p), 2)) / dash)
            tall += min(most, high - low) * many + (pieces - 1) * min(most, pad + 2 * dash * scale if dash else 0) * by
            down.append((low, high, many * pieces))
            across.append((min(xs) - pad / 2, max(xs) + pad / 2, many * pieces))
        self.spend(EDGE * tall + SORTED * min(pairs(down, dash), pairs(across, dash)))

    def marked(self, node, look, times):
        if id(node) in self.inside or not times:
            return None, 0
        self.inside.add(id(node))
        work, seen, points, kept = self.work, self.seen, self.points, self.kept
        self.see(node)
        _, style = self.styled(node, look)
        by = 1 if node.attrs.get("markerUnits") == "userSpaceOnUse" else max(self.long(v, look, look.wide) for v in look.style["stroke-width"])
        w, h = self.wide(node, "markerWidth", look, "3"), self.high(node, "markerHeight", look, "3")
        view = numbers(node.attrs.get("viewBox"))
        m = fitted(view, w, h, node.attrs.get("preserveAspectRatio", "")) if len(view) == 4 and view[2] > 0 and view[3] > 0 else (1, 0, 0, 1, 0, 0)
        box, live = self.all(node, look.with_(m=joined(joined(look.m, (by, 0, 0, by, 0, 0)), m), style=style, layers=look.layers + 1, deep=look.deep + 1))
        live = self.layer(box, live, CLIP)
        self.inside.discard(id(node))
        # it turns with the line, and then covers up to twice as much
        self.seen, self.points, self.kept = seen + (self.seen - seen) * times, points + (self.points - points) * times, kept + (self.kept - kept) * times
        if self.seen > MOST_SHAPES or self.points > MOST_POINTS:
            raise much()
        self.spend((self.work - work) * (2 * times - 1))
        return box, live

    def text(self, node, look):
        """letters are not looked up in a font here: one is taken to be as wide as it is high"""
        letters = mixed = spans = run = longest = 0
        xs, ys, more, size, paint, turned = [], [], 0.0, 0.0, 1, False
        space = stroke = 0.0
        pieces = 0.0
        todo = [(node, look)]
        while todo:
            one, at = todo.pop()
            if one is not node:
                if one.kind not in ("tspan", "a"):
                    continue
                self.see(one)
                at = at.with_(style=self.styled(one, at)[1])
            a, fs = one.attrs, at.style["font-size"][0]
            for name, to, whole in (("x", xs, look.wide), ("y", ys, look.high)):
                found = [self.long(n, at, whole) for n in re.split(r"[\s,]+", a.get(name, "")) if n]
                to += found
                if found:
                    run = spans = 0
            spans += 1
            more += sum(abs(self.long(n, at, look.wide)) for name in ("dx", "dy") for n in re.split(r"[\s,]+", a.get(name, "")) if n)
            turned = turned or any(n in a for n in ("rotate", "textLength", "writing-mode", "baseline-shift")) or "writing-mode" in a.get("style", "")
            size = max(size, fs)
            space = max([space, *(abs(self.long(v, at, 0)) for name in ("letter-spacing", "word-spacing") for v in at.style.get(name, ()))])
            paint = max(paint, self.paint(at.style["fill"]))
            if any(v != "none" for v in at.style["stroke"]):
                paint = max(paint, self.paint(at.style["stroke"]))
                wide = max(self.long(v, at, look.wide) for v in at.style["stroke-width"])
                stroke = max(stroke, wide)
                dash = self.dash(at.style, at)
                pieces += one.text * (30 + (min(1e6, 12 * fs / dash) if dash else 0))
            letters += one.text
            run += one.text
            # a part of a line looks at the whole line
            mixed += run + one.text * spans
            longest = max(longest, run)
            todo += [(k, at) for k in reversed(one.kids)]
        if not letters:
            return None, 0
        scale = self.scale(look) if not look.lost else 1e6
        wide = longest * (size * 1.2 + space) + more
        tall = wide if turned else 1.5 * size + more
        xs, ys = xs or [0.0], ys or [0.0]
        box = self.everywhere() if look.lost else placed((min(xs) - wide, min(ys) - tall, max(xs) + wide, max(ys) + tall), look.m)
        one = (size * 1.2 + stroke) * scale
        by = 5 if look.layers else 1
        covered = min(self.area(box, look.layers), letters * min(one, self.size[0] * by) * min(one, self.size[1] * by))
        self.spend(covered * paint * (2 if stroke else 1) + letters * (LETTER + LETTER_EDGE * min(one, self.size[1] * by) * (4 if stroke else 1)))
        self.spend(letters * letters / 8 + mixed * 80 + pieces * LINE * 2)
        self.kept += letters * 1300
        return box, pieces * 200

    def run(self, look):
        live = self.walk(self.top, look)[1]
        return self.work, live + self.kept


def fitted(view, w, h, how):
    x, y = w / view[2], h / view[3]
    if "none" not in how:
        x = y = max(x, y) if "slice" in how else min(x, y)
    return joined((x, 0, 0, y, (w - view[2] * x) / 2 if "xMin" not in how else 0, (h - view[3] * y) / 2 if "YMin" not in how else 0), (1, 0, 0, 1, -view[0], -view[1]))


TAG = re.compile(rb"<[^\s/>]+(?:\s+[^\s=>]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*")
SIZED = re.compile(rb"(\s)([^\s=>]+)(\s*=\s*)(\"[^\"]*\"|'[^']*')")


def resized(data, at, size, view, by):
    """the same drawing with another width and height"""
    tag = TAG.match(data, at)
    kept = SIZED.sub(lambda m: b"" if m[2] in (b"width", b"height", b"viewBox") else m[0], tag[0])
    new = 'width="%.6g" height="%.6g" viewBox="%s"' % (size[0] * by, size[1] * by, " ".join("%.9g" % v for v in view))
    return data[:at] + kept + b" " + new.encode() + data[tag.end():]


def measure(data, most=MOST_PIXELS):
    """({"size", "pixels", "work", "bytes", "data"}, None) of an svg that the window can draw, or (None, why not). data is what the window gets instead
    when the svg is larger than it needs"""
    for smaller in (1, 2, 4):
        try:
            return counted(data, most / smaller), None
        except Much:
            continue
        except Refused as e:
            return None, str(e)
        except RecursionError:
            break
    return None, str(much())


def counted(data, most):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused("Not a picture")
    # one that is declared and not used does nothing
    if "<!ENTITY" in text and re.search(r"&(?!(?:lt|gt|amp|quot|apos|#\w+);)|<!ENTITY\s+(?:%|(?:lt|gt|amp|quot|apos)\b)", text):
        raise Refused("Uses XML entities")
    data = text.encode()
    top, ids, css, at = parse(data)
    size = size_of(top.attrs)
    if not size:
        raise Refused("Has no width and height")
    view = numbers(top.attrs.get("viewBox"))
    if len(view) != 4 or view[2] <= 0 or view[3] <= 0:
        view = [0, 0, *size]
    # the window draws it at twice its size
    by = min(1, math.sqrt(most / (size[0] * size[1] * 4)), MOST_SIDE / max(size) / 2)
    wide, high = size[0] * by, size[1] * by
    if min(wide, high) < .5:
        raise Refused("Too large to show" if by < 1 else "Has no width and height")
    pixels = wide * high * 4
    rules, selectors = sheet(css)
    m = joined((2, 0, 0, 2, 0, 0), fitted(view, wide, high, top.attrs.get("preserveAspectRatio", "")))
    style = {"fill": ["black"], "stroke": ["none"], "stroke-width": ["1"], "font-size": [16.0]}
    count = Count(top, ids, rules, selectors, (wide * 2, high * 2))
    count.spend(pixels * 2)
    work, live = count.run(Look(m, False, style, view[2], view[3]))
    if pixels * 4 + live > MOST_BYTES:
        raise much()
    # the window holds it four times for a moment when it is done
    return {"size": size, "pixels": round(pixels), "work": int(work), "bytes": int(max(pixels * 16, pixels * 4 + live)), "data": resized(data, at, size, view, by) if by < 1 else None}


def size_of(attrs):
    box = re.fullmatch(r"[-+\d.e]+[\s,]+[-+\d.e]+[\s,]+([\d.]+)[\s,]+([\d.]+)", attrs.get("viewBox", "").strip()[:200])

    def side(name, i):
        at = re.fullmatch(r"([\d.]+)\s*([a-z]*|%)", attrs.get(name, "100%").strip()[:40])
        if at and at[2] == "%":
            return float(at[1]) / 100 * float(box[i])
        return float(at[1]) * UNITS[at[2]]

    try:
        size = round(side("width", 1), 2), round(side("height", 2), 2)
    except (TypeError, ValueError, KeyError):
        return None
    return size if min(size) > 0 else None
