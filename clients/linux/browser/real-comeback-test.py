#!/usr/bin/env python3
"""dactyl-browser on a throwaway dactyl-core that loses its programs, as in a reboot: the tabs are there again
needs dcore on PATH. exits 0 with "skipped" when no chromium is installed
"""
import glob
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import chrome  # noqa: E402

BROWSER = os.path.join(HERE, "dactyl-browser")
if not chrome.find():
    print("skipped: no chromium")
    sys.exit(0)
CORE = shutil.which("dcore") or sys.exit("needs dcore on PATH")
D = os.path.realpath(tempfile.mkdtemp(prefix="bc-"))
ENV = {
    "HOME": D + "/home", "PATH": os.path.dirname(CORE) + ":" + os.environ["PATH"], "TERM": "xterm-256color", "SHELL": "/bin/sh", "LANG": "C.UTF-8",
    "XDG_CONFIG_HOME": D + "/config", "XDG_STATE_HOME": D + "/state", "XDG_DATA_HOME": D + "/data", "XDG_CACHE_HOME": D + "/cache",
    "XDG_RUNTIME_DIR": D + "/r", "TMPDIR": D + "/tmp", "DC_SESSION": "browserback", "DACTYL_BROWSER_CHROME": chrome.find(),
}
asked = []


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<title>page {self.path[1:4]}</title>".encode())

    def log_message(self, *args):
        pass


def core(*argv):
    return subprocess.run([CORE, *argv], env=ENV, cwd=D, capture_output=True, text=True, timeout=60).stdout


def until(test, seconds=30):
    end = time.monotonic() + seconds
    while not test():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def shows(name, *wanted, seconds=30):
    return until(lambda: all(w in core("read", name) for w in wanted), seconds)


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, "" if ok else str(detail)[-900:])
    if not ok:
        sys.exit(1)


def running():
    return {int(re.findall(r"\d+", os.path.basename(p))[0]) for p in glob.glob(D + "/r/dactyl-browser/*.sock")}


def start(name, *argv):
    before = running()
    core("run", "--bg", "--keep", "--no-parent", "--name", name, "--", *argv)
    until(lambda: running() - before)
    return max(running() - before, default=0)


def tab(pid, url):
    subprocess.run([BROWSER, "open", "--to", str(pid), url], env=ENV, timeout=20)


def restart():
    core("server", "stop")
    asked.clear()
    core("server", "start")


def main():
    for name in ("home", "config", "state", "data", "cache", "r", "tmp"):
        os.mkdir(D + "/" + name, 0o700)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_port}"
    in_shell = ["/bin/sh", "-c", '"$@"; exec sh', "sh", BROWSER]
    try:
        pid = start("tabs", *in_shell, f"{site}/one?room=12")
        check("a page is open", shows("tabs", "/one?room=12"), core("read", "tabs"))
        for page in ("two?access_token=hunter2&a=1", "six"):
            tab(pid, f"{site}/{page}")
            check("and another tab", shows("tabs", "page " + page[:3]), core("read", "tabs"))
        core("keys", "tabs", "alt+pageup")
        check("the one in the middle is in front", shows("tabs", "page one", "page two", "page six", "/two"), core("read", "tabs"))
        start("alone", BROWSER, f"{site}/ten")
        check("a second browser", shows("alone", "/ten"), core("read", "alone"))
        # run by hand in a shell, and closed again
        core("run", "--bg", "--keep", "--no-parent", "--name", "shell", "--", "/bin/sh")
        before = running()
        core("send", "shell", f"{BROWSER} {site}/sun", "--force")
        check("a browser in a shell", until(lambda: "/sun" in asked and any("/sun" in argv[-1] for argv in resumes())), (asked, resumes()))
        core("keys", "shell", "ctrl+q")
        check("closed, it leaves nothing to start again", until(lambda: running() == before and not any("/sun" in argv[-1] for argv in resumes())), resumes())
        tabs = [BROWSER, "resume", "--pane", "2", f"{site}/one?room=12", f"{site}/two", f"{site}/six"]
        check("the tabs are saved without what signs in", until(lambda: sorted(resumes()) == sorted([tabs, [BROWSER, "resume", "--spare", "1", f"{site}/ten"]])), resumes())

        restart()
        check("the tabs are back", shows("tabs", "page two", "/two"), core("read", "tabs"))
        check("a browser that was the pane's own program is back", shows("alone", "/ten"), core("read", "alone"))
        time.sleep(1)
        check("only the pages in front were loaded, without the token", sorted(p for p in asked if "icon" not in p) == ["/ten", "/two"], asked)
        core("keys", "tabs", "alt+pageup")
        check("the first tab loads when it is shown", shows("tabs", "page one", "/one?room=12") and "/one?room=12" in asked, (asked, core("read", "tabs")))
        core("keys", "tabs", "alt+pagedown")
        core("keys", "tabs", "alt+pagedown")
        check("and so does the last", shows("tabs", "page six", "/six") and "/six" in asked, (asked, core("read", "tabs")))
        core("send", "shell", "echo still a she''ll", "--force")
        check("a browser that was closed stays closed", shows("shell", "still a shell") and "/sun" not in asked, core("read", "shell"))

        # a program lost within ten seconds of its start is not started again
        time.sleep(11)
        restart()
        check("they are back a second time, with the tab that was in front since", shows("tabs", "page six", "/six"), core("read", "tabs"))
        check("and so is the other", shows("alone", "/ten"), core("read", "alone"))
        core("keys", "tabs", "ctrl+q")
        core("keys", "alone", "ctrl+q")
        check("ctrl-q closes panes that came back", until(lambda: live() == ["shell"]), live())
    finally:
        for name in ("tabs", "alone", "shell"):
            core("kill", name)
        core("server", "stop")
        server.shutdown()
        shutil.rmtree(D, ignore_errors=True)
    print("passed")


def live():
    return [t.get("name") for t in json.loads(core("ls", "--json"))["terminals"] if t.get("state") == "live"]


def resumes():
    """the commands in the core's state file that would run again"""
    found = []

    def look(value):
        if isinstance(value, dict):
            if "owner" in value and "argv" in value:
                found.append(value["argv"])
            for each in value.values():
                look(each)
        elif isinstance(value, list):
            for each in value:
                look(each)
    for path in glob.glob(D + "/**/terminals.json", recursive=True):
        with open(path) as f:
            look(json.load(f))
    return found


if __name__ == "__main__":
    main()
