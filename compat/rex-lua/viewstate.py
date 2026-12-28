"""what the window shows, from the files it keeps: the tab of each session, focus and zoom, and what was selected"""
import json
import os
import time

import rexhosts
import rexlayout

SELECTED = os.path.join("dactyl", "selection", "copied.json")
# how long the window watches selections after being asked, and how often a script that listens asks again
WATCH, RENEW = 60, 30
# rex leaves a larger text out of the event
MAX_TEXT = 262144
LINES_EVERY = 2


def app_home():
    return os.environ.get("HERDR_APP_HOME") or os.path.expanduser("~/.herdr-app-dactyl")


def read(name):
    try:
        with open(os.path.join(app_home(), name)) as f:
            value = json.load(f)
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def mtime(name):
    try:
        return os.stat(os.path.join(app_home(), name)).st_mtime_ns
    except OSError:
        return None


def tab_state(view, tab):
    found = (view.get("tabs") or {}).get(tab)
    return found if isinstance(found, dict) else {}


def panes(root):
    """pane id -> terminal, in a tab of the layout document"""
    out = {}
    if isinstance(root, dict):
        if rexlayout.terminal_of(root):
            out[root.get("id")] = rexlayout.terminal_of(root)
        for child in root.get("children") or []:
            out.update(panes(child))
    return out


class Shown:
    """one look at the window, for one session view"""

    def __init__(self, host, world):
        self.host, self.world = host, world
        self.status, self.view = host.shown(), read("view.json")
        self._listed = None

    def active(self, raw):
        if self.status.get("space") == raw and self.status.get("tab"):
            return self.status["tab"]
        return (self.view.get("spaces") or {}).get(raw) or self.status.get("tab")

    def listed(self):
        if self._listed is None:
            self._listed = {}
            if self.status:
                for space in self.host.listing().get("spaces") or []:
                    for tab in space.get("tabs") or []:
                        for t in tab.get("terminals") or []:
                            self._listed[t.get("pane")] = t.get("terminal")
        return self._listed

    def terminal(self, window, pane):
        """the block of a window that a pane shows"""
        if not pane:
            return None
        root = (self.world.doc_tabs.get(window["raw"]) or {}).get("root")
        addr = panes(root).get(pane) or self.listed().get(pane)
        return next((b for b in window["blocks"] if b["addr"] == addr), None)

    def focused(self, window):
        state = tab_state(self.view, window["raw"])
        pane = self.status.get("focused_pane") if self.status.get("tab") == window["raw"] else None
        return self.terminal(window, pane or state.get("focused"))

    def zoomed(self, window):
        return self.terminal(window, tab_state(self.view, window["raw"]).get("zoomed"))


class Watch:
    """turns what the window writes into rex's events, while a script listens for them"""

    def __init__(self, host):
        self.host, self.tabs, self.selections = host, None, False
        self.seen, self.view_at, self.asked = None, None, 0
        self.lines, self.looked = None, 0

    def want(self, names):
        short = {n.removeprefix("terminal.").removeprefix("com.superlogical.terminal.") for n in names}
        if short & {"active_window_changed", "session_view_changed"} and self.tabs is None:
            self.view_at = mtime("view.json")
            self.tabs = dict(read("view.json").get("spaces") or {})
        if "block_availability_changed" in short and self.lines is None:
            self.lines = self.line_states() or {}
        if "selection_copied" in short and self.host.window and not self.selections:
            self.selections = True
            # only this user may read what was selected
            folder = os.path.dirname(os.path.join(app_home(), SELECTED))
            os.makedirs(folder, exist_ok=True)
            os.chmod(folder, 0o700)
            self.seen = mtime(SELECTED)

    @property
    def on(self):
        return self.tabs is not None or self.selections or self.lines is not None

    def line_states(self):
        self.looked = time.monotonic()
        try:
            return {h["label"]: rexhosts.availability(h["state"])["state"] for h in rexhosts.listed(self.host.core.call)}
        except self.host.failure:
            return None

    def hosts_moved(self):
        """dactyl-core tells nobody when it loses a machine, so it is asked"""
        now = self.line_states()
        if now is None:
            return
        before, self.lines = self.lines, now
        for label, state in now.items():
            if before.get(label, "available") == state:
                continue
            for addr, t in list(self.host.terms.items()):
                if addr.startswith(label + "/"):
                    self.host.emit("block_availability_changed", {**self.host.block_fields(t), "availability": {"state": state}},
                                   space=self.host.space_of(t))

    def poll(self):
        if self.lines is not None and time.monotonic() - self.looked > LINES_EVERY:
            self.hosts_moved()
        if self.tabs is not None and mtime("view.json") != self.view_at:
            self.view_at = mtime("view.json")
            now = dict(read("view.json").get("spaces") or {})
            for raw, tab in now.items():
                if tab and self.tabs.get(raw) != tab:
                    self.host.emit("active_window_changed", {"window_id": "window:" + tab}, space=raw)
                    self.host.view_changed(raw)
            # the window can be caught writing the file
            self.tabs = now or self.tabs
        if self.selections:
            if not self.asked or time.monotonic() - self.asked > RENEW:
                self.asked = time.monotonic()
                try:
                    self.host.herdr(["do", "dactyl-topbar.watch_selection:%d" % WATCH])
                except self.host.failure:
                    pass
            at = mtime(SELECTED)
            if at != self.seen:
                self.seen = at
                self.selected(read(SELECTED))

    def selected(self, found):
        addr, text = found.get("terminal"), found.get("text")
        if not isinstance(addr, str) or not isinstance(text, str) or not text:
            return
        payload = {"bytes": len(text.encode())}
        if payload["bytes"] > MAX_TEXT:
            payload["id"] = self.host.blobs.keep(addr, text)
        else:
            payload["text"] = text
        self.host.emit("selection_copied", payload, addr, self.host.space_of(self.host.terms.get(addr) or {}))
