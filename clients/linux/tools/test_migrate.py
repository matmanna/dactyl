#!/usr/bin/env python3
# run: python3 clients/linux/tools/test_migrate.py
import contextlib
import importlib.util
import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients/linux/setup"))
spec = importlib.util.spec_from_file_location("migrate", ROOT / "clients/linux/setup/migrate-to-dactyl-core.py")
migrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migrate)

# the same cases as core/crates/dactyl-core/src/secrets.rs
SECRET = [
    "curl --token=abc https://example.com",
    "curl --api-key abc",
    "env GITHUB_TOKEN=abc gh run watch",
    "API_KEY=abc ./run",
    "mysql --password=hunter2",
    "mysql -u root -phunter2 shop",
    "/usr/bin/mariadb-dump -phunter2 shop",
    "sshpass -p hunter2 ssh me@box",
    "sshpass -phunter2 ssh me@box",
    "docker login -u me -p hunter2",
    "redis-cli -a hunter2 ping",
    "curl -u me:hunter2 https://example.com",
    "tool --pass hunter2",
    "env MYSQL_PWD=hunter2 mysql",
    "psql postgres://me:hunter2@db/prod",
    "git clone https://ghp_0123456789abcdefghijABCDEFGHIJ012345@github.com/a/b",
    "curl https://example.com/x?page=2&access_token=abc",
    "curl https://example.com/x?key=abc",
    "tool ghp_0123456789abcdefghijABCDEFGHIJ012345",
    "tool --id=AKIAIOSFODNN7EXAMPLE",
    "tool 0123456789abcdef0123456789abcdef",
    "tool eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
    "tool --password=$abc",
]
SECRET_ARGV = [
    ["curl", "-H", "Authorization: Bearer abc", "https://example.com"],
    ["curl", "-H", "X-Api-Key:abc"],
    ["sh", "-c", "PGPASSWORD=hunter2 psql -h db"],
    ["sh", "-c", "curl -H 'Authorization: token abc' https://example.com"],
    ["zsh", "-c", "cd /srv; mysql -phunter2"],
    ["tool --token abc"],
]
PLAIN = [
    "npm run dev",
    "ssh -p 2222 me@box",
    "mysql -u root -p shop",
    "mysql -P 3307 -h db",
    "mkdir -p /srv/x",
    "docker run -p 80:80 nginx",
    "git clone https://example.com/a/b.git",
    "curl https://me@example.com/",
    "curl -u me https://example.com/",
    "curl https://example.com/x?page=2",
    "tool --no-auth",
    "tool --token-file /run/secrets/t",
    "env SSH_AUTH_SOCK=/run/user/1/ssh ssh box",
    "tail -f /var/log/0123456789abcdef0123456789abcdef.log",
    "claude --resume 0f8fad5b-d9cb-469f-a165-70867728950e",
    "amp threads continue T-0f8fad5b-d9cb-469f-a165-70867728950e",
    "sleep 600",
]
PLAIN_ARGV = [
    ["sh", "-c", 'curl -H "Authorization: Bearer $TOKEN" https://example.com'],
    ["sh", "-c", "GITHUB_TOKEN=$(gh auth token) ./run"],
    ["sh", "-c", 'export API_KEY="${KEY}"; ./run'],
    ["sh", "-c", "fix the auth tests"],
]


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class Migrate(unittest.TestCase):
    def test_secrets(self):
        for argv in [line.split(" ") for line in SECRET] + SECRET_ARGV:
            self.assertTrue(migrate.looks_secret(argv), argv)
        for argv in [line.split(" ") for line in PLAIN] + PLAIN_ARGV:
            self.assertFalse(migrate.looks_secret(argv), argv)

    def test_reading_stops_although_the_program_keeps_drawing(self):
        spin = [sys.executable, "-c", "import os, time\nwhile True: os.write(1, b'x' * 100); time.sleep(0.02)"]
        for limits, least in (({"longest": 0.5}, 1), ({"longest": 20, "most": 500}, 500)):
            p = subprocess.Popen(spin, stdout=subprocess.PIPE)
            start = time.monotonic()
            raw = migrate.read_until_quiet(p.stdout.fileno(), **limits)
            took = time.monotonic() - start
            p.kill()
            p.communicate()
            self.assertLess(took, 10)
            self.assertGreaterEqual(len(raw), least)

    def test_reading_stops_when_it_goes_quiet(self):
        r, w = os.pipe()
        os.write(w, b"history")
        self.assertEqual(migrate.read_until_quiet(r, quiet=0.1), b"history")
        os.close(w)
        self.assertEqual(migrate.read_until_quiet(r, quiet=5), b"")
        os.close(r)

    def test_carried_history_is_private(self):
        leaf = {"type": "block", "id": "b1", "content": {"terminal": "t1"}}
        spaces = [{"tabs": [{"root": leaf}]}]

        class Window:
            def spaces(self):
                return [{"tabs": [{"terminals": [{"pane": "p1", "terminal": "t2"}]}]}]

        def run(argv, **_):
            out = '{"pid": 1, "foreground": {"pid": 1, "name": "sh"}}' if argv[1] == "get" else ""
            return type("Done", (), {"returncode": 0, "stdout": out})()

        migrate.capture = lambda address: [b"history"]
        real, migrate.subprocess.run = migrate.subprocess.run, run
        old = os.umask(0o022)
        try:
            with tempfile.TemporaryDirectory() as home, contextlib.redirect_stdout(io.StringIO()):
                os.mkdir(os.path.join(home, "scrollback"))
                migrate.carry_scrollback(Window(), spaces, {"panes": {"b1": "p1"}}, home, "dcore")
                self.assertEqual(mode(os.path.join(home, "scrollback")), 0o700)
                self.assertEqual(mode(os.path.join(home, "scrollback", "t1.txt")), 0o600)
                notes = os.path.join(home, "notes.md")
                migrate.write_private(notes, "w", "x\n")
                self.assertEqual(mode(notes), 0o600)
        finally:
            migrate.subprocess.run = real
            os.umask(old)


if __name__ == "__main__":
    unittest.main()
