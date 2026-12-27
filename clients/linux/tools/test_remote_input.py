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

    def bridge(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"HOME": tmp.name, "DACTYL_STATE": tmp.name, "DACTYL_BRIDGE_OFF": tmp.name + "/off"})
        env.start()
        self.addCleanup(env.stop)
        apps = Path(tmp.name) / ".config/dactyl/apps.json"
        apps.parent.mkdir(parents=True)
        apps.write_text('{"without_token": "full", "apps": []}')
        apps.chmod(0o600)
        bridge = load("dactyl_mcp", "services/bridge/dactyl-mcp.py")
        link = mock.MagicMock()
        link.__enter__.return_value.side_effect = lambda method, params=None, timeout=90: (
            {"terminals": []} if method == "terminal.list" else {"address": (params or {}).get("terminal"), "state": "live", "status": {"state": "idle"}})
        bridge.Link = lambda: link
        return bridge

    def call(self, bridge, tool, **args):
        with contextlib.redirect_stdout(io.StringIO()):
            bridge.handle({"id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})

    def test_the_audit_log_leaves_out_contents_and_results(self):
        bridge = self.bridge()
        with mock.patch.object(bridge, "core", return_value=(0, '{"text": "secret-output"}', "")):
            self.call(bridge, "dactyl_write_file", path="/tmp/notes", content="secret-content")
            self.call(bridge, "dactyl_send_text", terminal="t7", text="secret-text")
            self.call(bridge, "dactyl_send_keys", terminal="t7", keys=["secret-key"])
            self.call(bridge, "dactyl_read_file", path="/tmp/notes")
        with mock.patch.object(bridge, "core", return_value=(1, "", "no terminal t8")):
            self.call(bridge, "dactyl_get_terminal", terminal="t8")
        said = bridge.AUDIT.read_text()
        self.assertNotIn("secret", said)
        rows = [json.loads(x) for x in said.splitlines()]
        self.assertEqual([r["status"] for r in rows], ["ok"] * 4 + ["error"])
        self.assertEqual((rows[0]["args"]["path"], rows[4]["error"]), ("/tmp/notes", "no terminal t8"))

    def test_reading_the_audit_log_does_not_grow_it_by_what_was_read(self):
        bridge = self.bridge()
        for _ in range(20):
            self.call(bridge, "dactyl_read_audit")
        self.assertLess(bridge.AUDIT.stat().st_size, 20 * 200)

    def test_a_full_audit_log_moves_aside(self):
        bridge = self.bridge()
        self.call(bridge, "dactyl_prompt_list")
        with mock.patch.object(bridge, "AUDIT_MAX", 1):
            self.call(bridge, "dactyl_prompt_list")
        self.assertEqual(len(bridge.AUDIT.read_text().splitlines()), 1)
        self.assertEqual(stat.S_IMODE(bridge.AUDIT_OLD.stat().st_mode), 0o600)
        self.assertEqual(len(bridge.call_tool("dactyl_read_audit", {})["entries"]), 2)


if __name__ == "__main__":
    unittest.main()
