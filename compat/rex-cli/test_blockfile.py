"""run: python3 -B compat/rex-cli/test_blockfile.py"""

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import blockfile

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
        self.assertEqual(blockfile.picture(self.write("s.svg", b'<svg xmlns="x" viewBox="0 0 24 12">'), into)["size"], [24, 12])
        self.assertTrue(blockfile.picture(self.write("h.png", png(4000, 3000)), into)["heavy"])
        for name, data, why in [("big.png", png(20000, 20000), "Too large to show"), ("t.png", b"text", "Not a picture"), ("t.txt", b"text", "Not a picture")]:
            self.assertEqual(blockfile.picture(self.write(name, data), into), {"missing": why})
        self.assertEqual(blockfile.picture(self.dir + "/none.png", into), {"missing": "No such file"})

    def test_command(self):
        good = self.write("good.block.json", {"title": "Good", "parts": [{**GRID, "items": [{"name": "a", "file": "none.png"}]}]})
        ran = self.rex("block", "check", good)
        self.assertEqual((ran.returncode, ran.stdout.strip()), (0, "1 of its pictures cannot be shown"), ran.stderr)
        bad = self.rex("block", "check", self.write("bad.block.json", {"parts": []}))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("'title' is missing", bad.stderr)
        self.assertEqual(json.loads(self.rex("block", "answers", good).stdout), {})

    def test_saved_files_are_block_types(self):
        self.write("config/dactyl/blocks/ideas.block.json", {"title": "Ideas", "about": "To tick", "parts": []})
        self.write("config/dactyl/blocks/bad.block.json", b"{")
        found = {t["flavor"]: t for t in json.loads(self.rex("block", "types", "--json").stdout)["block_types"]}
        self.assertEqual((found["dactyl.file.ideas"]["title"], found["dactyl.file.ideas"]["description"]), ("Ideas", "To tick"))
        self.assertIn("line 1", found["dactyl.file.bad"]["description"])


if __name__ == "__main__":
    unittest.main()
