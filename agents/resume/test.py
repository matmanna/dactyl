#!/usr/bin/env python3
"""which session each agent process is in, and what the claude hook sends on exit. no agent needed"""
import importlib.util
import json
import os
import pty
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("reporter", here / "dactyl-agent-resume.py")
reporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporter)

# stands in for an agent: holds its files open and writes the lines it is told to
AGENT = """
import json, sys
files = {}
for line in sys.stdin:
    path, text = json.loads(line)
    f = files.get(path) or files.setdefault(path, open(path, "a"))
    f.write(text + "\\n")
    f.flush()
    print("ok", flush=True)
"""


class Resume(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)

    def agent(self):
        p = subprocess.Popen([sys.executable, "-c", AGENT], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.communicate)
        return p, {"pid": p.pid, "started": time.time(), "cwd": self.dir.name}

    def write(self, agent, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        agent.stdin.write(json.dumps([str(path), text]) + "\n")
        agent.stdin.flush()
        agent.stdout.readline()

    def test_codex_takes_the_open_session_written_last(self):
        agent, p = self.agent()
        for at, name, source in ((1, "old", "cli"), (2, "new", "cli"), (3, "helper", {"subagent": "review"})):
            path = self.root / f"rollout-{name}.jsonl"
            self.write(agent, path, json.dumps({"payload": {"id": name, "source": source}}))
            os.utime(path, (at, at))
        self.assertEqual(reporter.codex(p, ["resume", "old"]), ["codex", "resume", "new"])

    def test_codex_before_its_first_session_file(self):
        _, p = self.agent()
        self.assertEqual(reporter.codex(p, []), ["codex"])
        self.assertEqual(reporter.codex(p, ["resume", "abc"]), ["codex", "resume", "abc"])

    def test_opencode_tells_two_processes_apart(self):
        log = self.root / "opencode" / "log" / "opencode.log"
        (a, pa), (b, pb) = self.agent(), self.agent()
        self.write(a, log, "level=INFO run=aa message=loop session.id=ses_1")
        self.write(b, log, "level=INFO run=bb message=loop session.id=ses_2")
        self.write(a, log, "level=INFO run=aa message=created id=ses_3 parentID=ses_1")
        self.write(a, log, "level=INFO run=aa message=loop session.id=ses_3")
        self.assertEqual(reporter.opencode(pa, []), ["opencode", "-s", "ses_1"])
        self.assertEqual(reporter.opencode(pb, ["-s", "ses_0"]), ["opencode", "-s", "ses_2"])

    def test_opencode_before_its_first_message(self):
        agent, p = self.agent()
        self.write(agent, self.root / "opencode" / "log" / "opencode.log", "level=INFO run=aa message=init")
        self.assertEqual(reporter.opencode(p, []), ["opencode"])
        self.assertEqual(reporter.opencode(p, ["-s", "ses_0"]), ["opencode", "-s", "ses_0"])

    def test_crush_takes_the_session_from_its_own_lines(self):
        log = self.root / "logs" / "crush.log"
        one, two = ("%s-0000-0000-0000-000000000000" % (n * 8) for n in "12")
        (a, pa), (b, pb) = self.agent(), self.agent()
        self.write(a, log, '{"session_id":"%s"}' % one)
        self.write(b, log, '{"session_id":"%s"}' % two)
        self.assertEqual(reporter.crush(pa, []), ["crush", "--session", one])
        self.assertEqual(reporter.crush(pb, []), ["crush", "--session", two])
        # a later line without an id does not lose it
        self.write(a, log, '{"msg":"other"}')
        self.assertEqual(reporter.crush(pa, []), ["crush", "--session", one])

    def hook(self, reason):
        """what the claude hook writes to the terminal on SessionEnd"""
        pid, fd = pty.fork()
        if not pid:
            subprocess.run(["sh", str(here.parent / "claude-code" / "osc7577-hook.sh"), "end"], text=True,
                           input=json.dumps({"reason": reason}, separators=(",", ":")),
                           env={"PATH": os.environ["PATH"], "OSC7577_TOKEN": "t"})
            os._exit(0)
        seen = b""
        try:
            while chunk := os.read(fd, 4096):
                seen += chunk
        except OSError:
            pass
        os.close(fd)
        os.waitpid(pid, 0)
        return seen

    def test_claude_keeps_the_report_when_killed(self):
        self.assertNotIn(b"7577", self.hook("other"))
        self.assertIn(b"clear=1", self.hook("prompt_input_exit"))


if __name__ == "__main__":
    unittest.main()
