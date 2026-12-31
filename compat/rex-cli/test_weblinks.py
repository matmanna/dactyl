"""where links go for each links.json, with the panes and the opener replaced. run: python3 -B compat/rex-cli/test_weblinks.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
loader = importlib.machinery.SourceFileLoader("rexcli", os.path.join(HERE, "rex"))
rex = importlib.util.module_from_spec(importlib.util.spec_from_loader("rexcli", loader))
loader.exec_module(rex)
weblinks = rex.weblinks

BUILT_IN = "dev.dactyl.browser"
CHOICES = [{"value": BUILT_IN}, {"value": "outside"}]
LOCAL = ["http://localhost", "https://LOCALHOST:5173/a", "http://app.localhost:3000", "http://localhost.:80", "http://127.0.0.1:8080",
         "http://127.8.9.10", "http://[::1]:3000/x", "http://0.0.0.0:4321", "http://[::]:8000"]
ELSEWHERE = ["https://a.dev", "http://192.168.1.5:3000", "http://10.0.0.2", "http://172.16.0.1", "http://[fe80::1]", "http://[fd00::1]:3000",
             "http://localhost.a.dev", "http://127.0.0.1.a.dev", "http://localhost@a.dev", "http://a.dev/localhost", "http://a.dev\\@localhost/",
             "http://a.dev#@localhost", "http://notlocalhost", "http://128.0.0.1", "http://box.local", "http://"]


class Ctx:
    machine = None

    def __init__(self, home, window=True):
        self.home, self.window = home, window

    def app_home(self):
        return self.home

    def app_status(self):
        return {"ok": True} if self.window else None

    def call(self, method, params):
        return {"terminals": [{"address": "t2"}]}


class Links(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = temp.name
        os.makedirs(os.path.join(self.home, "dactyl"))
        self.file = os.path.join(self.home, "dactyl", "links.json")
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.home, "HOME": self.home})
        env.start()
        self.addCleanup(env.stop)
        self.outside = []
        for name, stand_in in (("open_outside", lambda url: self.outside.append(url) or True), ("sockets", lambda: {7: "x"} if self.pane else {})):
            patch = mock.patch.object(weblinks, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.pane = False

    def write(self, asked=None, switch=None):
        for name, value in ((self.file, asked), (os.path.join(self.home, "shared.json"), None if switch is None else {"dactyl.links.pane": switch})):
            if value is not None:
                with open(name, "w") as f:
                    json.dump(value, f)
            elif os.path.exists(name):
                os.unlink(name)

    def now(self):
        return weblinks.settings(self.home)

    def put(self, key, text):
        weblinks.put(key, text, CHOICES, self.home)

    def saved(self):
        with open(self.file) as f:
            return json.load(f)

    def click(self, url, pane=False):
        """what the window is told: outside, taken by the pane that is open, or pane for a new one"""
        self.pane = pane
        with mock.patch.object(rex, "hand_page", lambda recs, value, url: "t2"):
            return rex.link_for_window(Ctx(self.home), url, ["t1", "t2"])["open"]

    def command(self, url, pane=False, window=True, **opts):
        """the same for dactyl open"""
        self.pane, self.outside[:], started = pane, [], []
        with mock.patch.object(rex, "hand_page", lambda recs, value, url: "t2" if pane else None), \
                mock.patch.object(rex, "pick_block", lambda *a: {"id": "block:t1", "window": {"blocks": []}}), mock.patch.object(rex, "near", lambda *a: []), \
                mock.patch.object(rex, "cmd_split", lambda *a: started.append(a)), contextlib.redirect_stdout(io.StringIO()):
            rex.cmd_open(Ctx(self.home, window), opts, [url], None)
        self.assertLessEqual(len(self.outside) + len(started), 1)
        return "outside" if self.outside else "pane" if started else "taken"

    def test_every_choice(self):
        sites = {"pane": ["docs.dev"], "outside": ["accounts.dev", "sso.docs.dev"]}
        # the links that may use a pane, of: this computer, a listed site, one listed for outside, any other
        may = {"none": "", "localhost": "l", "listed": "ls", "all": "lso", "only-listed": "s"}
        urls = {"l": "http://localhost:3000", "s": "https://docs.dev/x", "a": "https://sso.docs.dev/x", "o": "https://a.dev"}
        for mode, letters in may.items():
            for new in (True, False):
                self.write({"click": mode, "new": new, **sites})
                for kind, url in urls.items():
                    for pane in (True, False):
                        want = "outside" if kind not in letters or not (pane or new) else "taken" if pane else "pane"
                        with self.subTest(click=mode, new=new, url=url, pane=pane):
                            self.assertEqual(self.click(url, pane), want)
                            self.assertEqual(self.command(url, pane, as_click=True), want)

    def test_nothing_set(self):
        self.write()
        for url in LOCAL:
            self.assertEqual((url, self.click(url), self.click(url, True)), (url, "pane", "taken"))
        for url in ELSEWHERE:
            self.assertEqual((url, self.click(url), self.click(url, True)), (url, "outside", "outside"))
        self.assertEqual(self.click("mailto:a@localhost"), "outside")
        self.write({"open": "sh -c {url}", "click": "all"})
        self.assertEqual(self.click("mailto:a@localhost"), "outside")

    def test_no_window(self):
        self.write({"click": "all"})
        self.assertEqual(self.command("http://localhost", window=False), "outside")
        self.assertEqual(self.command("http://localhost", window=False, as_click=True), "outside")

    def test_a_command_is_a_request(self):
        for asked in ({}, {"click": "none"}, {"click": "localhost", "new": False}, {"outside": ["b.dev"]}):
            self.write(asked)
            self.assertEqual((self.command("https://a.dev"), self.command("https://a.dev", True)), ("pane", "taken"), asked)
        self.assertEqual(self.command("https://b.dev"), "outside")
        self.write({"open": "outside"})
        self.assertEqual(self.command("https://a.dev"), "outside")

    def test_what_a_person_set_before(self):
        table = [
            # links.json, the older switch, the choice it means, then a click on localhost, a.dev, b.dev
            ({}, None, "localhost", "pane outside outside"),
            ({}, True, "localhost", "pane outside outside"),
            ({}, False, "none", "outside outside outside"),
            ({"open": "outside"}, None, "none", "outside outside outside"),
            ({"open": BUILT_IN}, None, "all", "pane pane pane"),
            ({"open": BUILT_IN}, False, "all", "pane pane pane"),
            ({"open": "sh -c {url}"}, None, "all", "pane pane pane"),
            ({"open": BUILT_IN, "outside": ["a.dev"]}, None, "all", "pane outside pane"),
            ({"open": BUILT_IN, "outside": ["localhost", "*.a.dev"]}, None, "all", "outside pane pane"),
            ({"open": "outside", "pane": ["a.dev"]}, None, "only-listed", "outside pane outside"),
            ({"open": "outside", "pane": ["localhost"]}, None, "only-listed", "pane outside outside"),
            ({"pane": ["a.dev"]}, False, "only-listed", "outside pane outside"),
            ({"pane": ["a.dev"]}, None, "listed", "pane pane outside"),
            ({"outside": ["a.dev"]}, None, "all", "pane outside pane"),
            ({"outside": ["localhost"]}, None, "all", "outside pane pane"),
            ({"outside": ["*"]}, None, "all", "outside outside outside"),
        ]
        for asked, switch, choice, goes in table:
            with self.subTest(asked=asked, switch=switch):
                self.write(asked, switch)
                self.assertEqual((self.now()["click"], self.now()["new"]), (choice, True))
                self.assertEqual(" ".join(self.click(u) for u in ("http://localhost:3000", "https://a.dev", "https://b.dev")), goes)
                if asked or switch is False:
                    # a change to another key leaves what it means
                    self.put("new", "off")
                    self.assertEqual(self.now()["click"], choice)
                    self.put("outside", "c.dev")
                    self.assertEqual((self.now()["click"], self.now()["new"]), (choice, False))

    def test_local_subdomains_follow_a_rule_for_localhost(self):
        self.write({"outside": ["localhost"]})
        self.assertEqual((self.click("http://app.localhost"), self.click("http://127.0.0.1")), ("outside", "pane"))

    def test_a_first_list_leaves_the_rule(self):
        self.write()
        self.put("outside", "a.dev")
        self.assertEqual((self.now()["click"], self.click("https://b.dev")), ("localhost", "outside"))
        self.write({"outside": ["a.dev"]})
        self.put("outside", "")
        self.assertEqual((self.now()["click"], self.click("https://a.dev")), ("all", "pane"))

    def test_put(self):
        self.write()
        self.put("open", "sh -c {url}")
        self.assertEqual((self.now()["click"], self.now()["open"]), ("localhost", "sh -c {url}"))
        self.put("pane", "a.dev")
        self.assertEqual((self.now()["click"], self.now()["pane"]), ("listed", ["a.dev"]))
        self.put("pane", "")
        self.assertEqual(self.now()["click"], "listed")
        self.put("click", "none")
        self.put("pane", "a.dev")
        self.assertEqual(self.now()["click"], "only-listed")
        self.put("pane", "")
        self.assertEqual(self.now()["click"], "none")
        self.put("pane", "a.dev")
        self.put("click", "localhost")
        self.assertEqual(self.click("https://a.dev"), "outside")
        self.put("open", "outside")
        self.assertEqual((self.now()["click"], self.click("https://a.dev"), self.command("https://b.dev")), ("none", "outside", "outside"))
        self.put("click", "all")
        self.assertEqual((self.now()["open"], self.click("https://b.dev"), self.command("https://b.dev")), (BUILT_IN, "pane", "pane"))
        for key, text in (("click", "some"), ("click", ""), ("new", "maybe"), ("pane", "https://a.dev"), ("open", "no-such-program")):
            before = self.saved()
            self.assertRaises(ValueError, self.put, key, text)
            self.assertEqual(self.saved(), before)

    def test_the_older_switch_off(self):
        self.write(switch=False)
        self.put("click", "none")
        self.assertEqual((self.command("https://a.dev"), self.click("http://localhost")), ("outside", "outside"))
        self.put("click", "localhost")
        self.assertEqual((self.command("https://a.dev"), self.click("http://localhost")), ("pane", "pane"))
        self.write({"click": "localhost"}, switch=False)
        self.assertEqual((self.command("https://a.dev"), self.click("http://localhost")), ("pane", "pane"))
        self.write(switch=False)
        self.put("open", "sh -c {url}")
        self.assertEqual((self.now()["click"], self.now()["open"]), ("none", "sh -c {url}"))

    def test_a_programs_link_stays_in_its_tab(self):
        def block(name, tab):
            return {"id": "block:" + name, "addr": name, "rec": {"address": name, "cwd": "/work"}, "session": None, "window": tab, "live": True}

        tab, other = {}, {}
        own, page = block("t1", tab), block("t2", other)
        tab["blocks"], other["blocks"] = [own], [page]
        self.pane = True
        for as_click, new, want in ((True, True, "pane"), (True, False, "outside"), (False, True, "taken")):
            self.outside[:], started = [], []
            self.write({"click": "all", "new": new})
            ctx = Ctx(self.home)
            ctx.world = mock.Mock(visible_blocks=lambda: [own, page])
            with mock.patch.object(rex, "pick_block", lambda *a: own), mock.patch.object(rex, "cmd_split", lambda *a: started.append(a)), \
                    mock.patch.object(rex, "hand_page", lambda recs, value, url: next((r["address"] for r in recs if r["address"] == "t2"), None)), \
                    contextlib.redirect_stdout(io.StringIO()):
                rex.cmd_open(ctx, {"as_click": as_click}, ["https://a.dev"], None)
            self.assertEqual("outside" if self.outside else "pane" if started else "taken", want, (as_click, new))

    def test_a_terminal_in_no_window(self):
        self.write({"click": "all"})
        with mock.patch.object(rex, "pick_block", lambda *a: {"id": "block:t1", "window": None}):
            for opts in ({}, {"as_click": True}):
                self.outside[:] = []
                rex.cmd_open(Ctx(self.home), opts, ["https://a.dev"], None)
                self.assertEqual(self.outside, ["https://a.dev"])

    def test_rex_open_is_a_click(self):
        asked = []
        with mock.patch.object(sys, "argv", ["/x/rex-open"]), mock.patch.object(rex, "route", lambda argv: asked.append(argv) or (None, [])), \
                mock.patch.object(rex, "cmd_help", lambda *a: None):
            rex.main(["https://a.dev"])
        self.assertEqual(asked, [["open", "--as-click", "https://a.dev"]])
        with open(os.path.join(HERE, "..", "herdr-app", "rex-open")) as f:
            self.assertIn('dactyl" open --as-click "$@"', f.read())

    def test_wrong_parts(self):
        self.write({"click": ["all"], "new": "off", "open": 3})
        now = self.now()
        self.assertEqual((now["click"], now["new"], now["open"], len(now["problems"])), ("localhost", True, BUILT_IN, 3))
        with open(self.file, "w") as f:
            f.write("{")
        self.assertEqual((self.now()["click"], len(self.now()["problems"])), ("localhost", 1))


unittest.main()
