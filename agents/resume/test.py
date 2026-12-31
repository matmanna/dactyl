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
from types import SimpleNamespace
from unittest import mock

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

    def test_an_agent_is_the_program_not_a_word_after_it(self):
        for line in ("vim /home/me/projects/crush", "man codex", "tail -f opencode", "ssh crush", "vim gemini", "node"):
            self.assertEqual(reporter.agent(line.split()), (None, []), line)
        for line, name, rest in (
            ("codex resume abc", "codex", ["resume", "abc"]),
            ("/usr/bin/opencode -s ses_1", "opencode", ["-s", "ses_1"]),
            ("node /usr/bin/codex --yolo", "codex", ["--yolo"]),
            ("node --no-warnings /usr/bin/codex", "codex", []),
            ("bun run opencode", "opencode", []),
            ("node /usr/bin/gemini --resume x", "gemini", ["--resume", "x"]),
            ("python3 -m aider", "aider", []),
            ("/x/Python.app/Contents/MacOS/Python /opt/homebrew/bin/aider --yes", "aider", ["--yes"]),
        ):
            self.assertEqual(reporter.agent(line.split()), (name, rest), line)

    def package(self, folder, name, version, program):
        """an npm package with one program, linked as npm links it"""
        root = self.root / folder / "lib/node_modules" / name
        (root / "dist").mkdir(parents=True)
        (root / "package.json").write_text(json.dumps({"name": name, "version": version}))
        (root / "dist/cli.js").touch(0o755)
        (self.root / folder / "bin").mkdir()
        (self.root / folder / "bin" / program).symlink_to(root / "dist/cli.js")
        return self.root / folder / "bin"

    def test_pi_and_omp_report_themselves_from_some_version_on(self):
        single = self.root / "single"
        single.mkdir()
        (single / "omp").touch(0o755)
        for name, package, version, own in (
            ("pi", "@earendil-works/pi-coding-agent", "1.12.0", True), ("pi", "@earendil-works/pi-coding-agent", "1.7.0", True),
            ("pi", "@earendil-works/pi-coding-agent", "1.6.9", False), ("pi", "@mariozechner/pi-coding-agent", "0.73.1", False),
            ("omp", "@oh-my-pi/pi-coding-agent", "19.10.0-canary.1", True), ("omp", "@oh-my-pi/pi-coding-agent", "19.2.4", False),
        ):
            folder = self.package(f"{name}-{version}", package, version, name)
            for argv in ([name], ["bun", str(folder / name)]):
                p = {"argv": argv, "path": f"{self.root}/none:{folder}"}
                self.assertEqual(reporter.reports_itself(p, name), own, (argv, version))
        self.assertTrue(reporter.reports_itself({"argv": ["omp"], "path": str(single)}, "omp"))
        self.assertFalse(reporter.reports_itself({"argv": ["codex"], "path": str(single)}, "codex"))

    def test_the_command_for_an_earlier_pi_or_omp(self):
        for line, want in (("pi", "pi --continue"), ("pi --session a", "pi --session a"), ("omp", "omp --continue"),
                           ("omp --session a", "omp --resume a"), ("omp -r a", "omp --resume a")):
            name, *rest = line.split()
            self.assertEqual(reporter.resume(name, rest), want.split())

    def test_nothing_is_written_over_the_report_of_pi(self):
        new, old = (self.package(v, "@earendil-works/pi-coding-agent", v, "pi") for v in ("1.12.0", "1.0.0"))
        running = [{"pid": n, "started": 1.0, "argv": ["pi"], "path": str(path)} for n, path in ((1, new), (2, old))]
        said, rounds = [], iter((None, None))

        def wait(_):
            if next(rounds, "end") == "end":
                raise KeyboardInterrupt

        with mock.patch.multiple(reporter, processes=lambda: iter(running), report=lambda p, argv: said.append((p["pid"], argv))), \
                mock.patch.object(reporter.time, "sleep", wait), self.assertRaises(KeyboardInterrupt):
            reporter.main()
        self.assertEqual(said, [(2, ["pi", "--continue"])])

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

    def test_on_a_mac_processes_come_from_macproc(self):
        me = os.getuid()
        kinds = {1: (me, 1, 1), 2: (me, 2, 2), 3: (me, 3, 9), 4: (me + 1, 4, 4), 5: (me, 1, 1)}
        proc = {pid: SimpleNamespace(pid=pid, ppid=1 if pid == 5 else 0, uid=uid, group=group, front=front, device=pid, started=7.0)
                for pid, (uid, group, front) in kinds.items()}

        def arguments(pid):
            if pid == 2:
                raise PermissionError
            return ["codex"], {"OSC7577_TOKEN": "tok%d" % pid} if pid < 5 else {}

        mac = SimpleNamespace(processes=lambda: iter(proc.values()), tty=lambda device: "/dev/ttys%03d" % device, arguments=arguments,
                              folder=lambda pid: "/work", files=lambda pid: iter([(3, "/a.jsonl", 5), (4, "/b.jsonl", 9), (5, "/c.txt", 99)]))
        with mock.patch.multiple(reporter, create=True, MAC=True, macproc=mac), mock.patch.object(os, "getpgid", lambda pid: proc[pid].group):
            self.assertEqual(list(reporter.processes()),
                             [{"pid": 1, "argv": ["codex"], "token": "tok1", "cwd": "/work", "started": 7.0, "tty": "/dev/ttys001", "path": ""}])
            self.assertEqual(list(reporter.job(1)), [1, 5])
            self.assertEqual(list(reporter.open_files(1))[0], (3, "/a.jsonl"))
            self.assertEqual(reporter.last_write(1, ".jsonl"), ("/b.jsonl", 9))

    def bob(self, event, folder, **env):
        pid, fd = pty.fork()
        if not pid:
            subprocess.run(["sh", str(here.parent / "bob" / "dactyl-bob-hook.sh"), event], text=True,
                           input=json.dumps({"session_id": "s1", "tool_name": "edit", "tool_use_id": "use1"}),
                           env={"PATH": os.environ["PATH"], "HC_TERMINAL_ID": "t1", "DACTYL_CORE": "true",
                                "TMPDIR": str(folder)})
            os._exit(0)
        try:
            while os.read(fd, 4096):
                pass
        except OSError:
            pass
        os.close(fd)
        os.waitpid(pid, 0)

    def test_bob_marks_only_in_a_folder_of_its_own(self):
        mark = self.root / "dactyl-bob" / "s1"
        self.bob("pre", self.root)
        self.assertEqual(mark.read_text(), "use1")
        self.assertEqual(mark.parent.stat().st_mode & 0o777, 0o700)
        self.bob("post", self.root)
        self.assertFalse(mark.exists())

        shared, other = self.root / "shared", self.root / "other"
        shared.mkdir()
        other.mkdir()
        (shared / "dactyl-bob").symlink_to(other)
        (other / "s1").write_text("kept")
        self.bob("pre", shared)
        self.bob("post", shared)
        self.assertEqual((other / "s1").read_text(), "kept")

    def test_claude_keeps_the_report_when_killed(self):
        self.assertNotIn(b"7577", self.hook("other"))
        self.assertIn(b"clear=1", self.hook("prompt_input_exit"))


if __name__ == "__main__":
    unittest.main()
