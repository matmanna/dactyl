"""run: python3 -B compat/rex-cli/test_blockfile.py"""

import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + "/../rex-lua"]
import blockfile
import blocksvg
import rexlayout

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" %s></svg>'
GRID = {"part": "grid", "id": "g", "states": [{"id": "ok"}], "items": [{"name": "a", "file": "a.png"}]}


def problems(*parts, **more):
    return blockfile.check({"title": "T", "parts": list(parts), **more})[1]


def png(wide, high):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", wide, high)


class Files(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.dir = made.name
        self.env = {**os.environ, "HOME": self.dir, "XDG_CONFIG_HOME": self.dir + "/config", "XDG_STATE_HOME": self.dir + "/state"}

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else json.dumps(data).encode())
        return path

    def rex(self, *args):
        return subprocess.run([sys.executable, "-B", HERE + "/rex", *args], env=self.env, capture_output=True, text=True, timeout=30)

    def test_examples(self):
        for name in sorted(os.listdir(HERE + "/examples")):
            if name.endswith(blockfile.ENDING):
                block, found = blockfile.read(f"{HERE}/examples/{name}")
                self.assertEqual(found, [], name)
                blockfile.pictures(block, HERE + "/examples", None)
                self.assertFalse([e for _, e in blockfile.shown_files(block) if "missing" in e["picture"]], name)

    def test_problems(self):
        for part, said in [
            ({"part": "buton"}, "did you mean 'button'"),
            ({"part": ["x"]}, "'part' has to be one of"),
            ({"part": "text"}, "parts[0]: 'text' is missing"),
            ({"part": "text", "text": "x", "colour": "red"}, "'colour' is not one of its fields"),
            ({"part": "text", "text": 5}, "parts[0].text: has to be text"),
            ({"part": "check", "id": "a b", "label": "x"}, "parts[0].id: has to be a name"),
            ({"part": "button", "label": "x"}, "needs 'mark' or 'send'"),
            ({"part": "button", "label": "x", "send": {"text": "{nope}"}}, "{nope} is not the id"),
            ({"part": "button", "label": "x", "mark": {"in": "g", "as": "ok"}}, "there is no grid with the id 'g'"),
            ({"part": "picture"}, "needs 'file'"),
            ({"part": "bars", "items": [{"label": "a", "value": -1}]}, "0 or more"),
            ({"part": "row", "parts": [GRID]}, "a grid can only be"),
            ({"part": "list", "id": "l", "items": [{"text": "a"}, {"text": "a"}]}, "another item has the id 'a'"),
            ("text", "'part' has to be one of"),
        ]:
            found = problems(part)
            self.assertTrue(any(said in p for p in found), (part, found))
        self.assertTrue(any("has no state 'no'" in p for p in problems(GRID, {"part": "button", "label": "x", "send": {"text": "{g:no}"}})))
        keyed = {"part": "button", "label": "x", "key": "a", "send": {"text": "x"}}
        self.assertEqual(problems(keyed, foot=[keyed]), ["foot[0].key: 'a' is taken by parts[0]"])
        self.assertEqual(problems(GRID, {"part": "button", "label": "x", "mark": {"in": "g", "as": "ok"}}), [])
        deep = {"part": "line"}
        for _ in range(900):
            deep = {"part": "row", "parts": [deep]}
        self.assertTrue(any("is too deep" in p for p in problems(deep)))
        self.assertTrue(any("more than" in p for p in problems(*[{"part": "line"}] * 300)))

    def test_control_characters_go(self):
        block, _ = blockfile.check({"title": "a\x1b[31mb\u202ec", "parts": [{"part": "text", "text": "1\r\n2"}]})
        self.assertEqual((block["title"], block["parts"][0]["text"]), ("a[31mbc", "1\n2"))
        self.assertEqual(blockfile.plain("a\U000e0041\U000e007fb\u200b\u2060\ufeff\u00adc\u3164"), "abc")
        self.assertEqual(blockfile.plain("x" + "\u200d\u200c\ufe0f" * 9 + "y"), "x\u200dy")
        for text in ("\U0001f469\u200d\U0001f4bb", "\u2764\ufe0f\u200d\U0001f525", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", "\u0915\u094d\u200d\u0937", "1\ufe0f\u20e3"):
            self.assertEqual(blockfile.plain(text), text)

    def test_files_that_cannot_be_read(self):
        os.mkfifo(self.dir + "/pipe.block.json")
        for path, said in [
            (self.write("a.block.json", b'{"title": "x",\n  parts: []}'), "line 2, column 3"),
            (self.write("b.block.json", b"\xff\xfe"), "not UTF-8"),
            (self.write("c.block.json", b"[]"), "one object"),
            (self.write("d.block.json", b"[" * 200000), "not JSON"),
            (self.write("e.block.json", b" " * (blockfile.MAX_BYTES + 1)), "larger than 1 MB"),
            (self.dir + "/none.block.json", "no such file"),
            (self.dir + "/pipe.block.json", "not a file"),
            (self.dir, "not"),
        ]:
            block, found = blockfile.read(path)
            self.assertIsNone(block)
            self.assertIn(said, found[0], path)

    def test_pictures(self):
        into = self.dir + "/links"
        os.mkdir(into)
        path = self.write("a.png", png(64, 32))
        first = blockfile.picture(path, into)
        self.assertEqual(first["size"], [64, 32])
        self.assertEqual(os.readlink(f"{into}/{first['src']}"), path)
        self.write("a.png", png(64, 33) + b"more")
        self.assertNotEqual(blockfile.picture(path, into)["src"], first["src"])
        self.assertEqual(blockfile.picture(self.write("s.svg", SVG % b'viewBox="0 0 24 12"'), into)["size"], [24, 12])
        self.assertTrue(blockfile.picture(self.write("h.png", png(4000, 3000)), into)["heavy"])
        for name, data, why in [("big.png", png(20000, 20000), "Too large to show"), ("t.png", b"text", "Not a picture"), ("t.txt", b"text", "Not a picture")]:
            self.assertEqual(blockfile.picture(self.write(name, data), into)["missing"], why)
        self.assertEqual(blockfile.picture(self.dir + "/none.png", into), {"missing": "No such file", "again": True})

    def test_command(self):
        good = self.write("good.block.json", {"title": "Good", "parts": [{**GRID, "items": [{"name": "a", "file": "none.png"}]}]})
        ran = self.rex("block", "check", good)
        self.assertEqual((ran.returncode, ran.stdout.strip()), (0, "1 of its pictures cannot be shown"), ran.stderr)
        bad = self.rex("block", "check", self.write("bad.block.json", {"parts": []}))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("'title' is missing", bad.stderr)
        self.assertEqual(json.loads(self.rex("block", "answers", good).stdout), {"g": {"ok": []}})

    def test_saved_files_are_block_types(self):
        self.write("config/dactyl/blocks/ideas.block.json", {"title": "Ideas", "about": "To tick", "parts": []})
        self.write("config/dactyl/blocks/bad.block.json", b"{")
        found = {t["flavor"]: t for t in json.loads(self.rex("block", "types", "--json").stdout)["block_types"]}
        self.assertEqual((found["dactyl.file.ideas"]["title"], found["dactyl.file.ideas"]["description"]), ("Ideas", "To tick"))
        self.assertIn("unavailable: bad.block.json: line 1", found["dactyl.file.bad"]["state"])

    def test_one_bad_saved_file(self):
        self.write("config/dactyl/blocks/ideas.block.json", {"title": "Ideas", "parts": []})
        self.write("config/dactyl/blocks/half.block.json", b'{"title": "a \\ud800 b", "parts": [{"part": "picture", "file": "x\\ud800.png"}]}')
        self.write("config/dactyl/blocks/odd.block.json", {"title": "Odd", "parts": []})
        real = blockfile.read
        with mock.patch.dict(os.environ, self.env), mock.patch.object(blockfile, "read", lambda p: 1 / 0 if "odd" in p else real(p)):
            found = {t["title"]: t["state"] for t in blockfile.types()}
        self.assertEqual(found, {"Ideas": "available", "a \ufffd b": "available", "odd": "unavailable: odd.block.json: the file could not be read: ZeroDivisionError"})
        ran = self.rex("block", "types")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.rex("block", "check", self.dir + "/config/dactyl/blocks/half.block.json").returncode, 0)

    def test_answers(self):
        with open(HERE + "/../../clients/linux/tools/blockfile-answers.json", encoding="utf-8") as f:
            for case in json.load(f):
                self.assertEqual(blockfile.answers(case["block"], case["kept"]), case["answers"], case["name"])
        path = self.write("a.block.json", {"title": "A", "parts": [{"part": "check", "id": "ok", "label": "Approve", "on": True}]})
        self.assertEqual(json.loads(self.rex("block", "answers", path).stdout), {"ok": True})
        with mock.patch.dict(os.environ, self.env):
            kept = blockfile.answers_file(path)
        for data in (b"{", b"[]", b'{"kept": []}', b"[" * 200000):
            self.write(kept, data)
            ran = self.rex("block", "answers", path)
            self.assertEqual((ran.returncode, ran.stdout), (1, ""))
            self.assertIn("cannot be read", ran.stderr)
        for wrong in (self.dir + "/none.block.json", self.write("bad.block.json", b"{")):
            ran = self.rex("block", "answers", wrong)
            self.assertEqual((ran.returncode, ran.stdout), (1, ""))

    def test_same_file_by_two_names(self):
        path = self.write("dots/two.block.json", {"title": "Two", "parts": []})
        os.makedirs(self.dir + "/config/dactyl")
        os.symlink(self.dir + "/dots", self.dir + "/config/dactyl/blocks")
        with mock.patch.dict(os.environ, self.env):
            self.assertEqual({blockfile.file_of(n) for n in ("dactyl.file.two", path, self.dir + "/config/dactyl/blocks/two.block.json")}, {os.path.realpath(path)})

    def test_words_that_are_wrong(self):
        for data, said in [
            (b'{"title": "a", "title": "b", "parts": []}', "'title' is there twice"),
            (b'{"title": " ", "parts": []}', "title: is empty"),
            ({"title": "a", "parts": [GRID, {"part": "text", "of": "g", "text": "{nmae}"}]}, "{nmae} is not one of {name}"),
            ({"title": "a", "parts": [{"part": "button", "label": "x", "send": {"text": "{id\u00e9e}"}}]}, "is not the id of a part"),
            ({"title": "a", "parts": [{"part": "check", "id": "id\u00e9e", "label": "x"}]}, "has to be a name"),
        ]:
            block, found = blockfile.read(self.write("w.block.json", data))
            self.assertIsNone(block)
            self.assertTrue(any(said in p for p in found), (data, found))
        self.assertEqual(blockfile.check({"title": "a\nb", "parts": []})[0]["title"], "a b")
        many = problems({"part": "list", "id": "l", "items": [{"text": "a"}] * 500})
        self.assertEqual((len(many), many[-1]), (blockfile.MAX_PROBLEMS + 1, "and 449 more"))

    def test_as_much_as_can_be_drawn(self):
        points = [{"label": "n", "value": 1, "points": list(range(60))}]
        long = [{"part": "list", "id": f"l{k}", "items": [{"text": str(i)} for i in range(500)]} for k in range(8)]
        for parts in (long, [{"part": "numbers", "items": points * 200}] * 3, [{"part": "text", "text": "a\n" * 4000}] * 60):
            self.assertTrue(any("too much" in p or "the most" in p for p in problems(*parts)), str(parts)[:80])
        self.assertEqual(problems(*long[:3]), [])

    def test_what_a_picture_takes(self):
        def why(name, data):
            return blockfile.picture(self.write(name, data), None).get("missing")
        for data, said in [
            (SVG % b'width="900000" height="2"', "Too large to show"),
            (b'<!-- <svg width="9" height="9"> -->' + SVG % b'width="900000" height="2"', "Too large to show"),
            (SVG % b"", "Has no width and height"), (b"<svg " * 50000, "Not a picture"), (b"<html/>", "Not a picture"),
            (SVG.replace(b"></svg>", b">" + b"".join(b'<g id="a%d"><use href="#a%d"/><use href="#a%d"/></g>' % (i, i - 1, i - 1) for i in range(1, 40)) + b'<use href="#a39"/></svg>') % b'width="9" height="9"', "Too much to draw"),
            (b'<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG % b'width="9" height="9"', None),
            (b'<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG.replace(b"></svg>", b"><text>&a;</text></svg>") % b'width="9" height="9"', "Uses XML entities"),
            (b'<!DOCTYPE svg [<!ENTITY a "b"><!ENTITY c "&a;&a;">]>' + SVG % b'width="9" height="9"', "Uses XML entities"),
        ]:
            self.assertEqual(why("a.svg", data), said, data[:80])
        for size, found in [(b'width="1in" height="2cm"', [96, 75.59]), (b'width="50%" viewBox="0 0 200 100"', [100, 100]), (b'viewBox="0,0,7,8"', [7, 8])]:
            self.assertEqual(blockfile.picture(self.write("b.svg", SVG % size), None)["size"], found)
        self.assertEqual(why("zero.png", png(0, 5)), "Not a picture")
        frame = b"\x2c" + struct.pack("<HHHHB", 0, 0, 1000, 1000, 0) + b"\x02\x01\x00\x00"
        gif = b"GIF89a" + struct.pack("<HHBBB", 1000, 1000, 0, 0, 0)
        self.assertIsNone(why("still.gif", gif + frame * 2 + b";"))
        self.assertEqual(why("film.gif", gif + frame * 60 + b";"), "Too large to show")
        webp = b"RIFF\0\0\0\0WEBPVP8X" + struct.pack("<I", 10) + b"\x02\0\0\0" + (999).to_bytes(3, "little") * 2
        self.assertIsNone(why("still.webp", webp + b"ANMF\x02\0\0\0xx" * 2))
        self.assertEqual(why("film.webp", webp + b"ANMF\x02\0\0\0xx" * 60), "Too large to show")
        block = {"parts": [{"part": "picture", "file": self.write(f"big{i}.png", png(5000, 4000))} for i in (0, 0, 1, 2, 3)]}
        blockfile.pictures(block, self.dir, None)
        self.assertEqual(["src" in p["picture"] for p in block["parts"]], [True, True, True, False, False])
        films = [{"file": self.write(f"{i}.gif", gif + frame * 20 + b";" * (i + 1))} for i in range(4)]
        block = {"parts": [{"part": "picture", **f} for f in films]}
        blockfile.pictures(block, self.dir, None)
        self.assertEqual(["src" in p["picture"] for p in block["parts"]], [True, True, False, False])
        drawings = [{"name": str(i), "file": self.write(f"g{i}.png", png(2990, 3000) + b"x" * i)} for i in range(20)]
        block = {"parts": [{"part": "grid", "items": [dict(d) for d in drawings]}, {"part": "grid", "items": [dict(d) for d in drawings[:3]]}]}
        blockfile.pictures(block, self.dir, None)
        self.assertEqual([sum("src" in i["picture"] for i in p["items"]) for p in block["parts"]], [16, 3])

    def drawn(self, body, wide=800, high=600):
        size = b'width="%d" height="%d"' % (wide, high)
        return blockfile.picture(self.write("l.svg", (SVG % size).replace(b"></svg>", b">" + body.encode() + b"</svg>")), None)

    def test_a_large_drawing_is_drawn_smaller(self):
        into = os.path.join(self.dir, "pictures")
        os.mkdir(into)
        for top, view in ((b"width = '6000'\n height=\"4000\" stroke-width='3'", [0, 0, 6000, 4000]), (b'height="40in" viewBox="1 2 60 40" width="60in" preserveAspectRatio="none"', [1, 2, 60, 40])):
            path = self.write("big.svg", b'<?xml version="1.0"?><!-- <svg width="9"> -->\n' + (SVG % top).replace(b"></svg>", b"><path d='M0 0H9V9z'/></svg>"))
            found = blockfile.picture(path, into)
            self.assertEqual(found["size"], [6000, 4000] if view[0] == 0 else [5760, 3840])
            with open(os.path.join(into, found["src"]), "rb") as f:
                top, _, _, _ = blocksvg.parse(f.read())
            self.assertEqual((blocksvg.numbers(top.attrs["viewBox"]), [k.kind for k in top.kids], "stroke-width" in top.attrs or "preserveAspectRatio" in top.attrs), (view, ["path"], True))
            self.assertEqual((float(top.attrs["width"]), float(top.attrs["height"])), (1224.74, 816.497))
        small = blockfile.picture(self.write("small.svg", SVG % b'width="60" height="40"'), into)
        self.assertTrue(os.path.islink(os.path.join(into, small["src"])))
        os.utime(os.path.join(into, found["src"]), (1, 1))
        blockfile.trim(into)
        self.assertEqual([found["src"] in os.listdir(into), small["src"] in os.listdir(into)], [False, True])

    def test_a_drawing_that_takes_much_memory_is_drawn_smaller(self):
        steps = "".join(f'<feGaussianBlur stdDeviation="9" result="r{i}"/>' for i in range(6))
        found = self.drawn(f'<filter id="f">{steps}</filter><g filter="url(#f)"><rect width="1000" height="1000"/></g>', 1000, 1000)
        self.assertNotIn("missing", found)
        self.assertEqual(found["pixels"], 2_000_000)

    def test_many_drawings_share_the_room(self):
        for i in range(100):
            self.write(f"i{i}.svg", SVG % b'width="1024" height="1024"')
        into = os.path.join(self.dir, "shared")
        for many, wide in ((1, 1000), (100, 176.777)):
            grid = {"part": "grid", "id": "g", "items": [{"name": str(i), "file": f"i{i}.svg"} for i in range(many)]}
            block, _ = blockfile.check({"title": "T", "parts": [grid]})
            blockfile.pictures(block, self.dir, into)
            found = [item["picture"] for item in block["parts"][0]["items"]]
            self.assertEqual([p for p in found if "missing" in p], [])
            with open(os.path.join(into, found[0]["src"]), "rb") as f:
                self.assertEqual(float(blocksvg.parse(f.read())[0].attrs["width"]), wide)

    def test_ordinary_drawings(self):
        bars = "".join(f'<rect class="bar" x="{i * 7}" y="{i * 3 % 400}" width="5" height="{600 - i * 3 % 400}" opacity=".8"/>' for i in range(100))
        line = "M0 300L" + " ".join(f"{i / 3:.1f} {300 + i * 37 % 211}" for i in range(2000))
        clip = '<defs><clipPath id="c"><rect width="100%" height="100%"/></clipPath></defs>'
        shadow = '<filter id="f" x="-4" y="-2" width="208" height="108" filterUnits="userSpaceOnUse"><feFlood/><feColorMatrix/><feOffset dy="4"/><feGaussianBlur stdDeviation="2"/><feBlend/></filter><g filter="url(#f)"><rect width="200" height="100"/></g>'
        nodes = "".join(f'<g class="node" transform="translate({i % 20 * 40}, {i // 20 * 30})"><rect width="30" height="20" rx="4"/><text class="label" x="4" y="12">node {i}</text><path marker-end="url(#a)" d="M30 10h10"/></g>' for i in range(300))
        for name, body, size in [
            ("bars", bars, ()), ("style sheet", "<style>.bar{fill:#08f;opacity:.9}</style>" + bars, ()), ("page clip", clip + f'<g clip-path="url(#c)">{bars}{shadow}</g>', (1440, 1024)),
            ("clipped lines", clip + f'<path clip-path="url(#c)" fill="none" stroke="#08f" d="M9 9L90 50L400 90L640 20"/>' * 100, (640, 480)), ("series", f'<path fill="none" stroke="#08f" stroke-width="2" d="{line}"/>' * 4, ()),
            ("dashes", f'<path fill="none" stroke="#08f" stroke-dasharray="4 2" d="{line}"/>', ()), ("nodes", '<marker id="a" viewBox="0 0 9 9"><path d="M0 0L9 4L0 9z"/></marker>' + nodes, (1000, 700)),
            ("shadows", shadow * 5, (1200, 800)), ("exported", '<style>.a{clip-path:url(#c);fill:url("#g")}</style><linearGradient id="g"><stop/></linearGradient>' + clip + '<g class="a"><path d="M0 0H90V90z"/></g>', ()),
            ("nothing but names", '<g style="opacity: 1;filter: none;mask:none;marker:none" filter="none">' * 30 + "</g>" * 30, ()), ("large", '<rect width="100%" height="100%"/>', (3840, 2160)),
            ("parts that are not drawn", '<metadata><x:RDF xmlns:x="x"><x:image/></x:RDF><image href="a"/></metadata><title>a</title>' + bars, ()),
        ]:
            self.assertNotIn("missing", self.drawn(body, *size), name)

    def test_what_a_drawing_may_contain(self):
        much, full = "Too much to draw", '<rect width="100%" height="100%"/>'
        many = "M0 0L" + " ".join(f"{i * 7919 % 800} {i * 104729 % 600}" for i in range(20000))
        for body, said in [
            ('<svg viewBox="0 0 800 600">' * 60 + full + "</svg>" * 60, much), (f'<g opacity=".5">{full}' * 90 + "</g>" * 90, much), (full * 900, much), (f'<path d="{many}"/>', much),
            (f'<style>.a .b{{opacity:.5}}</style><g class="a">' + f'<g class="b">{full}' * 90 + "</g>" * 90 + "</g>", much), (f'<defs><g id="a">{full * 30}</g></defs>' + '<use href="#a"/>' * 30, much),
            (f"<text>{'abcdefgh' * 20000}</text>", much), (f'<defs><text id="a">{"abcdefgh" * 200}</text></defs>' + '<use href="#a"/>' * 200, much), ('<path stroke="red" stroke-dasharray=".001" d="M0 9H800"/>', much),
            ('<path fill="url(#p)"/><pattern id="p"/>', "Uses <pattern>"), ("<filter><feTurbulence/></filter>", "Uses <feTurbulence>"), ('<image href="a.png"/>', "Holds another picture"),
            ("<style>.a{fill:u\\72l(#m)}</style>", "Its style sheet cannot be read"), ("<style>.a{fill:red</style>", "Its style sheet cannot be read"),
        ]:
            self.assertEqual(self.drawn(body).get("missing"), said, body[:80])

    def test_drawings_together(self):
        one = b'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1000">' + b'<rect width="1000" height="1000" opacity=".5"/>' * 99 + b"</svg>"
        block = {"parts": [{"part": "picture", "file": self.write(f"{i}.svg", one + b"\n" * i)} for i in range(9)]}
        blockfile.pictures(block, self.dir, None)
        found = [p["picture"] for p in block["parts"]]
        self.assertEqual(found[0]["slow"], 1)
        self.assertEqual({p.get("missing") for p in found}, {None, "Too much to draw with the others"})
        self.assertNotIn("slow", self.drawn("<rect/>"))
        layers = (SVG % b'width="1000" height="1000"').replace(b"></svg>", b">" + b'<g opacity=".9">' * 25 + b'<rect width="1000" height="1000"/>' + b"</g>" * 25 + b"</svg>")
        block = {"parts": [{"part": "picture", "file": self.write(f"l{i}.svg", layers + b"\n" * i)} for i in range(9)]}
        blockfile.pictures(block, self.dir, None)
        self.assertEqual({p["picture"].get("missing") for p in block["parts"]}, {None, "Too much to draw with the others"})

    def test_a_picture_that_is_cut_off(self):
        whole = b"GIF89a" + struct.pack("<HHBBB", 9, 9, 0x80, 0, 0) + b"\0" * 6 + b"\x2c" + struct.pack("<HHHHB", 0, 0, 9, 9, 0) + b"\x02\x02\x4c\x01\x00;"
        webp = b"RIFF\0\0\0\0WEBPVP8X" + struct.pack("<I", 10) + b"\x02\0\0\0" + (9).to_bytes(3, "little") * 2 + b"ANMF\x02\0\0\0xx" * 2
        for name, data in (("a.gif", whole), ("a.webp", webp), ("a.png", png(9, 9)), ("a.svg", SVG % b'width="9" height="9"')):
            self.assertNotIn("missing", blockfile.picture(self.write(name, data), None))
            for end in range(len(data)):
                found = blockfile.picture(self.write(name, data[:end]), None)
                self.assertTrue("size" in found or found.get("again"), (name, end, found))
        path = self.write("a.block.json", {"title": "A", "parts": [{"part": "picture", "file": "t.gif"}]})
        self.write("t.gif", whole[:10])
        ran = self.rex("block", "check", path)
        self.assertEqual((ran.returncode, ran.stdout.strip()), (0, "1 of its pictures cannot be shown"), ran.stderr)

    def test_two_open_files_of_one_name(self):
        def tab(name, *files):
            return {"id": name, "root": {"children": [{"id": f"{name}{i}", "content": {"mod": blockfile.MOD, "props": {"file": f}}} for i, f in enumerate(files)]}}
        tabs = [tab("a", "/x/review.block.json"), tab("b", "/y/review.block.json"), tab("c", "/z/review.block.json"), tab("d", "/z/one.block.json"), tab("e")]
        world = mock.Mock(doc_tabs={t["id"]: t for t in tabs}, doc_spaces={"s": {"tabs": tabs[:2]}, "o": {"tabs": [tabs[2], tabs[4]]}, "r": {"tabs": [tabs[3]]}})

        class Fail(Exception):
            def __init__(self, _code, text):
                super().__init__(text)

        def near(name, here):
            cli = mock.Mock(env_block=lambda *_: here and {"window": {"raw": here}}, Fail=Fail, shown=str)
            return blockfile.named_pane(cli, mock.Mock(world=world), name)
        self.assertEqual([near("review", t) for t in ("a", "b", "c", "e")], ["a0", "b0", "c0", "c0"])
        self.assertEqual((near("one", "a"), near("one", None), near("none", "a"), near("/y/review.block.json", "a"), near("c0", "a")), ("d0", "d0", None, "b0", "c0"))
        for here in ("d", None):
            with self.assertRaises(Fail) as failed:
                near("review", here)
            self.assertTrue(all(p in str(failed.exception) for p in ("a0", "b0", "c0", "/y/review.block.json")))

    def test_answers_that_cannot_be_saved(self):
        good = self.write("good.block.json", {"title": "Good", "parts": []})
        self.write("full", b"")
        self.env["XDG_STATE_HOME"] = self.dir + "/full"
        for more in ((), ("--json",)):
            ran = self.rex("block", "check", good, *more)
            self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIs(json.loads(ran.stdout)["saves"], False)
        with mock.patch.dict(os.environ, self.env), blockfile.alone(good):
            pass

    def test_answers_longer_than_the_window_reads(self):
        path = self.write("a.block.json", {"title": "T", "parts": []})
        with mock.patch.dict(os.environ, self.env):
            os.makedirs(os.path.dirname(blockfile.answers_file(path)))
            for size, fits in ((blockfile.MAX_BYTES - 40, True), (blockfile.MAX_BYTES + 1, False)):
                with open(blockfile.answers_file(path), "w", encoding="utf-8") as f:
                    json.dump({"kept": {"text": {"n": "x" * size}}}, f)
                if fits:
                    self.assertEqual(len(blockfile.kept_in(path)["text"]["n"]), size)
                else:
                    self.assertRaises(ValueError, blockfile.kept_in, path)

    def test_links_to_pictures(self):
        into = self.dir + "/x/dactyl/pictures"
        os.makedirs(into)
        old, kept = self.write("old.png", png(4, 4)), self.write("kept.png", png(4, 4))
        names = [blockfile.picture(p, into)["src"] for p in (old, kept)]
        self.write("old.png", png(4, 5) + b"more")
        os.symlink(old, into + "/mine.png")
        blockfile.trim(into)
        self.assertEqual(len(os.listdir(into)), 3, "a link that may be on screen stays")
        for name in os.listdir(into):
            os.utime(f"{into}/{name}", (1, 1), follow_symlinks=False)
        blockfile.trim(into)
        self.assertEqual(sorted(os.listdir(into)), sorted([names[1], "mine.png"]))
        good = self.write("p.block.json", {"title": "P", "parts": []})
        self.assertEqual(self.rex("block", "check", good, "--pictures", self.dir).returncode, 2)

    def test_names_on_the_command_line(self):
        self.write("m.json", {"title": "M", "parts": []})
        for name, said in [("m.json", "write ./m.json"), ("dactyl.file.nope", "there is no nope.block.json")]:
            with mock.patch.dict(os.environ, self.env):
                self.assertIn(said, blockfile.misnamed(name))
        self.assertIsNone(blockfile.misnamed("browser"))

    def test_open(self):
        """two at once end in one pane, and the focus stays where it is unless asked for"""
        path = self.write("one.block.json", {"title": "One", "parts": []})
        window = {"focused": "agent", "panes": {}, "ran": []}

        class Ctx:
            machine, world = None, None
            _world = None

            def app_status(self):
                return {"focused_pane": window["focused"]}

            def app_pane(self, _block):
                return "agent"

            def app_do(self, name, args):
                if name == "pane.rename" and not window.setdefault("late", []):
                    window["late"].append(name)
                    raise Fail(1, "no such pane")
                window["ran"].append(name)
                if name == "pane.focus":
                    window["focused"] = args["pane"]
                if name == "pane.split":
                    window["panes"]["split"] = args["props"]["file"]
                    window["focused"] = "split"
                    return {"pane": "split"}

            def relayout(self, change):
                if window.get("closed"):
                    raise Fail(1, "no")
                change(window["doc"])
                time.sleep(0.2)
                window["panes"] = {n["id"]: n["content"]["props"]["file"] for n in window["doc"]["spaces"][0]["tabs"][0]["root"]["children"][1:]}

        class Fail(Exception):
            pass

        window["doc"] = {"spaces": [{"id": "s", "tabs": [{"id": "t", "root": {"id": "r", "type": "row", "children": [{"id": "agent", "type": "block", "content": {"terminal": "t1"}}]}}]}]}
        cli = mock.Mock(pick_block=lambda *_: {"addr": "t1"}, rexlayout=rexlayout, Fail=Fail, emit=lambda *_: None, emit_json=lambda *_: None, shown=str)
        seen = mock.patch.object(blockfile, "on_screen", lambda _: [{"pane": p, "file": f} for p, f in window["panes"].items()])
        with mock.patch.dict(os.environ, self.env), seen:
            ran = [threading.Thread(target=blockfile.open_file, args=(cli, Ctx(), {}, path)) for _ in range(3)]
            for t in ran:
                t.start()
            for t in ran:
                t.join()
            pane = list(window["panes"])[0]
            self.assertEqual((len(window["panes"]), window["focused"], window["ran"]), (1, "agent", ["pane.rename"]))
            blockfile.open_file(cli, Ctx(), {"focus": True}, path)
            self.assertEqual((list(window["panes"]), window["focused"]), ([pane], pane))
            window.update(panes={}, focused="agent", closed=True)
            blockfile.open_file(cli, Ctx(), {}, path)
            self.assertEqual((list(window["panes"]), window["focused"]), (["split"], "agent"))
            said = []
            cli.emit = said.append
            with mock.patch.object(Ctx, "app_status", lambda _: None):
                blockfile.open_file(cli, Ctx(), {}, path)
            blockfile.open_file(cli, Ctx(), {}, path)
            self.assertEqual(said, ["already open: One, and shows when the window starts", "already open: One"])


if __name__ == "__main__":
    unittest.main()
