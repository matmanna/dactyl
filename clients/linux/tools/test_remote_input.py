#!/usr/bin/env python3
# run: python3 clients/linux/tools/test_remote_input.py
# what a remote server or another program can put into dactyl-rex and the bridge
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


rex = load("dactyl_rex", "compat/rex-bridge/dactyl-rex")
EVIL = "a\x1b]52;c;ZXZpbA==\x07\x1b[2J\rb\x9b31m"


class Rex(unittest.TestCase):
    def test_a_server_is_never_an_ssh_option(self):
        for server in ("-oProxyCommand=id", "ssh://-oProxyCommand=id", "-v@host", "ssh://-v@host:22"):
            with mock.patch.object(rex.subprocess, "Popen") as popen:
                with self.assertRaises(rex.Fail, msg=server):
                    rex.Pipe(server)
                popen.assert_not_called()

    def test_names_from_the_server_print_without_control_characters(self):
        view = {"session_id": "s:1", "label": EVIL, "windows": [{"window_id": "w:1", "label": EVIL, "layers": [
            {"kind": "tiled", "blocks": [{"block_id": "b:1", "label": EVIL, "creator_name": EVIL}]}]}]}
        out = io.StringIO()
        with mock.patch.object(rex, "Control"), mock.patch.object(rex, "survey", return_value=[view]), \
                contextlib.redirect_stdout(out):
            rex.listing(mock.Mock(json=False))
        self.assertIn("a?]52;c;ZXZpbA==", out.getvalue())
        self.assertFalse([c for c in out.getvalue() if c != "\n" and not c.isprintable()])

    def test_errors_from_the_server_print_without_control_characters(self):
        err = io.StringIO()
        with mock.patch.object(rex, "Control", side_effect=rex.Fail(EVIL)), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "argv", ["dactyl-rex", "ls", "-S", "host"]):
            self.assertEqual(rex.main(), 1)
        self.assertFalse([c for c in err.getvalue() if c != "\n" and not c.isprintable()])


class Bridge(unittest.TestCase):
    def test_the_audit_log_is_private(self):
        old = os.umask(0o022)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                log = Path(tmp) / "state" / "bridge-audit.jsonl"
                with mock.patch.dict(os.environ, {"DACTYL_STATE": str(log.parent)}):
                    bridge = load("dactyl_mcp", "services/bridge/dactyl-mcp.py")
                def private():
                    bridge.audit("dactyl_write_file", {"content": "secret"}, "ok")
                    self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)

                private()
                # an older version left them open
                os.chmod(log.parent, 0o755)
                os.chmod(log, 0o644)
                private()
                self.assertEqual(json.loads(log.read_text().splitlines()[0])["tool"], "dactyl_write_file")
        finally:
            os.umask(old)


if __name__ == "__main__":
    unittest.main()
